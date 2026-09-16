# -*- coding: utf-8 -*-
"""
analysis_facts.py — 分析事实包导出器（提示词的唯一数值来源，M7-Q3 分析提示词 v2 配套）

设计（对齐 analysis/硅产业术语与决策知识库.md §6）：
1. facts 是"当日采集/沉淀数据"的机读快照：期货盘面与均线、现货与规格价、期现价差、
   开工率/产能利用率、注册仓单、成本带、当日快讯、数据健康度。
2. 分析段落可引用的每一个数字都必须出现在 facts 的取值或 derived 派生量中；
   派生量（Δ基差、安全边际、规格价差等）由本模块按同口径算式预先算出，模型不得自行运算出新数字。
3. 缺数一律 None（渲染"缺数"），禁止用历史值或默认值顶替（2026-09-07 审查 P0-02 红线）。

用法：
  实时流水线：main.py 在分析后调用 build_facts_from_run(analyzed, db) → data/analysis_facts_latest.json
  离线复盘/A/B：python -m core.analysis_facts --date 2026-09-14 [--html reports/每日AI研报_20260914.html] [--out <path>]
"""
import os
import io
import re
import json
import argparse
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(BASE_DIR, 'config')
DATA_DIR = os.path.join(BASE_DIR, 'data')
SERIES_PATH = os.path.join(CONFIG_DIR, 'series_data.json')
FACTS_PATH = os.path.join(DATA_DIR, 'analysis_facts_latest.json')

# 本系统成本带口径（估算，负责人校准项；见知识库 §4）
COST_BAND = {'cash_cost': 8400, 'full_cost_low': 9000, 'full_cost_high': 9600}
BASIS_ABS_NOTE = 800          # 期现价差异常阈值（本系统口径）
_GRADE_KEYS = ('441', '421', '553', '3303')
# 品种键 → (合约前缀, series 键)
_VARIETIES = {'si': 'SI', 'sf': 'SF', 'ps': 'PS', 'al': 'AL'}


def io_read(p):
    return io.open(p, encoding='utf-8').read()


def _r(v, nd=2):
    if v is None or v == '':
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return round(f, nd)


def _last(a):
    return a[-1] if a else None


def _prev(a):
    return a[-2] if len(a) >= 2 else None


def _ma_state(close, ma20, ma20_dir):
    """趋势位置三态（知识库 §3.3 固定用语）"""
    if close is None or ma20 is None:
        return '缺数'
    if close > ma20:
        return '站稳 MA20' if ma20_dir in ('up', 'flat', None) else 'MA20 上方回落'
    return '承压 MA20' if ma20_dir == 'down' else 'MA20 上方回落'


def _series_upto(series, key, upto_date, field):
    ch = series.get(key, {}) or {}
    dates, vals = ch.get('dates', []) or [], ch.get(field, []) or []
    if not dates or not vals:
        return []
    n = len(dates)
    if upto_date:
        idx = [i + 1 for i, d in enumerate(dates) if d <= upto_date]
        if not idx:
            return []
        n = max(idx)
    return vals[:n]


def _ma(arr, win):
    if not arr or len(arr) < win:
        return None
    return _r(sum(arr[-win:]) / win, 1)


def _ma_dir(arr, win):
    if not arr or len(arr) < win + 1:
        return None
    cur = sum(arr[-win:]) / win
    old = sum(arr[-win - 1:-1]) / win
    if cur > old + 1e-9:
        return 'up'
    if cur < old - 1e-9:
        return 'down'
    return 'flat'


