# -*- coding: utf-8 -*-
"""
analysis_gate.py — 千问分析段落 V2 的出报门禁（配套 analysis/分析提示词_v2.md §四）

职责（机检，不靠人工复查）：
1. 结构：必填字段、decisions 恰好 4 条、quick_read 四项齐；
2. 三要素：全文必须覆盖 基差 / 升水或贴水 / 锁价；
3. 数值一致性：正文每个数字都必须在 facts 取值或 derived 派生量中出现（防编造、防自行运算）；
4. 合规与套话：禁投资建议类词、禁价格协同暗示、禁无信息量套话；
5. 缺数与降级：facts 为 null 的字段不得被当作当日实数引用；降级日必须显式标注。

通过 → 写 config/analysis_overlay.json（带 facts 指纹），core/engine.py 仅在指纹匹配时启用；
不通过 → 返回错误清单，main.py 回落规则模板并在数据健康度标注"分析降级"。
"""
import os
import re
import json
import hashlib
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(BASE_DIR, 'config')
OVERLAY_PATH = os.path.join(CONFIG_DIR, 'analysis_overlay.json')

REQUIRED_TEXT_KEYS = ('si_pattern', 'si_strategy', 'sf_pattern', 'sf_strategy')
REQUIRED_QUICK = ('basis', 'ma', 'price_lock_window', 'collection_window')

# §四.6 合规禁用
BANNED_COMPLIANCE = ('投资建议', '必涨', '必跌', '目标价', '建议买入', '建议卖出', '建仓手数', '止损',
                     '一致挺价', '协同提价', '联合提价', '价格联盟')
# §四.7 套话禁用
BANNED_CLICHE = ('稳中趋强', '震荡整理', '受多重因素影响', '有待观察', '建议关注', '适当调整',
                 '总体平稳', '情绪面主导', '行业共识')
# 三要素
THREE_ELEMENTS = ('基差', ('升水', '贴水'), '锁价')

_NUM_RE = re.compile(r'\d[\d,]*(?:\.\d+)?')
_DATEISH_RE = re.compile(r'\b\d{1,2}-\d{1,2}\b')
_MA_TOKEN_RE = re.compile(r'MA\d+')      # MA5/MA20 是术语窗口，非引用数值
_SPEC_TOKEN_RE = re.compile(r'\d{2,4}#')  # 75#/421#/441#/553#/3303# 是牌号标签，非引用数值
_MODULE_TOKEN_RE = re.compile(r'\bM[1-9]\b')  # M1–M9 是模块编号，非引用数值
_LEN_MIN, _LEN_MAX = 60, 460


def _clean_for_scan(t):
    """扫描前剥离结构性记号：日期区间(09-14)、均线窗口(MA20)、牌号标签(421#)、模块编号(M2)。
    合约号（SI2611）保留，其数字由 facts 授权。"""
    for rx in (_MODULE_TOKEN_RE, _SPEC_TOKEN_RE, _MA_TOKEN_RE, _DATEISH_RE):
        t = rx.sub(' ', t)
    return t


def _norm(tok):
    return tok.replace(',', '').rstrip('.')


def _texts(analysis):
    """参与校验的全部正文文本"""
    out = []
    for k in REQUIRED_TEXT_KEYS:
        out.append(str(analysis.get(k) or ''))
    for k in REQUIRED_QUICK:
        out.append(str((analysis.get('quick_read') or {}).get(k) or ''))
    for d in analysis.get('decisions') or []:
        out += [str(d.get('title') or ''), str(d.get('basis') or ''), str(d.get('invalid') or '')]
    return [t for t in out if t.strip()]


