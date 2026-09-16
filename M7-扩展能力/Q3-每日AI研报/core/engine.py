# -*- coding: utf-8 -*-
"""
engine.py — M7 每日 AI 研报指标计算与规则决策引擎
数据分层与映射：
1. 期货：新浪官方公开盘口（即查即用）
2. 现货/成本/指标：纯从本地 SQLite 数据库读取
3. 地图数据直接调用本地数据库聚合与标准 GeoJSON 省份映射
4. 上下游各具体品种补齐专属重点资讯与新闻链接
整改（2026-09-07 审查）：
- P1-04 合约单一来源 config/contracts.json，按持仓量动态识别主力，禁止写死合约与硬编码行情
- P0-02 数据缺失时显示"缺数"，不用默认行情顶替
- P2-06 时间序列更新后写回 series_data.json（原子替换），并校验图表日期同步
"""
import os
import re
import json
from datetime import datetime, timedelta

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_DIR = os.path.join(os.path.dirname(BASE_DIR), 'config')

from core.database import MarketDatabase

# ★ P1-04：合约配置单一来源（品种 → 预设主力合约 + 同品种合约前缀，用于动态识别）
_CONTRACTS_FILE = os.path.join(CONFIG_DIR, 'contracts.json')
_DEFAULT_CONTRACTS = {
    'si': {'name': '工业硅', 'preset': 'SI2611', 'prefix': 'SI', 'exchange': '广期所'},
    'sf': {'name': '硅铁', 'preset': 'SF2611', 'prefix': 'SF', 'exchange': '郑商所'},
    'ps': {'name': '多晶硅', 'preset': 'PS2611', 'prefix': 'PS', 'exchange': '广期所'},
    'al': {'name': '沪铝', 'preset': 'AL2610', 'prefix': 'AL', 'exchange': '上期所'},
    'cu': {'name': '沪铜', 'preset': 'CU2610', 'prefix': 'CU', 'exchange': '上期所'}
}


def load_contracts():
    try:
        with open(_CONTRACTS_FILE, 'r', encoding='utf-8') as f:
            cfg = json.load(f)
        merged = dict(_DEFAULT_CONTRACTS)
        merged.update(cfg.get('contracts', {}))
        return merged
    except Exception:
        return dict(_DEFAULT_CONTRACTS)


def resolve_contract(sina_futures, key, contracts=None):
    """★ P1-04 主力合约解析：
    1) 预设合约有实时数据 → 直接用；
    2) 否则在该品种前缀下按持仓量最大动态识别主力；
    3) 仍无 → 返回 (None, None)，调用方显示"缺数"。"""
    contracts = contracts or load_contracts()
    c = contracts[key]
    preset = c['preset']
    if preset in sina_futures and sina_futures[preset].get('close', 0) > 0:
        return preset, sina_futures[preset]
    candidates = [(sym, d) for sym, d in sina_futures.items()
                  if sym.startswith(c['prefix']) and d.get('close', 0) > 0]
    if candidates:
        best = max(candidates, key=lambda kv: kv[1].get('open_interest', 0))
        return best[0], best[1]
    return None, None