def _parse_html_facts(html_path):
    """离线复盘：从该期研报 HTML 取"该期读者实际所见"的盘面与规格价数字。"""
    if not html_path or not os.path.exists(html_path):
        return {'futures_from_html': [], 'spot_from_html': []}
    import html as H
    t = re.sub(r'\|+', '|', H.unescape(re.sub(r'<[^>]+>', '|', io_read(html_path))))
    cells = [c.strip() for c in t.split('|') if c.strip()]

    def num(x):
        v = re.sub(r'[^\d.\-]', '', x or '')
        try:
            return float(v) if re.match(r'^-?\d', v or '') else None
        except ValueError:
            return None

    futures, spot_rows = [], []
    for i, c in enumerate(cells):
        m = re.match(r'^(工业硅|硅铁|多晶硅|沪铝)\s*([A-Z]{2}\d{4})', c)
        if m and i + 6 < len(cells) and num(cells[i + 1]):
            futures.append({'name': c, 'variety': m.group(1), 'contract': m.group(2),
                            'close': num(cells[i + 1]), 'settle': num(cells[i + 2]),
                            'change_pct': num(cells[i + 3]), 'm_change_pct': num(cells[i + 4]),
                            'volume': num(cells[i + 5]), 'open_interest': num(cells[i + 6])})
        if c in ('441#', '421#', '553#', '3303#') and i + 2 < len(cells) and '~' in cells[i + 1]:
            nums = re.findall(r'[\d,]{3,}', cells[i + 1])
            av = re.sub(r'[^\d]', '', cells[i + 2])
            spot_rows.append({'spec': c, 'avg': float(av) if av.isdigit() else None,
                              'lo': float(re.sub(r'[^\d]', '', nums[0])) if nums else None,
                              'hi': float(re.sub(r'[^\d]', '', nums[1])) if len(nums) > 1 else None})
    return {'futures_from_html': futures, 'spot_from_html': spot_rows}


def _resolve_futures(aux, analyzed, prefix):
    """某品种盘面数字：实时 analyzed 优先 → 该期 HTML → 全缺则 None（缺数）"""
    out = {'contract': None, 'close': None, 'settle': None, 'change_pct': None,
           'm_change_pct': None, 'volume': None, 'open_interest': None}
    for f in aux.get('futures_from_html', []):
        if (f.get('contract') or '').startswith(prefix):
            out.update({'contract': f['contract'], 'close': _r(f.get('close'), 0), 'settle': _r(f.get('settle'), 0),
                        'change_pct': _r(f.get('change_pct')), 'm_change_pct': _r(f.get('m_change_pct')),
                        'volume': _r(f.get('volume'), 0), 'open_interest': _r(f.get('open_interest'), 0)})
            break
    for it in (analyzed or {}).get('futures_overview', []) or []:
        if (it.get('contract') or '').upper().startswith(prefix):
            out.update({'contract': it.get('contract') or out['contract'],
                        'close': _r(it.get('close'), 0) if it.get('close') is not None else out['close'],
                        'settle': _r(it.get('settle'), 0) if it.get('settle') is not None else out['settle'],
                        'change_pct': _r(it.get('change_pct')) if it.get('change_pct') is not None else out['change_pct'],
                        'm_change_pct': _r(it.get('m_change_pct')) if it.get('m_change_pct') is not None else out['m_change_pct'],
                        'open_interest': _r(it.get('open_interest'), 0) if it.get('open_interest') is not None else out['open_interest']})
            break
    return out


def _grade_averages(db, rd, aux):
    """分牌号现货均价。取 ≤rd 的最近一次观测日（基线按自身观测日入库，跨日常落在 T-1），
    并把观测日一并返回，供分析段落如实标注日期——不得把 T-1 观测当成当日数。"""
    obs = rd
    buckets = {}
    if db is not None:
        try:
            obs = db.latest_spot_date_upto(rd, variety='工业硅') or rd
        except Exception:
            obs = rd
        try:
            rows = db.get_spot_prices_by_date(obs, variety='工业硅') or []
        except Exception:
            rows = []
        for r in rows:
            spec = r.get('spec') or ''
            for g in _GRADE_KEYS:
                if spec.startswith(g):
                    v = _r(r.get('avg_price'), 0)
                    if v:
                        buckets.setdefault(g + '#', []).append(v)
    out = {}
    for g, vs in buckets.items():
        out[g] = {'avg': _r(sum(vs) / len(vs), 0), 'lo': _r(min(vs), 0), 'hi': _r(max(vs), 0), 'n': len(vs)}
    if not out:
        obs = None
        for r in aux.get('spot_from_html', []):
            if r.get('avg'):
                out[r['spec']] = {'avg': _r(r['avg'], 0), 'lo': _r(r['lo'], 0), 'hi': _r(r['hi'], 0), 'n': 1}
    return out, obs