def _authorized_numbers(facts):
    from core.analysis_facts import fact_numbers
    nums = set(fact_numbers(facts))
    # 规格/牌号等以 key 形式存在的数字（"441#" → 441）与成本带口径同样可引用
    for g in ((facts.get('spot') or {}).get('si_spot_by_grade') or {}):
        for tok in re.findall(r'\d+', str(g)):
            nums.add(tok)
    for k, v in (facts.get('cost') or {}).items():
        if isinstance(v, (int, float)):
            nums.add(str(int(v)))
            nums.add(f'{int(v):,}')
    nums.update({'0', '0.0'})
    return nums


def check(analysis, facts):
    """返回 (ok, errors[], warnings[])"""
    errors, warnings = [], []

    # ── 1. 结构 ──
    if not isinstance(analysis, dict):
        return False, ['输出不是 JSON 对象'], []
    for k in REQUIRED_TEXT_KEYS:
        if not str(analysis.get(k) or '').strip():
            errors.append(f'缺字段 {k}')
    qr = analysis.get('quick_read') or {}
    for k in REQUIRED_QUICK:
        if not str(qr.get(k) or '').strip():
            errors.append(f'quick_read 缺 {k}')
    decs = analysis.get('decisions') or []
    if len(decs) != 4:
        errors.append(f'decisions 需 4 条，实际 {len(decs)}')
    for i, d in enumerate(decs, 1):
        if not str(d.get('invalid') or '').strip():
            errors.append(f'决策{i} 缺失效条件 invalid')
        if not str(d.get('title') or '').strip():
            errors.append(f'决策{i} 缺 title')
    if str(analysis.get('report_date') or '') != str(facts.get('report_date') or ''):
        errors.append(f"report_date 不匹配（分析 {analysis.get('report_date')} vs facts {facts.get('report_date')}）")

    texts = _texts(analysis)
    full = '\n'.join(texts)

    # ── 2. 三要素 ──
    for el in THREE_ELEMENTS:
        keys = el if isinstance(el, tuple) else (el,)
        if not any(k in full for k in keys):
            errors.append(f'三要素缺失：{"或".join(keys)}')

    # ── 3. 数值一致性（核心：防编造、防自行运算） ──
    auth_str = {a.replace(',', '') for a in _authorized_numbers(facts)}
    auth_val = set()
    for a in auth_str:
        try:
            auth_val.add(round(float(a), 2))
        except ValueError:
            pass
    bad = []
    for t in texts:
        for tok in _NUM_RE.findall(_clean_for_scan(t)):
            n = _norm(tok)
            if not n or n in auth_str:
                continue
            try:
                f = round(float(n), 2)
            except ValueError:
                bad.append(tok)
                continue
            if f in auth_val or abs(f) in auth_val:
                continue
            bad.append(tok)
    if bad:
        errors.append('数值无法在 facts/derived 中定位（疑似编造或自行运算）: ' + ', '.join(sorted(set(bad))[:8]))

    # ── 4. 合规与套话 ──
    for w in BANNED_COMPLIANCE:
        if w in full:
            errors.append(f'合规禁用词命中：{w}')
    for w in BANNED_CLICHE:
        if w in full:
            errors.append(f'套话禁用词命中：{w}')
    if '参考判断' not in full:
        warnings.append('未出现"参考判断"措辞（P1 内部表述规范建议加上）')
    if '账期' in full and '不在本模块来源' not in full and 'M2' not in full:
        warnings.append('催款/账期表述未声明数据来源边界')

    # ── 5. 降级标注 ──
    health = facts.get('data_health') or {}
    if health.get('degraded') and ('降级' not in full and '缺数' not in full and '兜底' not in full):
        warnings.append('facts 处于降级态（STALE/缺数/兜底），分析段落未显式标注')

    # ── 6. 长度 ──
    for k in REQUIRED_TEXT_KEYS:
        L = len(str(analysis.get(k) or ''))
        if not _LEN_MIN <= L <= _LEN_MAX:
            errors.append(f'{k} 长度 {L} 超出 {_LEN_MIN}–{_LEN_MAX} 合理区间')
    for k in REQUIRED_QUICK:
        if len(str(qr.get(k) or '')) > 120:
            errors.append(f'quick_read.{k} 超过 120 字')

    return (not errors), errors, warnings