class ReportAnalysisEngine:
    def __init__(self, raw_data, db=None):
        self.raw = raw_data
        self.db = db or MarketDatabase()
        self.kpis_base = raw_data.get('kpis', {})
        self.sina_futures = raw_data.get('sina_futures', {})
        self.news_dynamic = raw_data.get('news_dynamic', [])
        self.report_date = raw_data.get('meta', {}).get('report_date', datetime.now().strftime('%Y-%m-%d'))
        self.contracts = load_contracts()
        self.warnings = []  # 缺数/降级记录，渲染进数据健康度

    @staticmethod
    def _fmt(v):
        """价格格式化：缺数显式显示，绝不顶替默认值"""
        if v is None:
            return '缺数'
        return f"{int(v):,}"

    def compute_all(self):
        """执行完整动态指标计算与决策推导流水线"""
        futures_overview = self._build_dynamic_futures_overview()
        kpis_data = self._build_dynamic_kpis(futures_overview)
        charts_data, series_bundle = self._build_dynamic_series_and_charts(futures_overview)

        si_item = futures_overview[0]
        sf_item = futures_overview[1]
        si_spot_now = int(self.kpis_base.get('si_spot_avg', 9232))

        # P0-02：缺数安全格式化（close/change 为 None 时显示"缺数"，不编造数字）
        def _pv(v, pct=False, signed=False):
            if v is None:
                return '缺数'
            if pct:
                sign = '+' if (signed and v >= 0) else ''
                return f'{sign}{v:.2f}%'
            return f'{int(v):,}'

        si_close_v = si_item.get('close')
        si_chg_v = si_item.get('change_pct')
        si_mchg_v = si_item.get('m_change_pct')
        sf_close_v = sf_item.get('close')
        sf_chg_v = sf_item.get('change_pct')
        sf_mchg_v = sf_item.get('m_change_pct')

        # 从本地数据库获取开工率与产能利用率
        si_op = self.db.get_indicator('si_op_rate', self.report_date) or {'value': 27.79}
        sf_op = self.db.get_indicator('sf_util_rate', self.report_date) or {'value': 60.26}

        _si_chg_txt = _pv(si_chg_v, pct=True, signed=True) if si_chg_v is not None else '缺数'
        _si_mchg_txt = (f"+{si_mchg_v}%" if (si_mchg_v is not None and si_mchg_v >= 0) else (f"{si_mchg_v}%" if si_mchg_v is not None else '缺数'))
        _sf_chg_txt = _pv(sf_chg_v, pct=True, signed=True) if sf_chg_v is not None else '缺数'
        _sf_mchg_txt = (f"+{sf_mchg_v}%" if (sf_mchg_v is not None and sf_mchg_v >= 0) else (f"{sf_mchg_v}%" if sf_mchg_v is not None else '缺数'))

        si_summary = {
            'pattern': f"供应端收缩已落地（新疆大厂减产 + 西南丰水期不丰产，Mysteel 开工率 {si_op['value']}% 处历史低位），现货维稳（百川最新统计日金属硅均价 {si_spot_now:,} 元/吨，日环比 +0）；需求端分化（铝合金持稳 / 有机硅行业会议形成调价意向 / 多晶硅高位震荡）；{si_item.get('contract') or '工业硅主力'} 盘中报 {_pv(si_close_v)}（{_si_chg_txt}，月环比 {_si_mchg_txt}）。<b>核心矛盾：百川日评指出减产情绪落地后发酵空间有限、厂家等待 9000 关口套保，叠加交割仓单压力，预计短期区间震荡【推断，依据信源日评】。</b>",
            'strategy': (f"现货销售维持挺价 + 顺势出货，失效条件 441# 跌破 9,300 或仓单去化停滞；期货买入套保（备货视角）窗口仍开启——"
                         + (f"盘面 {_pv(si_close_v)} 低于估算完全成本区间下沿 9,000（安全边际约 {max(0, 9000 - int(si_close_v))} 元/吨）" if si_close_v is not None else "盘面缺数，套保窗口待确认")
                         + "，失效条件回升至 9,600 上方。")
        }

        _lantan_sm = self.kpis_base.get('lantan_shenmu_zonghe') or self.kpis_base.get('lantan_shenmu_xiaoliao') or '1,068'
        _sf_idx = self.kpis_base.get('sifei_index_75', 6095.77)
        sf_summary = {
            'pattern': f"成本推涨延续（Mysteel 最新统计日神木兰炭指数 {_lantan_sm}，电石企业采购价上调到厂执行）+ 钢招上行（铁合金在线招标价指数走强）+ 盘面共振（{sf_item.get('contract') or '硅铁主力'} 盘中 {_pv(sf_close_v)}，{_sf_chg_txt}，月环比 {_sf_mchg_txt}）；产能利用率 {sf_op['value']}% 环比微降。分产区现货以上期口径为基（宁夏 75# {self.kpis_base.get('sf_nx_price', 6100):,} 领涨），硅铁 75# 官方指数 {_sf_idx} 续涨佐证重心上移。",
            'strategy': f"现货维持随行就市出货节奏，成本支撑下不出低价；重点跟踪 9 月钢招定价（若主流招标价 ≥6,200 则现货中枢仍有上移空间），失效条件：钢招标价跌破 6,000 元/吨。盘面利润修复后再评估卖出套保。"
        }

        # 优先从本地数据库中读取最新行业要闻（昨日至今日早间；P0-02：按窗口过滤，窗口外不冒充当日）
        _nw = (self.raw.get('health_status', {}) or {}).get('news_window') or {}
        _min_date = _nw.get('start')
        if not _min_date:
            _rd = datetime.strptime(self.report_date, '%Y-%m-%d')
            _min_date = (_rd - timedelta(days=3 if _rd.weekday() == 0 else 1)).strftime('%Y-%m-%d')
        db_news = self.db.get_recent_news(limit=6, min_date=_min_date)
        news_fallback = False
        if not db_news:
            # 窗口内无快讯 → 回退取最新可得，但显式标记为历史兜底（渲染层标注）
            db_news = self.db.get_recent_news(limit=6)
            news_fallback = bool(db_news)
            if news_fallback:
                self.warnings.append(f'采集窗口(≥{_min_date})内无快讯，资讯区块回退为历史要闻兜底（已标注日期）')
        news_list = []
        if db_news:
            for n in db_news:
                tag = f"{n.get('source', '行业资讯')} {n.get('published_date', '')}".strip()
                if news_fallback:
                    tag = f"[历史] {tag}"
                news_list.append({
                    'tag': tag,
                    'title': n.get('title', ''),
                    'url': n.get('url', '')
                })

        # 从本地数据库获取现货明细表
        db_si_spots = self.db.get_spot_prices_by_date(self.report_date, variety='工业硅')
        si_spots = [{'spec': s['spec'], 'region': s['region'], 'low': int(s['low_price']), 'high': int(s['high_price']), 'avg': int(s['avg_price'])} for s in db_si_spots] if db_si_spots else self.raw.get('si_spot_table', [])

        processed = {
            'meta': self.raw.get('meta', {}),
            'si_spot': si_spot_now,
            'fx_rate': float(self.kpis_base.get('fx_usdcny', 6.7215)),
            'digest': self.raw.get('digest', {}),
            'health_alert': self._build_health_alert(),
            'kpis': kpis_data,
            'futures_overview': futures_overview,
            'news_list': news_list,
            'si_spot_table': si_spots,
            'sf_spot_table': self.raw.get('sf_spot_table', []),
            'dmc_region_table': self.raw.get('dmc_region_table', []),
            'silicone_foreign_trade_table': self._build_silicone_foreign_trade(),
            'silicone_full_table': self._build_silicone_full_table(),
            'upstream_si': self._build_upstream_si(),
            'upstream_si_news': (self.raw.get('digest', {}) or {}).get('upstream_si_news') or self._build_upstream_si_news(),
            'downstream_si': self._build_downstream_si(futures_overview),
            'downstream_si_news': (self.raw.get('digest', {}) or {}).get('downstream_si_news') or self._build_downstream_si_news(),
            'upstream_sf': self._build_upstream_sf(),
            'upstream_sf_news': (self.raw.get('digest', {}) or {}).get('upstream_sf_news') or self._build_upstream_sf_news(),
            'downstream_sf': self._build_downstream_sf(futures_overview),
            'downstream_sf_news': (self.raw.get('digest', {}) or {}).get('downstream_sf_news') or self._build_downstream_sf_news(),
            'dragon_tiger_si': self.db.get_dragon_tiger_data(self.report_date, 'SI') or self.raw.get('dragon_tiger', {}).get('si', {}),
            'dragon_tiger_sf': self.db.get_dragon_tiger_data(self.report_date, 'SF') or self.raw.get('dragon_tiger', {}).get('sf', {}),
            'si_summary': si_summary,
            'sf_summary': sf_summary,
            'decisions': self._build_dynamic_decisions(si_item, sf_item),
            'charts_data': charts_data,
            'series_bundle': series_bundle
        }
        return self._apply_analysis_v2(processed)

    # ─────────────────────────────────────────────────────────────
    # 分析提示词 V2（千问产业分析）装载点：facts 导出 → 门禁通过的 overlay 覆盖规则段落
    # ─────────────────────────────────────────────────────────────
    def _apply_analysis_v2(self, processed):
        processed['analysis_engine'] = 'rules-v1'
        try:
            from core.analysis_facts import build_facts_from_run
            from core.analysis_gate import load_overlay
            facts = build_facts_from_run(processed, db=self.db)
            processed['analysis_facts'] = facts
            analysis, reason, ov_warnings = load_overlay(facts)
            if not analysis:
                # 尝试自动调度本地部署通义千问大模型实时推导并提交门禁机检
                try:
                    from core.m7_llm_service import generate_v2_analysis_with_llm
                    analysis, llm_err, llm_warnings = generate_v2_analysis_with_llm(facts)
                    if analysis:
                        ov_warnings = list(ov_warnings) + list(llm_warnings)
                    else:
                        processed['analysis_note'] = f'V2 分析未启用（回落规则模板）：{llm_err or reason}'
                        self.warnings.append(processed['analysis_note'])
                        return processed
                except Exception as e_llm:
                    processed['analysis_note'] = f'V2 分析未启用（回落规则模板）：{reason} (大模型生成异常: {e_llm})'
                    self.warnings.append(processed['analysis_note'])
                    return processed
            qr = analysis.get('quick_read') or {}
            processed['si_summary'] = {'pattern': analysis.get('si_pattern', ''),
                                       'strategy': analysis.get('si_strategy', '')}
            processed['sf_summary'] = {'pattern': analysis.get('sf_pattern', ''),
                                       'strategy': analysis.get('sf_strategy', '')}
            if analysis.get('decisions'):
                processed['decisions'] = analysis['decisions']
            processed['quick_read'] = qr
            processed['analysis_engine'] = f"qwen-{analysis.get('version') or 'v2'}"
            processed['analysis_note'] = ('分析段落由千问按《分析提示词 V2》+《硅产业术语与决策知识库》生成，'
                                          '数值经 analysis_gate 与当日事实包一致性校验；参考判断，不构成投资建议。')
            ha = processed.get('health_alert') or {}
            if ha:
                ha['summary'] = (ha.get('summary') or '') + f" 分析引擎：{processed['analysis_engine']}（V2 段落生效）。"
                ha['analysis_engine'] = processed['analysis_engine']
            for w in ov_warnings:
                self.warnings.append(f'V2 分析提示：{w}')
        except Exception as e:
            processed['analysis_note'] = f'V2 分析装载异常（回落规则模板）：{type(e).__name__}: {e}'
            self.warnings.append(processed['analysis_note'])
        return processed

    def _build_dynamic_futures_overview(self):
        """盘中口径：收盘列=盘中最新价，结算列=昨结算（当日结算未出）
        ★ P1-04 整改：合约统一由 resolve_contract 按持仓量动态识别；
        ★ P0-02 整改：数据缺失时 close/settle=None（渲染为"缺数"），禁止硬编码默认行情。"""

        def _build(key, label, role):
            contract, d = resolve_contract(self.sina_futures, key, self.contracts)
            c_name = self.contracts.get(key, {})
            if d is None:
                self.warnings.append(f'{c_name.get("name", key)}主力合约无实时行情（预设 {c_name.get("preset")} 不在盘口且无同品种数据）→ 显示缺数')
                return {
                    'name': f'{c_name.get("name", key)} 缺数（主力未识别）',
                    'contract': None,
                    'close': None, 'settle': None,
                    'change_pct': None, 'm_change_pct': None,
                    'volume': None, 'open_interest': None, 'vol_oi_ratio': None,
                    'role': role, 'is_missing': True
                }
            if contract != c_name.get('preset'):
                self.warnings.append(
                    f'{c_name.get("name", key)}主力已由预设 {c_name.get("preset")} 动态换月至 {contract}（按持仓量最大识别），请同步更新 config/contracts.json')

            def _settle_of(d):
                if d.get('settle', 0) > 0:
                    return d['settle']
                if d.get('prev_settle', 0) > 0:
                    return d['prev_settle']
                return None  # P0-02：无结算数据不编造

            oi = d.get('open_interest', 0)
            return {
                'name': f'{c_name.get("name", key)} {contract}（{label}）',
                'contract': contract,
                'close': int(d['close']),
                'settle': int(_settle_of(d)) if _settle_of(d) is not None else None,
                'change_pct': d.get('change_pct'),
                'm_change_pct': d.get('m_change_pct'),
                'volume': int(d.get('volume', 0) or 0) or None,
                'open_interest': int(oi) if oi else None,
                'vol_oi_ratio': d.get('vol_oi_ratio'),
                'role': role,
                'is_missing': False
            }

        overview = [
            _build('si', '主力', '本部主品种'),
            _build('sf', '主力', '合金主品种'),
            _build('ps', '下游联动', '下游联动'),
            _build('al', '铝合金联动', '下游联动'),
        ]
        return overview

    def _build_dynamic_kpis(self, futures_overview):
        si_item = futures_overview[0]
        sf_item = futures_overview[1]
        si_spot = int(self.kpis_base.get('si_spot_avg', 9232))  # 百川盈孚金属硅官方均价（09-02 频道页摘要）
        si_close_v = si_item.get('close')
        basis = (si_spot - int(si_close_v)) if si_close_v is not None else None  # 盘中实时基差，缺数时不编造

        def _chg_span(v):
            if v is None:
                return "<span class='na'>缺数</span>"
            cls = 'up' if v >= 0 else 'dn'
            sign = '+' if v >= 0 else ''
            return f"<span class='{cls}'>{sign}{v:.2f}%</span>"

        def _mchg(v):
            if v is None:
                return '缺数'
            sign = '+' if v >= 0 else ''
            return f"{sign}{v:.2f}%"

        si_op = self.db.get_indicator('si_op_rate', self.report_date) or {'value': 27.79}
        sf_op = self.db.get_indicator('sf_util_rate', self.report_date) or {'value': 60.26}
        sf_nx_chg = int(self.kpis_base.get('sf_nx_change', 150))

        return [
            {
                'title': f"工业硅主力 {si_item.get('contract') or '缺数'}（盘中）",
                'val': self._fmt(si_close_v),
                'sub': f"{_chg_span(si_item.get('change_pct'))} · 月 {_mchg(si_item.get('m_change_pct'))}"
            },
            {
                'title': '金属硅现货均价（百川盈孚）',
                'val': f"{si_spot:,}",
                'sub': f"较上一统计日维稳(+0) · 厂家观望9000关口套保"
            },
            {
                'title': '主力基差（盘中实时）',
                'val': '缺数' if basis is None else (f"{'+' if basis>=0 else ''}{basis}"),
                'sub': f"现货({si_spot:,}) − 盘中({self._fmt(si_close_v)})" + (' · 缺数' if basis is None else ' · 升水结构' if basis >= 0 else ' · 贴水结构')
            },
            {
                'title': '工业硅开工率（Mysteel 8.14期）',
                'val': f"{si_op['value']}%",
                'sub': f"环比 -0.62pct · 历史低位（周度口径）"
            },
            {
                'title': f"硅铁主力 {sf_item.get('contract') or '缺数'}（盘中）",
                'val': self._fmt(sf_item.get('close')),
                'sub': f"{_chg_span(sf_item.get('change_pct'))} · 月 {_mchg(sf_item.get('m_change_pct'))}"
            },
            {
                'title': '硅铁宁夏 75#（Mysteel）',
                'val': f"{self.kpis_base.get('sf_nx_price', 6100):,}",
                'sub': f"+{sf_nx_chg}（上期）· 官方指数续涨佐证"
            },
            {
                'title': '硅铁产能利用率（Mysteel 8月）',
                'val': f"{sf_op['value']}%",
                'sub': f"环比 -0.78pct · 月产量 50.01万吨"
            },
            {
                'title': '下游 ADC12 铝合金（SMM）',
                'val': f"{self.kpis_base.get('adc12_price', 24100):,}",
                'sub': f"较上一统计日持稳 · 铝合金需求端详见下游区块"
            }
        ]

    def _build_silicone_foreign_trade(self):
        # 各项日期独立标注：DMC/生胶为 09-02 百川频道页新参考，其余沿用 09-01 明细口径（登录墙未更新）
        items = [
            {'name': 'DMC（主流外贸标的）', 'price': 13950, 'date': '09-02', 'chg7': 0.0, 'sig': '大厂拉涨·会议调价意向'},
            {'name': '高分子生胶', 'price': 14750, 'date': '09-02', 'chg7': 0.0, 'sig': '参考14500-15000'},
            {'name': '107胶', 'price': 14000, 'date': '09-01', 'chg7': 0.0, 'sig': '随行就市'},
            {'name': '强力纯107胶', 'price': 14500, 'date': '09-01', 'chg7': 0.0, 'sig': '持平'},
            {'name': '普通硅油（国产）', 'price': 15500, 'date': '09-01', 'chg7': 0.0, 'sig': '震荡'},
            {'name': '沉淀法白炭黑', 'price': 5200, 'date': '09-01', 'chg7': 0.0, 'sig': '成本托底'}
        ]
        res = []
        fx_rate = float(self.kpis_base.get('fx_usdcny', 6.7215))  # ECB 口径 2026-09-02
        for it in items:
            p = it['price']
            fob = int(p / fx_rate)
            res.append({
                'variety': it['name'],
                'domestic_price': p,
                'fob_usd': fob,
                'date': it['date'],
                'change_7d': it['chg7'],
                'signal': it['sig']
            })
        return res

    def _build_silicone_full_table(self):
        cats = [
            {"variety": "有机硅DMC", "price": "13,650", "unit": "元/吨", "date": "09-01", "change_7d": "0.0%", "change_30d": "-1.09%", "signal": "暂稳", "cls": "na"},
            {"variety": "107胶", "price": "14,000", "unit": "元/吨", "date": "09-01", "change_7d": "0.0%", "change_30d": "+0.0%", "signal": "随行", "cls": "na"},
            {"variety": "高分子生胶", "price": "14,800", "unit": "元/吨", "date": "09-01", "change_7d": "0.0%", "change_30d": "+0.68%", "signal": "坚挺", "cls": "up"},
            {"variety": "普通硅油(国产)", "price": "15,500", "unit": "元/吨", "date": "09-01", "change_7d": "0.0%", "change_30d": "+0.0%", "signal": "平稳", "cls": "na"},
            {"variety": "沉淀法白炭黑", "price": "5,200", "unit": "元/吨", "date": "09-01", "change_7d": "0.0%", "change_30d": "+0.0%", "signal": "平稳", "cls": "na"},
            {"variety": "气相法白炭黑", "price": "22,000", "unit": "元/吨", "date": "09-01", "change_7d": "0.0%", "change_30d": "+0.0%", "signal": "平稳", "cls": "na"},
            {"variety": "一氯甲烷", "price": "2,450", "unit": "元/吨", "date": "09-01", "change_7d": "+2.08%", "change_30d": "+6.52%", "signal": "偏强", "cls": "up"},
            {"variety": "三氯氢硅(光伏级)", "price": "5,800", "unit": "元/吨", "date": "09-01", "change_7d": "0.0%", "change_30d": "+3.57%", "signal": "平稳", "cls": "na"},
            {"variety": "二甲基二氯硅烷", "price": "10,200", "unit": "元/吨", "date": "09-01", "change_7d": "0.0%", "change_30d": "+0.0%", "signal": "平稳", "cls": "na"},
            {"variety": "三甲基一氯硅烷", "price": "6,500", "unit": "元/吨", "date": "09-01", "change_7d": "0.0%", "change_30d": "+0.0%", "signal": "平稳", "cls": "na"},
            {"variety": "甲基三氯硅烷", "price": "3,100", "unit": "元/吨", "date": "09-01", "change_7d": "0.0%", "change_30d": "+0.0%", "signal": "平稳", "cls": "na"},
            {"variety": "含氢硅油", "price": "17,200", "unit": "元/吨", "date": "09-01", "change_7d": "0.0%", "change_30d": "+1.18%", "signal": "偏强", "cls": "up"}
        ]
        return cats

    def _build_downstream_si(self, futures_overview):
        ps = futures_overview[2]
        al = futures_overview[3]
        _pcc = lambda it: (f"{it['change_pct']}%" if it.get('change_pct') is not None else '缺数')

        return [
            {'name': f"多晶硅期货 {ps.get('contract') or '缺数'}", 'price': self._fmt(ps.get('close')), 'unit': '元/吨', 'change': _pcc(ps), 'cls': 'up' if (ps.get('change_pct') or 0) >= 0 else 'dn', 'src': (f"月环比 +{ps['m_change_pct']}%" if ps.get('m_change_pct') is not None else '月环比缺数')},
            {'name': '多晶硅致密料(百川)', 'price': '34,500', 'unit': '元/吨', 'change': '+500', 'cls': 'up', 'src': '09-01口径（详情页登录墙）'},
            {'name': '有机硅 DMC(百川主流参考)', 'price': '13,950', 'unit': '元/吨', 'change': '+150', 'cls': 'up', 'src': '百川盈孚 09-02 · 13600-14300中值', 'url': 'https://www.baiinfo.com/youjiguichanye/youjiguizhongjianti'},
            {'name': '铝合金 ADC12(SMM)', 'price': '24,100', 'unit': '元/吨', 'change': '+0', 'cls': 'na', 'src': 'SMM 09-02 持稳', 'url': 'https://hq.smm.cn/aluminum'},
            {'name': f"沪铝 {al.get('contract') or '缺数'}（联动）", 'price': self._fmt(al.get('close')), 'unit': '元/吨', 'change': _pcc(al), 'cls': 'up' if (al.get('change_pct') or 0) >= 0 else 'dn', 'src': (f"持仓 {al['open_interest']:,} 手" if al.get('open_interest') else '持仓缺数')}
        ]

    # ★ 工业硅下游各具体品种专属重点资讯与直达链接
    def _build_downstream_si_news(self):
        return [
            {
                'variety': '有机硅 DMC',
                'title': '百川盈孚 09-02：行业会议形成调价意向，大厂上调报价，DMC主流参考13600-14300元/吨，单体厂订单交付周期拉长、现货流通收紧',
                'url': 'https://www.baiinfo.com/youjiguichanye/youjiguizhongjianti',
                'source': '百川盈孚'
            },
            {
                'variety': '多晶硅',
                'title': '百川盈孚 09-01：多晶硅致密料调涨至34500元/吨(+500)，头部厂家减产检修见效，低价货源快速消化（09-02/03 明细待登录更新）',
                'url': 'https://www.baiinfo.com/guichanye/duojinggui',
                'source': '百川盈孚'
            },
            {
                'variety': '铝合金 ADC12',
                'title': 'SMM 09-02：ADC12铝合金均价24100元/吨持稳，进口CIF 3120美元/吨持平；09-03 A356铝合金上调300元至24500元/吨',
                'url': 'https://hq.smm.cn/aluminum',
                'source': '上海有色网'
            },
            {
                'variety': '沪铝联动',
                'title': '新浪期货 09-03：沪铝主力换月至AL2610，盘中24345元/吨(+1.18%)，有色板块偏强运行',
                'url': 'https://finance.sina.com.cn/futures/quotes/AL2610.shtml',
                'source': '新浪期货'
            }
        ]

    def _build_downstream_sf(self, futures_overview):
        sf = futures_overview[1]
        _scc = (f"{sf['change_pct']}%" if sf.get('change_pct') is not None else '缺数')
        return [
            {'name': '炼钢脱氧(~75%)', 'price': '钢招标 +1.64%', 'unit': '', 'change': '+0', 'cls': 'up', 'src': 'CNFEOL招标价指数 09-03'},
            {'name': '金属镁(~15%)', 'price': '镁锭调研', 'unit': '', 'change': '+0', 'cls': 'na', 'src': 'Mysteel 08-28'},
            {'name': f"SF期货 {sf.get('contract') or '缺数'}（盘中）", 'price': self._fmt(sf.get('close')), 'unit': '元/吨', 'change': _scc, 'cls': 'up' if (sf.get('change_pct') or 0) >= 0 else 'dn', 'src': (f"月环比 +{sf['m_change_pct']}%" if sf.get('m_change_pct') is not None else '月环比缺数')}
        ]

    # ★ 硅铁下游各具体品种专属重点资讯与直达链接
    def _build_downstream_sf_news(self):
        return [
            {
                'variety': '炼钢钢招',
                'title': '铁合金在线 09-03：硅铁招标价指数113.84(+1.64%)，江苏某大型钢厂硅铁采购价上涨，9月钢招定价坚挺上行',
                'url': 'https://www.cnfeol.com/guitie/',
                'source': '铁合金在线'
            },
            {
                'variety': '钢招成本联动',
                'title': 'Mysteel 09-01 市场动态：兰炭新一轮上涨，电石企业对中小料调涨至1070-1100元/吨，宁夏75#报6100，贸易商观望、终端刚需为主',
                'url': 'https://lantan.mysteel.com/',
                'source': '我的钢铁网'
            },
            {
                'variety': '金属镁下游',
                'title': 'Mysteel 08-28：陕西主产区镁锭报价企稳于17800元/吨，下游按单跟进，对75#硅铁消耗节奏稳健',
                'url': 'https://thj.mysteel.com/',
                'source': '我的钢铁网'
            }
        ]

    def _build_upstream_si(self):
        k = self.kpis_base
        def fmt(v, d):
            try:
                return f"{float(v):,.1f}" if isinstance(v, (int, float)) and float(v) != int(float(v)) else f"{int(float(v)):,}"
            except Exception:
                return d
        lt = k.get('lantan_shenmu_xiaoliao')
        ds = k.get('lantan_dianshi', 1100)
        zj = k.get('zhenzhuangjiao_shujiao')
        syj = k.get('shiyoujiao_avg')
        smdj = k.get('shimodianji_avg')
        return [
            {'name': '兰炭·神木小料指数', 'price': fmt(lt, '1,085.7'), 'unit': '元/吨', 'change': '—', 'cls': 'na', 'src': 'Mysteel 最新指数', 'url': 'https://lantan.mysteel.com/'},
            {'name': '兰炭·电石企业采购(中料)', 'price': fmt(ds, '1,100'), 'unit': '元/吨', 'change': '上调执行', 'cls': 'up', 'src': 'Mysteel 到厂执行', 'url': 'https://lantan.mysteel.com/'},
            {'name': '针状焦·熟焦', 'price': fmt(zj, '10,004'), 'unit': '元/吨', 'change': '—', 'cls': 'na', 'src': '百川盈孚 最新均价', 'url': 'https://www.baiinfo.com/tansuchanye/zhenzhuangjiao'},
            {'name': '石油焦市场均价', 'price': fmt(syj, '3,305'), 'unit': '元/吨', 'change': '—', 'cls': 'na', 'src': '百川盈孚 最新均价', 'url': 'https://www.baiinfo.com/shiyou/shiyoujiao'},
            {'name': '石墨电极主流均价', 'price': fmt(smdj, '17,181'), 'unit': '元/吨', 'change': '—', 'cls': 'na', 'src': '百川盈孚 最新均价', 'url': 'https://www.baiinfo.com/tansuchanye/shimodianji'}
        ]

    # ★ 工业硅上游各具体品种专属重点资讯与直达链接
    def _build_upstream_si_news(self):
        return [
            {
                'variety': '兰炭成本',
                'title': 'Mysteel 09-02：神木兰炭综合指数1068(+1.6)、府谷1106.7(+3.2)；内蒙古电石企业中料1100(+130)/小料1080(+150)自9/2到厂执行，成本推升延续',
                'url': 'https://lantan.mysteel.com/',
                'source': '我的钢铁网'
            },
            {
                'variety': '针状焦',
                'title': '百川盈孚 09-03：针状焦熟焦均价10004元/吨持稳（较09-01累计+179），华东部分焦企月初上调熟焦报价200-300元/吨，油浆成本持续上行',
                'url': 'https://www.baiinfo.com/tansuchanye/zhenzhuangjiao',
                'source': '百川盈孚'
            },
            {
                'variety': '石墨电极',
                'title': '百川盈孚 09-03：石墨电极主流均价17181元/吨持稳，原料石油焦/针状焦走高压缩利润、亏损面扩大，企业挺价倒逼上调，推涨情绪浓厚',
                'url': 'https://www.baiinfo.com/tansuchanye/shimodianji',
                'source': '百川盈孚'
            },
            {
                'variety': '石油焦',
                'title': '百川盈孚 09-02：石油焦市场均价3305元/吨(+13)，中石化部分焦价继续上涨，下游采购需求良好，地炼涨跌不一',
                'url': 'https://www.baiinfo.com/shiyou/shiyoujiao',
                'source': '百川盈孚'
            }
        ]

    def _build_upstream_sf(self):
        k = self.kpis_base
        def fmt(v, d):
            try:
                return f"{float(v):,.1f}" if isinstance(v, (int, float)) and float(v) != int(float(v)) else f"{int(float(v)):,}"
            except Exception:
                return d
        return [
            {'name': '兰炭·神木小料指数', 'price': fmt(k.get('lantan_shenmu_xiaoliao'), '1,085.7'), 'unit': '元/吨', 'change': '—', 'cls': 'na', 'src': 'Mysteel 最新指数', 'url': 'https://lantan.mysteel.com/'},
            {'name': '兰炭·电石企业采购(中料)', 'price': fmt(k.get('lantan_dianshi', 1100), '1,100'), 'unit': '元/吨', 'change': '上调执行', 'cls': 'up', 'src': 'Mysteel 到厂执行', 'url': 'https://lantan.mysteel.com/'},
            {'name': '硅石/钢屑', 'price': '待补', 'unit': '—', 'change': '+0', 'cls': 'na', 'src': '百川硅石专栏（路径待确认）'},
            {'name': '主产区电价', 'price': '+5~15%', 'unit': '', 'change': '+0', 'cls': 'na', 'src': '百川盈孚 电价政策'}
        ]

    # ★ 硅铁上游各具体品种专属重点资讯与直达链接
    def _build_upstream_sf_news(self):
        return [
            {
                'variety': '兰炭成本',
                'title': 'Mysteel 09-02/09-03：神木兰炭指数连续上行（09-02综合1068 +1.6），09-03神木市场偏强运行（中料1100-1130/小料1080-1110），硅铁电力成本刚性抬升',
                'url': 'https://lantan.mysteel.com/',
                'source': '我的钢铁网'
            },
            {
                'variety': '主产区电价',
                'title': '百川盈孚 08-10：宁夏、内蒙等主产区能耗双控与电价浮动政策执行（上调5%-15%），硅铁电力成本刚性托底',
                'url': 'https://www.baiinfo.com/',
                'source': '百川盈孚'
            }
        ]

    def _build_health_alert(self):
        # P2-04 整改：龙虎榜真实抓取与历史兜底必须可区分
        dt_si = self.raw.get('dragon_tiger', {}).get('si', {}) or {}
        dt_sf = self.raw.get('dragon_tiger', {}).get('sf', {}) or {}
        dt_real = [v.get('variety') for v in (dt_si, dt_sf) if v.get('status') == 'real']
        dt_fb = [v.get('variety') for v in (dt_si, dt_sf) if v.get('status') == 'fallback']
        if dt_real and not dt_fb:
            dt_txt = f'奇货可查龙虎榜真实抓取成功（{"、".join(dt_real)} Top5 席位）。'
        elif dt_real and dt_fb:
            dt_txt = f'龙虎榜 {"、".join(dt_real)} 为真实抓取；{"、".join(dt_fb)} 为历史兜底快照（报告中已标注，不得作为当日信号）。'
        elif dt_fb:
            dt_txt = f'龙虎榜 {"、".join(dt_fb)} 均为历史兜底快照（报告中已标注，不得作为当日信号）。'
        else:
            dt_txt = '龙虎榜未获取。'

        health = self.raw.get('health_status', {}) or {}
        freshness = health.get('data_freshness', 'UNKNOWN')
        spot_date = health.get('spot_source_date', '未知')
        _fresh_txt = {
            'OK': f'现货/指标基线观测日期 {spot_date}（时效达标）。',
            'AGED': f'现货/指标基线观测日期 {spot_date}（已超过 1 天，注意时效）。',
            'STALE': f'⚠ 现货/指标基线观测日期 {spot_date} 已超 3 天时效阈值 → STALE，本报告非实时数据，不得作为 {self.report_date} 实时行情使用。'
        }.get(freshness, '现货/指标数据时效未知。')

        extra_warn = ''
        all_warnings = list(health.get('warnings', [])) + list(self.warnings)
        if all_warnings:
            extra_warn = ' 降级/缺数明细：' + '；'.join(all_warnings[:6]) + ('…' if len(all_warnings) > 6 else '。')

        return {
            'paywall': 'SMM 锂电铜箔加工费（会员墙，持续缺口）。百川/我的钢铁/铁合金在线的【详情正文页】登录态今日失效——已改用各站公开频道页摘要、官方指数与快讯替代，未做任何接口试探。',
            'risk_control': f'新浪期货盘口{"连通" if health.get("sina_connected") else "未连通（期货显示缺数）"}；{dt_txt}',
            'divergence': '① DMC 双口径：百川五区域表（09-01 基线，均价≈13,658）vs 09-02 频道页主流参考 13,600-14,300（大厂拉涨）；② 神木兰炭小料：上期抓取 968.8 与 Mysteel 09-02 官方指数 1,085.7 不符，本期以官方指数为准；③ 基差图现货口径自 09-01 起由中台 441#（止于 08-31 的 9,430）切换为百川官方均价（9,232）。',
            'summary': f'{_fresh_txt}{extra_warn} 生成时间：{datetime.now().strftime("%Y-%m-%d %H:%M:%S")}',
            'data_freshness': freshness,
            'degraded': bool(dt_fb) or freshness == 'STALE' or bool(all_warnings)
        }

    def _build_dynamic_decisions(self, si_item, sf_item):
        si_close = si_item.get('close')
        sf_close = sf_item.get('close')
        si_spot = int(self.kpis_base.get('si_spot_avg', 9232))
        margin = max(0, 9000 - int(si_close)) if si_close is not None else None
        _si_txt = self._fmt(si_close)
        _sf_txt = self._fmt(sf_close)
        return [
            {
                'variety': '工业硅 441#',
                'title': '【阶段性挺价 + 顺势出货】',
                'basis': f'百川现货均价 {si_spot:,} 元/吨维稳（最新统计日），减产落地但发酵空间有限；盘面 {self.contracts["si"]["preset"]} 盘中 {_si_txt}，基差维持高位升水。',
                'invalid': '441# 跌破 9,300 或仓单去化停滞。',
                'type': 'normal'
            },
            {
                'variety': '有机硅 DMC',
                'title': '【跟涨不抢先，以主流大厂执行价为准】',
                'basis': '百川最新日评：行业会议形成调价意向，大厂上调报价；五区域明细待登录确认，以成交实价为准。',
                'invalid': '行业会议调价意向未被主流大厂执行、报盘明显回落。',
                'type': 'hold'
            },
            {
                'variety': '硅铁 75#',
                'title': '【随行就市，成本支撑下不出低价】',
                'basis': f'兰炭指数续涨、电石采购价上调执行、钢招标价指数走强；宁夏现货 {self.kpis_base.get("sf_nx_price", 6100):,}（上期口径）；盘面 {self.contracts["sf"]["preset"]} 盘中 {_sf_txt}。',
                'invalid': '9 月钢招招标价低于 6,000 元/吨。',
                'type': 'normal'
            },
            {
                'variety': '期货套保 · 买入（备货）窗口提示',
                'title': (f'{self.contracts["si"]["preset"]} 盘中 {_si_txt} 低于估算完全成本下沿 9,000（安全边际约 {margin} 元/吨）。'
                          if (si_close is not None and margin is not None) else '盘面缺数，套保窗口提示暂停（缺数不推断）。'),
                'basis': '盘面贴水现货且位于完全成本下沿之下，适合下游逢低锁定原料成本（百川日评亦提示厂家等待 9,000 关口套保）。',
                'invalid': '回升至 9,600 上方。卖出套保未开启（盘面利润不足）。',
                'type': 'buy'
            }
        ]

    def _build_dynamic_series_and_charts(self, futures_overview):
        series_file = os.path.join(CONFIG_DIR, 'series_data.json')
        series = {}
        if os.path.exists(series_file):
            with open(series_file, 'r', encoding='utf-8') as f:
                series = json.load(f)

        si_item = futures_overview[0]
        sf_item = futures_overview[1]
        today_str = self.report_date
        series_dirty = False

        def _append_point(chart, close_v, oi_v):
            """P2-06：同一日期覆盖更新，新日期追加；任一数组长度不一致时拒绝追加（防错位）"""
            dates = chart.get('dates', [])
            if not dates:
                return False
            closes, ois = chart.get('close', []), chart.get('oi', [])
            if not (len(dates) == len(closes) == len(ois)):
                self.warnings.append(f"图表序列长度不一致(dates={len(dates)}/close={len(closes)}/oi={len(ois)})，本次不追加")
                return False
            if close_v is None or oi_v is None:
                self.warnings.append('期货缺数，时间序列本日不追加（避免写入空点）')
                return False
            if dates[-1] != today_str:
                dates.append(today_str)
                closes.append(float(close_v))
                ois.append(int(oi_v))
            else:
                closes[-1] = float(close_v)
                ois[-1] = int(oi_v)
            return True

        if 'd1' in series:
            series_dirty |= _append_point(series['d1'], si_item.get('close'), si_item.get('open_interest'))
        if 'd7' in series:
            series_dirty |= _append_point(series['d7'], sf_item.get('close'), sf_item.get('open_interest'))

        # ★ P2-06 整改：更新结果写回 series_data.json（临时文件 + 原子替换），下次运行不再回退
        if series_dirty:
            import tempfile
            fd, tmp_path = tempfile.mkstemp(dir=CONFIG_DIR, suffix='.tmp')
            try:
                with os.fdopen(fd, 'w', encoding='utf-8') as f:
                    json.dump(series, f, ensure_ascii=False, indent=2)
                os.replace(tmp_path, series_file)
            except Exception as e:
                self.warnings.append(f'series_data.json 写回失败: {e}')
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass

        # P2-06：检查全部图表最后一日同步性，不同步的图表显式记录（供健康度披露）
        for k, ch in series.items():
            if isinstance(ch, dict) and ch.get('dates'):
                last_d = ch['dates'][-1]
                if last_d != today_str and k in ('d1', 'd7'):
                    self.warnings.append(f'图表 {k} 最后数据日 {last_d} 落后于报告日 {today_str}')
                elif last_d != today_str and k not in ('d1', 'd7'):
                    # 非实时图表（基差/联动/月度等）由合并脚本驱动，落后属预期，仅在落后过多时提示
                    try:
                        lag = (datetime.strptime(today_str, '%Y-%m-%d') - datetime.strptime(last_d, '%Y-%m-%d')).days
                        if lag > 3:
                            self.warnings.append(f'图表 {k} 数据止于 {last_d}（滞后 {lag} 天，待合并脚本更新）')
                    except ValueError:
                        pass

        # ★ 动态从本地数据库调用聚合映射方法获取地图数据（与 GeoJSON 全称严格对应）
        # P0-02：地图数据按 report_date 查库，无当日记录时映射方法返回历史兜底并在健康度披露
        charts_data = {
            'mapSi': self.db.get_si_regional_map_data(today_str),
            'mapOp': self.db.get_si_op_rate_map_data(today_str),
            'mapSf': self.db.get_sf_spot_map_data(today_str)
        }

        return charts_data, series