def build_facts(report_date=None, db=None, analyzed=None, html_report=None):
    """组装事实包。数据优先级：实时 analyzed > 该期 HTML > 本地库按日行 > series 沉淀。"""
    series = json.loads(io_read(SERIES_PATH)) if os.path.exists(SERIES_PATH) else {}
    rd = report_date or (analyzed or {}).get('meta', {}).get('report_date') or datetime.now().strftime('%Y-%m-%d')
    aux = _parse_html_facts(html_report)

    # ── 1. 盘面与均线（MA 一律取 series 截至该日，避免实时盘口样本不足） ──
    si_arr, sf_arr = _series_upto(series, 'd1', rd, 'close'), _series_upto(series, 'd7', rd, 'close')
    fut = {}
    for key, prefix in _VARIETIES.items():
        arr = {'si': si_arr, 'sf': sf_arr}.get(key, [])
        f = _resolve_futures(aux, analyzed, prefix)
        if f['close'] is None and arr:
            f['close'] = _r(_last(arr), 0)
            f['contract_note'] = '收盘取 series 沉淀值'
        f['ma5'] = _ma(arr, 5)
        f['ma20'] = _ma(arr, 20)
        f['ma20_dir'] = _ma_dir(arr, 20)
        f['ma_state'] = _ma_state(f['close'], f['ma20'], f['ma20_dir'])
        f['oi'] = f['open_interest']
        fut[key] = f

    # ── 2. 现货与期现价差 ──
    basis_arr, spot_arr = _series_upto(series, 'd3', rd, 'basis'), _series_upto(series, 'd3', rd, 'spot')
    basis, basis_prev = _r(_last(basis_arr), 0), _r(_prev(basis_arr), 0)
    si_spot_avg = _r(_last(spot_arr), 0)
    for k in (analyzed or {}).get('kpis', []) or []:
        if '现货均价' in (k.get('title') or ''):
            v = re.sub(r'[^\d.]', '', k.get('val') or '')
            if v:
                si_spot_avg = _r(v, 0)
    grades, grades_obs = _grade_averages(db, rd, aux)
    if si_spot_avg is None and fut['si']['close'] is not None:
        si_spot_avg = _r((grades.get('441#') or {}).get('avg'), 0)
    if basis is None and si_spot_avg is not None and fut['si']['close'] is not None:
        basis = _r(si_spot_avg - fut['si']['close'], 0)

    # ── 3. 供给与库存（指标同样取 ≤rd 最近观测日并记录观测日，避免把 T-1 当今日） ──
    obs_log = {'spot_grades': grades_obs}

    def _ind(key, region='全国'):
        if db is None:
            return None
        try:
            d = db.latest_indicator_date(key, region, rd) or rd
            row = db.get_indicator(key, d, region)
            if not row:
                return None
            obs_log[f'{key}:{region}'] = d
            return _r(row.get('value'), 2)
        except Exception:
            return None

    si_op = _ind('si_op_rate')
    sf_util = _ind('sf_util_rate')
    op_by_prov = {p: _ind('si_op_rate_prov', p) for p in ('新疆', '云南', '四川', '内蒙古', '宁夏', '甘肃', '青海')}
    w_arr, w_sf_arr = _series_upto(series, 'd4', rd, 'vals'), _series_upto(series, 'd10', rd, 'vals')
    warrant_si, warrant_si_prev, warrant_sf = _r(_last(w_arr), 0), _r(_prev(w_arr), 0), _r(_last(w_sf_arr), 0)

    # ── 4. 派生量（唯一允许引用的算式结果） ──
    derived = {}
    if basis is not None and basis_prev is not None:
        derived['basis_delta'] = _r(basis - basis_prev, 0)
    if si_spot_avg is not None and fut['si']['close'] is not None:
        derived['basis_from_inputs'] = _r(si_spot_avg - fut['si']['close'], 0)
    if fut['si']['close'] and fut['sf']['close']:
        derived['si_over_sf'] = _r(fut['si']['close'] / fut['sf']['close'], 2)
    g421, g441 = (grades.get('421#') or {}).get('avg'), (grades.get('441#') or {}).get('avg')
    if g421 and g441:
        derived['grade_spread_421_441'] = _r(g421 - g441, 0)
    if g441 and fut['si']['close']:
        derived['grade_spread_441_minus_futures'] = _r(g441 - fut['si']['close'], 0)
    if fut['si']['close']:
        derived['safety_margin_to_full_cost_low'] = _r(max(0, COST_BAND['full_cost_low'] - fut['si']['close']), 0)
        derived['gap_to_full_cost_low'] = _r(COST_BAND['full_cost_low'] - fut['si']['close'], 0)
        derived['gap_to_cash_cost'] = _r(COST_BAND['cash_cost'] - fut['si']['close'], 0)
    if warrant_si is not None and warrant_si_prev is not None:
        derived['warrant_si_chg'] = _r(warrant_si - warrant_si_prev, 0)
    if fut['si']['ma5'] and fut['si']['ma20']:
        derived['ma5_minus_ma20'] = _r(fut['si']['ma5'] - fut['si']['ma20'], 1)

    # ── 5. 快讯与健康度 ──
    news_refs = []
    if db is not None:
        try:
            for n in db.get_recent_news(limit=6):
                news_refs.append({'title': n.get('title'), 'source': n.get('source'),
                                  'published_date': n.get('published_date'), 'url': n.get('url')})
        except Exception:
            pass
    health = (analyzed or {}).get('health_alert', {}) or {}

    return {
        'schema': 'm7.analysis_facts/1',
        'report_date': rd,
        'built_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'futures': {
            'si': {k: fut['si'].get(k) for k in ('contract', 'close', 'settle', 'change_pct', 'm_change_pct',
                                                  'open_interest', 'ma5', 'ma20', 'ma20_dir', 'ma_state')},
            'sf': {k: fut['sf'].get(k) for k in ('contract', 'close', 'settle', 'change_pct', 'm_change_pct',
                                                 'open_interest', 'ma5', 'ma20', 'ma20_dir', 'ma_state')},
            'ps': {k: fut['ps'].get(k) for k in ('contract', 'close', 'change_pct', 'm_change_pct')},
            'al': {k: fut['al'].get(k) for k in ('contract', 'close', 'change_pct', 'm_change_pct')},
        },
        'spot': {'si_spot_avg': si_spot_avg, 'si_spot_by_grade': grades, 'grades_obs_date': grades_obs},
        'basis': {'value': basis, 'prev': basis_prev,
                  'basis_of': '基差图口径 = 现货基准 − 主力结算（series d3，周/日采样）',
                  'realtime_basis_of': '实时基差口径 = 百川金属硅综合均价 − 主力盘中收盘（derived.basis_from_inputs）',
                  'sign_name': (None if basis is None else
                                ('升水（现货强于盘面）' if basis > 0 else
                                 ('贴水（盘面强于现货）' if basis < 0 else '平价'))),
                  'abs_note_threshold': BASIS_ABS_NOTE},
        'supply': {'si_op_rate': si_op, 'sf_util_rate': sf_util, 'si_op_rate_by_prov': op_by_prov},
        'observations': obs_log,
        'inventory': {'warrant_si': warrant_si, 'warrant_si_prev': warrant_si_prev, 'warrant_sf': warrant_sf},
        'cost': dict(COST_BAND, source='本系统估算成本带口径（知识库 §4，负责人校准项）'),
        'news_refs': news_refs,
        'derived': derived,
        'data_health': {'freshness': health.get('data_freshness'), 'degraded': health.get('degraded'),
                        'note': health.get('summary')}
    }


