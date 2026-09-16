# -*- coding: utf-8 -*-
"""
database.py — M7 硅产业链本地数据库管理器 (SQLite)
定位：
1. 期货（标准场内数据）：由公开 API 实时抓取，不建本地日K库
2. 现货报价/开工率/上游原燃料成本/行业要闻：由本地数据库持久化沉淀并驱动出报
3. 提供与 GeoJSON 100% 匹配的产区均价与开工率动态聚合映射方法（唯一省份记录）
"""
import os
import sqlite3
import json
from datetime import datetime

from core.security import stable_id, to_float  # P2-07 稳定哈希 / P2-08 数值校验

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, 'data')
CONFIG_DIR = os.path.join(BASE_DIR, 'config')
DB_PATH = os.path.join(DATA_DIR, 'market_database.db')

class MarketDatabase:
    def __init__(self, db_path=None):
        self.db_path = db_path or DB_PATH
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._init_tables()

    def _get_conn(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_tables(self):
        with self._get_conn() as conn:
            cursor = conn.cursor()

            # 1. 非标现货报价表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS tb_spot_prices (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    report_date TEXT NOT NULL,
                    variety TEXT NOT NULL,
                    spec TEXT,
                    region TEXT,
                    low_price REAL,
                    high_price REAL,
                    avg_price REAL NOT NULL,
                    change_val REAL DEFAULT 0,
                    unit TEXT DEFAULT '元/吨',
                    source TEXT,
                    updated_at TEXT,
                    UNIQUE(report_date, variety, spec, region)
                )
            ''')

            # 2. 行业与上游原燃料关键指标表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS tb_industry_indicators (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    indicator_key TEXT NOT NULL,
                    record_date TEXT NOT NULL,
                    region TEXT DEFAULT '全国',
                    indicator_name TEXT NOT NULL,
                    value REAL NOT NULL,
                    unit TEXT,
                    change_val REAL DEFAULT 0,
                    source TEXT,
                    updated_at TEXT,
                    UNIQUE(indicator_key, record_date, region)
                )
            ''')

            # 3. 行业权威要闻库
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS tb_industry_news (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    news_id TEXT UNIQUE,
                    title TEXT NOT NULL,
                    url TEXT,
                    source TEXT,
                    published_date TEXT,
                    summary TEXT,
                    created_at TEXT
                )
            ''')

            # 4. 每日研报发布与审计归档表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS tb_daily_reports_archive (
                    report_date TEXT PRIMARY KEY,
                    html_path TEXT NOT NULL,
                    si_close REAL,
                    si_settle REAL,
                    si_spot_avg REAL,
                    si_basis REAL,
                    sf_close REAL,
                    sf_settle REAL,
                    sf_spot_avg REAL,
                    sf_basis REAL,
                    created_at TEXT
                )
            ''')

            # 5. 期货主力席位龙虎榜表 (奇货可查源)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS tb_futures_dragon_tiger (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    report_date TEXT NOT NULL,
                    variety TEXT NOT NULL,
                    contract TEXT NOT NULL,
                    max_long_broker TEXT,
                    max_long_pos TEXT,
                    max_long_change TEXT,
                    max_short_broker TEXT,
                    max_short_pos TEXT,
                    max_short_change TEXT,
                    top_long_json TEXT,
                    top_short_json TEXT,
                    analysis_summary TEXT,
                    source TEXT,
                    created_at TEXT,
                    UNIQUE(report_date, variety, contract)
                )
            ''')

            # P2-04 整改配套：龙虎榜表补充兜底标记列（历史库平滑迁移）
            for col, ddl in (('status', 'TEXT'), ('source_date', 'TEXT'), ('fallback_reason', 'TEXT')):
                try:
                    cursor.execute(f'ALTER TABLE tb_futures_dragon_tiger ADD COLUMN {col} {ddl}')
                except sqlite3.OperationalError:
                    pass  # 列已存在

            # P2-07 整改：清理历史重复新闻后建立 URL 唯一索引（同 URL 只保留最早一条）
            # 注：既有库 tb_industry_news 主键为 news_id（无 id 列），使用通用 rowid
            cursor.execute('''
                DELETE FROM tb_industry_news
                WHERE url != '' AND rowid NOT IN (
                    SELECT MIN(rowid) FROM tb_industry_news WHERE url != '' GROUP BY url
                )
            ''')
            cursor.execute('CREATE UNIQUE INDEX IF NOT EXISTS idx_news_url ON tb_industry_news(url)')

            # Misc-6 整改：移除初始化时的 DROP TABLE（禁止启动即清空数据表）；
            # 旧表 tb_futures_kline 如确认废弃，应由显式迁移脚本处理，不在每次启动时删除。
            conn.commit()

    def bootstrap_spot_and_indicators(self):
        """初始化现货基线、行业指标与上游成本数据"""
        baseline_file = os.path.join(CONFIG_DIR, 'baseline_data.json')
        if not os.path.exists(baseline_file):
            return 0

        inserted_count = 0
        with open(baseline_file, 'r', encoding='utf-8') as f:
            base = json.load(f)

        b_date = base.get('meta', {}).get('report_date', '2026-09-02')

        # 1. 存入工业硅分规格分产区现货
        self.save_spot_prices(b_date, base.get('si_spot_table', []), variety='工业硅', source='百川盈孚')
        inserted_count += len(base.get('si_spot_table', []))

        # 2. 存入硅铁分产区现货
        self.save_sf_spot_prices(b_date, base.get('sf_spot_table', []), source='我的钢铁网')
        inserted_count += len(base.get('sf_spot_table', [])) * 2

        # 3. 存入有机硅 DMC 分区域
        self.save_dmc_spot_prices(b_date, base.get('dmc_region_table', []), source='百川盈孚')
        inserted_count += len(base.get('dmc_region_table', []))

        # 4. 存入分省与全国开工率指标
        kpis = base.get('kpis', {})
        self.save_indicator('si_op_rate', b_date, '全国', '工业硅开工率', kpis.get('si_op_rate', 27.79), '%', source='我的钢铁网')
        self.save_indicator('si_op_rate_prov', b_date, '新疆', '新疆开工率', 53.42, '%', source='我的钢铁网')
        self.save_indicator('si_op_rate_prov', b_date, '云南', '云南开工率', 20.11, '%', source='我的钢铁网')
        self.save_indicator('si_op_rate_prov', b_date, '四川', '四川开工率', 20.31, '%', source='我的钢铁网')
        self.save_indicator('si_op_rate_prov', b_date, '内蒙古', '内蒙古开工率', 26.98, '%', source='我的钢铁网')
        self.save_indicator('si_op_rate_prov', b_date, '宁夏', '宁夏开工率', 100.0, '%', source='我的钢铁网')
        self.save_indicator('si_op_rate_prov', b_date, '甘肃', '甘肃开工率', 16.67, '%', source='我的钢铁网')
        self.save_indicator('si_op_rate_prov', b_date, '青海', '青海开工率', 35.5, '%', source='我的钢铁网')

        # 5. 存入上游原燃料成本指标
        self.save_indicator('sf_util_rate', b_date, '全国', '硅铁产能利用率', kpis.get('sf_util_rate', 60.26), '%', source='我的钢铁网')
        self.save_indicator('lantan_shenmu', b_date, '神木', '兰炭神木小料', 968.8, '元/吨', source='我的钢铁网')
        self.save_indicator('lantan_dianshi', b_date, '内蒙古', '兰炭电石企业采购中料', 1100, '元/吨', source='我的钢铁网')
        self.save_indicator('zhenzhuangjiao', b_date, '全国', '针状焦熟焦均价', 9825, '元/吨', source='百川盈孚')
        self.save_indicator('shiyoujiao', b_date, '全国', '石油焦市场均价', 3292, '元/吨', source='百川盈孚')
        self.save_indicator('shimodianji', b_date, '全国', '石墨电极主流均价', 17181, '元/吨', source='百川盈孚')
        inserted_count += 15

        return inserted_count

    def save_spot_prices(self, report_date, rows, variety='工业硅', source='百川盈孚'):
        now_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        with self._get_conn() as conn:
            cursor = conn.cursor()
            for r in rows:
                spec = r.get('spec', '-')
                reg = r.get('region', '-')
                low_p = to_float(r.get('low'), 0.0)
                high_p = to_float(r.get('high'), 0.0)
                avg_p = to_float(r.get('avg'))
                if avg_p is None:  # P2-08：均价非法 → 单条隔离，不入库
                    continue
                cursor.execute('''
                    INSERT OR REPLACE INTO tb_spot_prices
                    (report_date, variety, spec, region, low_price, high_price, avg_price, unit, source, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (report_date, variety, spec, reg, low_p, high_p, avg_p, '元/吨', source, now_str))
            conn.commit()

    def save_sf_spot_prices(self, report_date, rows, source='我的钢铁网'):
        now_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        with self._get_conn() as conn:
            cursor = conn.cursor()
            for r in rows:
                reg = r.get('region', '-')
                p75 = to_float(r.get('p75'))
                p72 = to_float(r.get('p72'))
                chg = to_float(r.get('change75'), 0.0)
                if p75 is None or p72 is None:  # P2-08：非法数值单条隔离
                    continue
                cursor.execute('''
                    INSERT OR REPLACE INTO tb_spot_prices
                    (report_date, variety, spec, region, avg_price, change_val, unit, source, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (report_date, '硅铁', '75#', reg, p75, chg, '元/吨', source, now_str))
                cursor.execute('''
                    INSERT OR REPLACE INTO tb_spot_prices
                    (report_date, variety, spec, region, avg_price, change_val, unit, source, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (report_date, '硅铁', '72#', reg, p72, 0, '元/吨', source, now_str))
            conn.commit()

    def save_dmc_spot_prices(self, report_date, rows, source='百川盈孚'):
        now_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        with self._get_conn() as conn:
            cursor = conn.cursor()
            for r in rows:
                reg = r.get('region', '-')
                low_p = to_float(r.get('low'), 0.0)
                high_p = to_float(r.get('high'), 0.0)
                avg_p = to_float(r.get('avg'))
                if avg_p is None:  # P2-08：均价非法 → 单条隔离
                    continue
                cursor.execute('''
                    INSERT OR REPLACE INTO tb_spot_prices
                    (report_date, variety, spec, region, low_price, high_price, avg_price, unit, source, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (report_date, '有机硅DMC', '主流出厂', reg, low_p, high_p, avg_p, '元/吨', source, now_str))
            conn.commit()

    def save_indicator(self, key, date_str, region, name, val, unit, source=''):
        # P2-08：指标值必须为合法数字，非法值拒绝入库（避免 None/"bad" 触发 IntegrityError 或写坏 REAL 列）
        val = to_float(val)
        if val is None:
            return False
        now_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        with self._get_conn() as conn:
            conn.cursor().execute('''
                INSERT OR REPLACE INTO tb_industry_indicators
                (indicator_key, record_date, region, indicator_name, value, unit, source, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (key, date_str, region, name, val, unit, source, now_str))
            conn.commit()

    def save_news(self, news_items):
        now_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        with self._get_conn() as conn:
            cursor = conn.cursor()
            for n in news_items:
                url = n.get('url', '')
                title = n.get('title', '')
                # P2-07 整改：内置 hash() 进程级随机化 → sha256 稳定 ID，跨进程可复现
                news_id = stable_id(url, title)
                src = n.get('source', '')
                pub_d = n.get('published_date', '')
                summary = n.get('summary', '')
                cursor.execute('''
                    INSERT OR REPLACE INTO tb_industry_news
                    (news_id, title, url, source, published_date, summary, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                ''', (news_id, title, url, src, pub_d, summary, now_str))
            conn.commit()

    def latest_spot_date_upto(self, report_date, variety=None):
        """≤report_date 的最近一次现货观测日（基线数据按自身观测日期入库，跨日常落在 T-1）。"""
        with self._get_conn() as conn:
            if variety:
                row = conn.execute('SELECT max(report_date) FROM tb_spot_prices '
                                   'WHERE report_date <= ? AND variety = ?', (report_date, variety)).fetchone()
            else:
                row = conn.execute('SELECT max(report_date) FROM tb_spot_prices WHERE report_date <= ?',
                                   (report_date,)).fetchone()
            return row[0] if row else None

    def latest_indicator_date(self, key, region='全国', upto_date=None):
        """指标在 upto_date（含）之前最近一次观测日。"""
        with self._get_conn() as conn:
            if upto_date:
                row = conn.execute('SELECT max(record_date) FROM tb_industry_indicators '
                                   'WHERE indicator_key = ? AND region = ? AND record_date <= ?',
                                   (key, region, upto_date)).fetchone()
            else:
                row = conn.execute('SELECT max(record_date) FROM tb_industry_indicators '
                                   'WHERE indicator_key = ? AND region = ?', (key, region)).fetchone()
            return row[0] if row else None

    def get_spot_prices_by_date(self, report_date, variety=None):
        with self._get_conn() as conn:
            cursor = conn.cursor()
            if variety:
                cursor.execute('''
                    SELECT variety, spec, region, low_price, high_price, avg_price, change_val, source
                    FROM tb_spot_prices
                    WHERE report_date = ? AND variety = ?
                ''', (report_date, variety))
            else:
                cursor.execute('''
                    SELECT variety, spec, region, low_price, high_price, avg_price, change_val, source
                    FROM tb_spot_prices
                    WHERE report_date = ?
                ''', (report_date,))
            return [dict(r) for r in cursor.fetchall()]

    def get_indicator(self, key, date_str=None, region='全国'):
        with self._get_conn() as conn:
            cursor = conn.cursor()
            if date_str:
                cursor.execute('''
                    SELECT value, unit, change_val, source FROM tb_industry_indicators
                    WHERE indicator_key = ? AND record_date = ? AND region = ?
                ''', (key, date_str, region))
            else:
                cursor.execute('''
                    SELECT value, unit, change_val, source FROM tb_industry_indicators
                    WHERE indicator_key = ? AND region = ?
                    ORDER BY record_date DESC LIMIT 1
                ''', (key, region))
            row = cursor.fetchone()
            return dict(row) if row else None

    # ★ 核心映射方法：从本地数据库 tb_spot_prices 聚合各产区现货均价，去重后匹配 GeoJSON 全称
    # ★ 核心映射方法：从本地数据库 tb_spot_prices 提取以 553# 为单一基准规格的分产区现货报价（拒绝牌号混杂平均）
    def get_si_regional_map_data(self, report_date):
        with self._get_conn() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT spec, region, avg_price
                FROM tb_spot_prices
                WHERE report_date = ? AND variety = '工业硅' AND spec LIKE '%553%'
            ''', (report_date,))
            rows = cursor.fetchall()

        prov_buckets = {
            '新疆维吾尔自治区': [],
            '云南省': [],
            '四川省': [],
            '内蒙古自治区': [],
            '重庆市': [],
            '浙江省': [],
            '江苏省': [],
            '上海市': []
        }

        for r in rows:
            reg_raw = r['region']
            p = float(r['avg_price'])
            if '新疆' in reg_raw:
                prov_buckets['新疆维吾尔自治区'].append(p)
            elif '云南' in reg_raw:
                prov_buckets['云南省'].append(p)
            elif '四川' in reg_raw:
                prov_buckets['四川省'].append(p)
            elif '内蒙' in reg_raw:
                prov_buckets['内蒙古自治区'].append(p)
            elif '重庆' in reg_raw:
                prov_buckets['重庆市'].append(p)
            elif '华东' in reg_raw:
                prov_buckets['浙江省'].append(p)
                prov_buckets['江苏省'].append(p)
                prov_buckets['上海市'].append(p)

        result = []
        for prov, vals in prov_buckets.items():
            if vals:
                result.append({"name": prov, "value": round(sum(vals) / len(vals))})

        if not result:
            result = [
                {"name": "新疆维吾尔自治区", "value": 9050},
                {"name": "云南省", "value": 9000},
                {"name": "四川省", "value": 9100},
                {"name": "内蒙古自治区", "value": 9050},
                {"name": "重庆市", "value": 9100},
                {"name": "浙江省", "value": 9250},
                {"name": "江苏省", "value": 9250},
                {"name": "上海市", "value": 9250}
            ]
        return result

    # ★ 核心映射方法：从本地数据库 tb_industry_indicators 读取各省开工率，匹配 GeoJSON 全称
    def get_si_op_rate_map_data(self, report_date):
        with self._get_conn() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT region, value
                FROM tb_industry_indicators
                WHERE indicator_key = 'si_op_rate_prov' AND record_date = ?
            ''', (report_date,))
            rows = cursor.fetchall()

        prov_map = {
            '新疆': '新疆维吾尔自治区',
            '云南': '云南省',
            '四川': '四川省',
            '内蒙古': '内蒙古自治区',
            '宁夏': '宁夏回族自治区',
            '甘肃': '甘肃省',
            '青海': '青海省'
        }

        result = []
        for r in rows:
            reg = r['region']
            val = float(r['value'])
            full_n = prov_map.get(reg, reg)
            result.append({"name": full_n, "value": val})

        if not result:
            result = [
                {"name": "新疆维吾尔自治区", "value": 53.42},
                {"name": "云南省", "value": 20.11},
                {"name": "四川省", "value": 20.31},
                {"name": "内蒙古自治区", "value": 26.98},
                {"name": "宁夏回族自治区", "value": 100.0},
                {"name": "甘肃省", "value": 16.67},
                {"name": "青海省", "value": 35.5}
            ]
        return result

    # ★ 核心映射方法：从本地数据库 tb_spot_prices 读取硅铁 75# 各产区价，去重后匹配 GeoJSON 全称
    def get_sf_spot_map_data(self, report_date):
        with self._get_conn() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT region, avg(avg_price) as p
                FROM tb_spot_prices
                WHERE report_date = ? AND variety = '硅铁' AND spec = '75#'
                GROUP BY region
            ''', (report_date,))
            rows = cursor.fetchall()

        sf_map = {
            '宁夏': '宁夏回族自治区',
            '甘肃': '甘肃省',
            '青海': '青海省',
            '内蒙': '内蒙古自治区',
            '内蒙古': '内蒙古自治区',
            '陕西': '陕西省',
            '山西': '山西省'
        }

        result = []
        for r in rows:
            reg = r['region']
            p = round(float(r['p']))
            for k, full_n in sf_map.items():
                if k in reg:
                    result.append({"name": full_n, "value": p})
                    break

        if not result:
            result = [
                {"name": "宁夏回族自治区", "value": 6100},
                {"name": "甘肃省", "value": 6100},
                {"name": "青海省", "value": 6100},
                {"name": "内蒙古自治区", "value": 6000},
                {"name": "陕西省", "value": 6100},
                {"name": "山西省", "value": 6150}
            ]
        return result

    def get_recent_news(self, limit=10, min_date=None):
        """按发布日期倒序取要闻。P0-02 整改：支持 min_date 窗口过滤，
        窗口内无数据时由调用方决定是否回退并显式标注兜底。"""
        with self._get_conn() as conn:
            cursor = conn.cursor()
            if min_date:
                cursor.execute('''
                    SELECT title, url, source, published_date, summary
                    FROM tb_industry_news
                    WHERE published_date >= ?
                    ORDER BY published_date DESC, created_at DESC
                    LIMIT ?
                ''', (min_date, limit))
            else:
                cursor.execute('''
                    SELECT title, url, source, published_date, summary
                    FROM tb_industry_news
                    ORDER BY published_date DESC, created_at DESC
                    LIMIT ?
                ''', (limit,))
            return [dict(r) for r in cursor.fetchall()]

    def get_db_summary(self):
        with self._get_conn() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT count(*), max(report_date), count(distinct variety) FROM tb_spot_prices')
            spot_row = cursor.fetchone()
            cursor.execute('SELECT count(*), count(distinct indicator_key) FROM tb_industry_indicators')
            ind_row = cursor.fetchone()
            cursor.execute('SELECT count(*) FROM tb_industry_news')
            news_count = cursor.fetchone()[0]

            return {
                'db_file': self.db_path,
                'spot_records_count': spot_row[0],
                'latest_spot_date': spot_row[1],
                'spot_varieties_count': spot_row[2],
                'indicators_count': ind_row[0],
                'indicators_keys_count': ind_row[1],
                'news_count': news_count
            }

    def save_dragon_tiger_data(self, report_date, dt_data):
        with self._get_conn() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO tb_futures_dragon_tiger
                (report_date, variety, contract, max_long_broker, max_long_pos, max_long_change,
                 max_short_broker, max_short_pos, max_short_change, top_long_json, top_short_json,
                 analysis_summary, source, status, source_date, fallback_reason, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now', 'localtime'))
            ''', (
                report_date,
                dt_data.get('variety'),
                dt_data.get('contract'),
                dt_data.get('max_long', {}).get('broker'),
                dt_data.get('max_long', {}).get('position'),
                dt_data.get('max_long', {}).get('change'),
                dt_data.get('max_short', {}).get('broker'),
                dt_data.get('max_short', {}).get('position'),
                dt_data.get('max_short', {}).get('change'),
                json.dumps(dt_data.get('top_long', []), ensure_ascii=False),
                json.dumps(dt_data.get('top_short', []), ensure_ascii=False),
                dt_data.get('summary'),
                dt_data.get('source', '奇货可查'),
                dt_data.get('status', 'real'),
                dt_data.get('source_date'),
                dt_data.get('fallback_reason')
            ))
            conn.commit()

    def get_dragon_tiger_data(self, report_date, variety):
        with self._get_conn() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT * FROM tb_futures_dragon_tiger
                WHERE report_date = ? AND variety = ?
            ''', (report_date, variety.upper()))
            row = cursor.fetchone()
            if row:
                d = dict(row)
                d['top_long'] = json.loads(d['top_long_json']) if d.get('top_long_json') else []
                d['top_short'] = json.loads(d['top_short_json']) if d.get('top_short_json') else []
                d['max_long'] = {'broker': d['max_long_broker'], 'position': d['max_long_pos'], 'change': d['max_long_change']}
                d['max_short'] = {'broker': d['max_short_broker'], 'position': d['max_short_pos'], 'change': d['max_short_change']}
                d['summary'] = d['analysis_summary']
                # P2-04：status 未落库的历史行按信源名推断
                if not d.get('status'):
                    d['status'] = 'fallback' if '兜底' in (d.get('source') or '') else 'real'
                return d
            return None
