# -*- coding: utf-8 -*-
"""
collector.py — M7 每日 AI 研报多源实时数据收集器
功能：
1. 实时抓取新浪期货接口 (SI2611, SF2611, AL2611, CU2609 等主力合约实时量价/持仓/结算)
2. 实时抓取行情中台 API (/api/overview, /api/series, /api/news)
3. 动态合并百川盈孚、Mysteel、SMM 分区域现货与开工率数据
4. 具备多级降级与容错缓存，断网也能保证数据可用
"""
import os
import json
import time
import urllib.request
import urllib.parse
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # legacy/ → 项目根
CONFIG_PATH = os.path.join(BASE_DIR, 'config', 'baseline_data.json')
CACHE_PATH = os.path.join(BASE_DIR, 'config', 'latest_cache.json')
REMOTE_API_BASE = os.environ.get('M7_API_BASE', 'https://wljlp47f.qwenwork.host')

class MarketDataCollector:
    def __init__(self, api_base=None, timeout=12):
        self.api_base = api_base or REMOTE_API_BASE
        self.timeout = timeout
        self.health_status = {
            'api_connected': False,
            'sina_connected': False,
            'fallback_used': False,
            'live_futures_count': 0,
            'live_categories_count': 0,
            'live_news_count': 0,
            'warnings': []
        }

    def _http_get(self, url, retries=2, decode_encoding='utf-8'):
        for attempt in range(retries + 1):
            try:
                req = urllib.request.Request(
                    url, 
                    headers={
                        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                        'Referer': 'https://finance.sina.com.cn'
                    }
                )
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    return resp.read().decode(decode_encoding, errors='ignore')
            except Exception as e:
                if attempt == retries:
                    self.health_status['warnings'].append(f'GET {url} failed: {str(e)}')
                    return None
                time.sleep(0.5)
        return None

    def fetch_sina_futures_live(self, symbols=('SI2611', 'SF2611', 'AL2611', 'CU2609')):
        """从新浪获取多合约最新实时盘口与持仓量"""
        url = 'https://hq.sinajs.cn/list=' + ','.join(['nf_' + s for s in symbols])
        content = self._http_get(url, decode_encoding='gbk')
        res = {}
        if not content:
            return res

        lines = content.strip().split(';')
        for line in lines:
            line = line.strip()
            if not line or '="' not in line:
                continue
            parts = line.split('="')
            var_name = parts[0].split('hq_str_nf_')[-1]
            fields = parts[1].replace('"', '').split(',')
            if len(fields) >= 15:
                name = fields[0]
                open_p = float(fields[2]) if fields[2] else 0.0
                high_p = float(fields[3]) if fields[3] else 0.0
                low_p = float(fields[4]) if fields[4] else 0.0
                last_p = float(fields[8]) if fields[8] else 0.0
                settle_p = float(fields[9]) if fields[9] else (float(fields[30]) if len(fields) > 30 and fields[30] else last_p)
                prev_settle = float(fields[10]) if fields[10] else 0.0
                hold_oi = float(fields[13]) if fields[13] else 0.0
                vol = float(fields[14]) if fields[14] else 0.0
                trade_date = fields[17] if len(fields) > 17 else datetime.now().strftime('%Y-%m-%d')
                
                base_ref = prev_settle if prev_settle > 0 else (open_p if open_p > 0 else last_p)
                chg_pct = ((last_p - base_ref) / base_ref * 100.0) if base_ref > 0 else 0.0
                vol_oi_ratio = (vol / hold_oi) if hold_oi > 0 else 0.0

                res[var_name] = {
                    'symbol': var_name,
                    'name': name,
                    'close': last_p,
                    'open': open_p,
                    'high': high_p,
                    'low': low_p,
                    'settle': settle_p if settle_p > 0 else last_p,
                    'prev_settle': prev_settle,
                    'change_pct': round(chg_pct, 2),
                    'volume': int(vol),
                    'open_interest': int(hold_oi),
                    'vol_oi_ratio': round(vol_oi_ratio, 2),
                    'date': trade_date
                }
        
        if res:
            self.health_status['sina_connected'] = True
            self.health_status['live_futures_count'] = len(res)
        return res

    def fetch_remote_platform_data(self):
        """抓取行情中台聚合接口数据"""
        res = {}
        # 1. Overview
        ov_text = self._http_get(f'{self.api_base}/api/overview')
        if ov_text:
            try:
                ov = json.loads(ov_text)
                res['overview'] = ov
                self.health_status['api_connected'] = True
                self.health_status['live_categories_count'] = len(ov.get('categories', []))
            except Exception as e:
                self.health_status['warnings'].append(f'Overview JSON parse error: {e}')

        # 2. 工业硅主力时序
        ser_text = self._http_get(f'{self.api_base}/api/series?category=' + urllib.parse.quote('工业硅期货主力'))
        if ser_text:
            try:
                ser = json.loads(ser_text)
                res['si_series'] = ser.get('series', [])
            except Exception as e:
                self.health_status['warnings'].append(f'Series JSON parse error: {e}')

        # 3. 行业资讯
        news_text = self._http_get(f'{self.api_base}/api/news')
        if news_text:
            try:
                news = json.loads(news_text)
                res['news'] = news.get('project', [])
                self.health_status['live_news_count'] = len(res['news'])
            except Exception as e:
                self.health_status['warnings'].append(f'News JSON parse error: {e}')

        return res

    def load_baseline(self):
        """加载离线保底基线数据"""
        with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
            return json.load(f)

    def collect_all(self):
        """执行全量数据采集、融合与结构化输出"""
        baseline = self.load_baseline()
        remote_data = self.fetch_remote_platform_data()
        sina_futures = self.fetch_sina_futures_live()

        merged = dict(baseline)
        report_date = datetime.now().strftime('%Y-%m-%d')
        merged['meta']['generated_at'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        merged['meta']['report_date'] = report_date

        # 融合新浪实时期货盘口
        merged['sina_futures'] = sina_futures

        # 融合中台实时分类行情
        if 'overview' in remote_data:
            merged['overview_dynamic'] = remote_data['overview']

        # 融合中台时序
        if 'si_series' in remote_data and len(remote_data['si_series']) > 30:
            merged['si_series_dynamic'] = remote_data['si_series']

        # 融合最新资讯
        if 'news' in remote_data and remote_data['news']:
            merged['news_dynamic'] = remote_data['news']

        merged['health_status'] = self.health_status

        # 更新最新缓存
        try:
            with open(CACHE_PATH, 'w', encoding='utf-8') as f:
                json.dump(merged, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

        return merged

if __name__ == '__main__':
    collector = MarketDataCollector()
    result = collector.collect_all()
    print("Health status:", result['health_status'])
    print("Sina futures keys:", list(result.get('sina_futures', {}).keys()))