def fact_numbers(facts):
    """facts 中全部可引用数字：只取**数值叶节点** + 合约代码 + 报告/发布日期。
    说明性字符串（口径注记、来源、健康度文案）不参与授权，避免把文案里的零散数字变成引用许可。"""
    nums = set()

    def add(x):
        try:
            f = float(x)
        except (TypeError, ValueError):
            return
        # 正负号不敏感授权（模型可能写"收敛 121"而非"−121"）
        if f == int(f):
            for g in (int(f), abs(int(f))):
                nums.add(str(g))
                nums.add(f'{g:,}')
        else:
            for nd in (1, 2):
                r = round(f, nd)
                nums.update({str(r), f'{r:,}', str(abs(r)), f'{abs(r):,}',
                             str(int(abs(r))) if abs(r) == int(abs(r)) else str(abs(r))})

    def walk(v):
        if isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, (list, tuple)):
            for x in v:
                walk(x)
        elif isinstance(v, (int, float)) and not isinstance(v, bool):
            add(v)

    walk({k: v for k, v in facts.items() if k != 'news_refs'})
    # 观测日期（spot/indicator 的 obs 日、报告日）允许以 2026 / 09 / 14 / 09-14 / 9月14日 形式引用
    raw = json.dumps(facts, ensure_ascii=False, default=str)
    for iso in re.findall(r'\d{4}-\d{2}-\d{2}', raw):
        for tok in re.findall(r'\d+', iso):
            add(int(tok))
    for key in ('si', 'sf', 'ps', 'al'):
        for tok in re.findall(r'\d+', (facts['futures'].get(key, {}) or {}).get('contract') or ''):
            nums.add(tok)
    for n in facts.get('news_refs', []):          # 快讯只授权其发布日期
        for tok in re.findall(r'\d+', n.get('published_date') or ''):
            add(tok)
    rd = facts.get('report_date') or ''
    for tok in re.findall(r'\d+', rd):
        add(tok)
    digits = re.sub(r'\D', '', rd)
    if len(digits) == 8:
        nums |= {digits[4:6], digits[6:], digits[4:], str(int(digits[4:6])), str(int(digits[6:])), digits[:4]}
    for tok in ('2026', '2025', '2024'):
        nums.add(tok)
    return nums