def _get_path(obj, path):
    cur = obj
    for p in path.split('.'):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(p)
    return cur


def facts_fingerprint(facts):
    """事实包指纹：只覆盖**数据本体**，剔除每次运行都会变的文案字段
    （built_at、data_health.note 含生成时刻），否则"生成分析→重跑出报"两步之间永远不匹配。"""
    stable = {k: v for k, v in (facts or {}).items() if k != 'built_at'}
    dh = dict(stable.get('data_health') or {})
    dh.pop('note', None)
    if dh:
        stable['data_health'] = dh
    raw = json.dumps(stable, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()[:12]


def publish(analysis, facts, out_path=None):
    """校验并落盘 overlay；返回 (ok, errors, warnings, overlay_path)"""
    ok, errors, warnings = check(analysis, facts)
    out_path = out_path or OVERLAY_PATH
    if not ok:
        return ok, errors, warnings, None
    overlay = {
        'gate_passed': True,
        'version': str(analysis.get('version') or 'v2.0'),
        'report_date': facts.get('report_date'),
        'facts_fingerprint': facts_fingerprint(facts),
        'validated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'warnings': warnings,
        'analysis': analysis
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(overlay, f, ensure_ascii=False, indent=2)
    return ok, errors, warnings, out_path


def load_overlay(facts):
    """engine 侧装载：以**当前事实包**重跑门禁，而不是比对整包指纹。
    理由：盘中重跑时期货价与持仓会漂移，整包指纹永远不等；重校验既容忍"分析所引数字仍然成立"，
    又保证数据一变让旧数字失实时 V2 段落自动不上版。07:45 盘前数据静态，两步重跑必然一致。
    返回 (analysis|None, reason|None, warnings[])。"""
    if not os.path.exists(OVERLAY_PATH):
        return None, '无 overlay（未生成 V2 分析）', []
    try:
        ov = json.loads(io_open(OVERLAY_PATH))
    except Exception as e:
        return None, f'overlay 解析失败: {e}', []
    if not ov.get('gate_passed'):
        return None, 'overlay 未通过门禁', []
    analysis = ov.get('analysis') or {}
    if str(ov.get('report_date')) != str((facts or {}).get('report_date')):
        return None, (f"overlay 日期 {ov.get('report_date')} 与当日 facts "
                      f"{facts and facts.get('report_date')} 不一致，按陈旧处理"), []
    ok, errors, warnings = check(analysis, facts)
    if not ok:
        return None, ('V2 段落与当前事实包不再一致（数据已刷新），需按最新 facts 重写：'
                      + '；'.join(errors[:3])), warnings
    return analysis, None, warnings


def io_open(p):
    import io
    return io.open(p, encoding='utf-8').read()


def main():
    import argparse
    ap = argparse.ArgumentParser(description='校验千问分析段落 V2 并落盘 overlay')
    ap.add_argument('--analysis', required=True)
    ap.add_argument('--facts', required=True)
    ap.add_argument('--out', default=None)
    ap.add_argument('--print-only', action='store_true')
    args = ap.parse_args()

    analysis = json.loads(io_open(args.analysis))
    facts = json.loads(io_open(args.facts))
    if args.print_only:
        ok, errors, warnings = check(analysis, facts)
    else:
        ok, errors, warnings, path = publish(analysis, facts, args.out)
        if ok:
            print(f'✓ 门禁通过，overlay → {path}')
    if ok:
        print(f'  三要素/数值一致性/合规全部通过；提示 {len(warnings)} 条')
        for w in warnings:
            print(f'   · {w}')
    else:
        print('✗ 门禁未通过（V2 段落不会上版）：')
        for e in errors:
            print(f'   - {e}')
        for w in warnings:
            print(f'   · 提示：{w}')
        raise SystemExit(4)


if __name__ == '__main__':
    main()