def build_facts_from_run(analyzed, db=None):
    """实时流水线入口：落盘 data/analysis_facts_latest.json 供门禁与提示词消费。"""
    facts = build_facts(report_date=(analyzed or {}).get('meta', {}).get('report_date'),
                        db=db, analyzed=analyzed)
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(FACTS_PATH, 'w', encoding='utf-8') as f:
            json.dump(facts, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
    return facts


def main():
    ap = argparse.ArgumentParser(description='导出分析事实包')
    ap.add_argument('--date', default=None)
    ap.add_argument('--html', default=None, help='该期研报 HTML（离线复盘取当日所见数字）')
    ap.add_argument('--out', default=None)
    args = ap.parse_args()

    db = None
    try:
        from core.database import MarketDatabase
        db = MarketDatabase()
    except Exception:
        db = None
    html = args.html
    if html and not os.path.isabs(html):
        html = os.path.join(BASE_DIR, html)
    facts = build_facts(report_date=args.date, db=db, html_report=html)
    out = args.out or FACTS_PATH
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(facts, f, ensure_ascii=False, indent=2)
    si, bs = facts['futures']['si'], facts['basis']
    print(f'facts → {out}')
    print(f"  日期={facts['report_date']} SI={si['contract']}/{si['close']} {si['ma_state']}(MA5 {si['ma5']}/MA20 {si['ma20']})")
    print(f"  基差={bs['value']}（前值 {bs['prev']}）{bs['sign_name'] or '缺数'} ｜ 开工率={facts['supply']['si_op_rate']} ｜ 仓单={facts['inventory']['warrant_si']}")
    print(f"  派生量={facts['derived']}")
    print(f"  可引用数字 {len(fact_numbers(facts))} 个")


if __name__ == '__main__':
    main()
