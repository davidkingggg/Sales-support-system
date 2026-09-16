# -*- coding: utf-8 -*-
"""
test_analysis_v2.py — 分析提示词 V2 配套机制（facts / gate / overlay 装载）的回归测试

只依赖合成数据，不需要 reports/ 与真实库，可在任意工作树运行：
    python -X utf8 -m pytest tests/test_analysis_v2.py            # 若环境有 pytest
    python -X utf8 tests/test_analysis_v2.py                      # 无 pytest 时的自跑入口
"""
import os
import sys
import copy
import json

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from core.analysis_gate import check, facts_fingerprint, publish, load_overlay, OVERLAY_PATH   # noqa: E402
from core.analysis_facts import fact_numbers                                                    # noqa: E402

FACTS = {
    'schema': 'm7.analysis_facts/1',
    'report_date': '2026-09-15',
    'built_at': '2026-09-15 07:45:00',
    'futures': {
        'si': {'contract': 'SI2611', 'close': 8490.0, 'settle': 8490.0, 'change_pct': -1.05,
               'm_change_pct': -2.07, 'open_interest': 319953.0, 'ma5': 8678.0, 'ma20': 8753.0,
               'ma20_dir': 'down', 'ma_state': '承压 MA20'},
        'sf': {'contract': 'SF2611', 'close': 6064.0, 'ma20': 6142.0, 'ma_state': 'MA20 上方回落'},
        'ps': {'contract': 'PS2611', 'close': 36815.0}, 'al': {'contract': 'AL2610', 'close': 24090.0}},
    'spot': {'si_spot_avg': 9261.0,
             'si_spot_by_grade': {'421#': {'avg': 9488.0}, '441#': {'avg': 9350.0}, '553#': {'avg': 9079.0}},
             'grades_obs_date': '2026-09-14'},
    'basis': {'value': 656.0, 'prev': 606.0, 'sign_name': '升水（现货强于盘面）', 'abs_note_threshold': 800},
    'supply': {'si_op_rate': 27.79, 'sf_util_rate': 60.26, 'si_op_rate_by_prov': {'云南': 20.11}},
    'observations': {'si_op_rate:全国': '2026-09-14'},
    'inventory': {'warrant_si': 33559.0, 'warrant_si_prev': 33535.0, 'warrant_sf': 11850.0},
    'cost': {'cash_cost': 8400, 'full_cost_low': 9000, 'full_cost_high': 9600},
    'derived': {'basis_delta': 50.0, 'basis_from_inputs': 771.0, 'grade_spread_421_441': 138.0,
                'safety_margin_to_full_cost_low': 510.0, 'gap_to_cash_cost': -90.0,
                'ma5_minus_ma20': -75.0, 'warrant_si_chg': 24.0, 'si_over_sf': 1.4},
    'news_refs': [{'title': 't', 'source': '百川盈孚', 'published_date': '2026-09-14', 'url': 'https://x'}],
    'data_health': {'freshness': 'OK', 'degraded': False, 'note': '生成时间 07:45:00'}
}

GOOD = {
    'version': 'v2.0', 'report_date': '2026-09-15',
    'quick_read': {'basis': '基差图口径 656（前值 606、变动 +50）走扩，实时基差 771，现货升水盘面。',
                   'ma': 'SI2611 收盘 8,490 低于 MA20 8,753，MA5−MA20 = −75、方向向下，三态承压 MA20。',
                   'price_lock_window': '参考判断锁价窗口对买方关闭，推一口价短单；收复 MA20 8,753 则转基差点价。',
                   'collection_window': '参考判断账期收紧优先，账期数据不在本模块来源内，以 M2 台账为准。'},
    'si_pattern': '盘面承压 MA20（收盘 8,490、MA5 8,678、MA20 8,753）而现货升水走扩（基差 656、变动 +50、实时口径 771），'
                  '压力在期货与交割端：注册仓单 33,559（变动 +24）未去化。规格价差（09-14 观测）421# 9,488 高于 441# 9,350 达 138，'
                  '553# 仅 9,079，化学级强于合金级；开工率 27.79% 为 09-14 观测值，本期不据此判断边际变化。',
    'si_strategy': '参考判断：维持 421# 与 441# 报价、优先去化 553#（9,079）低品级库存；盘面距完全成本下沿 9,000 的安全边际 510，'
                   '距现金成本参考位 8,400 的缓冲 90。触发前提为基差保持 656 之上；失效条件为基差回落至 606 之下或 421#−441# 价差 138 收敛。',
    'sf_pattern': 'SF2611 盘中 6,064 高于 MA20 6,142 且均线向上，属 MA20 上方回落；产能利用率 60.26%、仓单 11,850，'
                  '硅铁对工业硅比价 1.4。成本端兰炭与电价当日缺数（无事实项），不以历史值替代，判断置信度相应下调。',
    'sf_strategy': '参考判断：硅铁以锁量不锁价承接钢招后订单，锁价窗口对买方暂不有利；不出低价、不提前锁远月。'
                   '失效条件：收盘跌破 MA20 6,142 或比价 1.4 回落，则转为去库为先。',
    'decisions': [
        {'variety': '工业硅 441#', 'title': '【挺价】', 'basis': '基差 656 走扩 +50，441# 9,350 升水盘面 8,490。',
         'invalid': '基差回落至 606 之下。', 'type': 'normal'},
        {'variety': '有机硅 DMC', 'title': '【按技术协议谈溢价】', 'basis': '421# 9,488 与 441# 9,350 价差 138；DMC 当日均价缺数。',
         'invalid': '价差 138 收敛则撤回溢价。', 'type': 'hold'},
        {'variety': '硅铁 75#', 'title': '【锁量不锁价】', 'basis': 'SF2611 6,064 高于 MA20 6,142、比价 1.4。',
         'invalid': '跌破 MA20 6,142。', 'type': 'normal'},
        {'variety': '期货套保 · 参考判断', 'title': '【买入套保窗口打开】', 'basis': '安全边际 510，承压 MA20 8,753。',
         'invalid': '站上 MA20 8,753 或基差回落 606。', 'type': 'buy'}],
    'certainty': {'facts_used': ['basis.value'], 'unknowns': ['DMC 当日均价缺数']}
}


def _mutate(**kv):
    a = copy.deepcopy(GOOD)
    for k, v in kv.items():
        a[k] = v
    return a


def test_fact_numbers_authorize_cited_values():
    nums = fact_numbers(FACTS)
    for tok in ('8490', '656', '606', '50', '771', '9261', '138', '510', '90', '33559', '24', '1.4', '2611'):
        assert tok in nums, f'{tok} 应被 facts 授权'
    assert '411' not in nums, '未出现的数字不得被授权'


def test_good_draft_passes_gate():
    ok, errors, warnings = check(GOOD, FACTS)
    assert ok, f'合格草案被拒: {errors}'


def test_fabricated_number_rejected():
    bad = _mutate(si_pattern=GOOD['si_pattern'].replace('基差 656', '基差 688'))
    ok, errors, _ = check(bad, FACTS)
    assert not ok and any('688' in e for e in errors), '编造数值必须被拒'


def test_self_computed_number_rejected():
    """模型自行做算术（9,261−8,490=771 写成新值 772）也必须被拒——派生量只认 derived。"""
    bad = _mutate(si_strategy=GOOD['si_strategy'].replace('安全边际 510', '安全边际 771 加 1'))
    ok, errors, _ = check(bad, FACTS)
    assert not ok, '自行运算结果必须被拒'
    assert any('772' in e or '1' in e for e in errors)


def test_missing_three_elements_rejected():
    def _strip(obj, word):
        if isinstance(obj, str):
            return obj.replace(word, '')
        if isinstance(obj, list):
            return [_strip(x, word) for x in obj]
        if isinstance(obj, dict):
            return {k: _strip(v, word) for k, v in obj.items()}
        return obj

    bad = _strip(copy.deepcopy(GOOD), '锁价')
    ok, errors, _ = check(bad, FACTS)
    assert not ok and any('锁价' in e for e in errors), '缺锁价要素必须被拒'


def test_cliche_and_compliance_rejected():
    ok1, e1, _ = check(_mutate(si_pattern=GOOD['si_pattern'] + '整体预计稳中趋强，受多重因素影响。'), FACTS)
    assert not ok1 and any('套话' in x for x in e1)
    ok2, e2, _ = check(_mutate(sf_strategy=GOOD['sf_strategy'] + '建议买入并设置止损。'), FACTS)
    assert not ok2 and any('合规禁用词' in x for x in e2)


def test_decision_shape_enforced():
    ok, errors, _ = check(_mutate(decisions=GOOD['decisions'][:3]), FACTS)
    assert not ok and any('decisions' in e for e in errors)
    no_invalid = copy.deepcopy(GOOD)
    no_invalid['decisions'][0]['invalid'] = ''
    ok2, errors2, _ = check(no_invalid, FACTS)
    assert not ok2 and any('失效' in e for e in errors2)


def test_date_mismatch_rejected():
    ok, errors, _ = check(_mutate(report_date='2026-09-14'), FACTS)
    assert not ok and any('report_date' in e for e in errors)


def test_fingerprint_ignores_volatile_text():
    f2 = copy.deepcopy(FACTS)
    f2['built_at'] = '2026-09-15 08:03:00'
    f2['data_health'] = dict(f2['data_health'], note='生成时间 08:03:00')
    assert facts_fingerprint(f2) == facts_fingerprint(FACTS), '易变文案不得改变指纹'
    f3 = copy.deepcopy(FACTS)
    f3['basis']['value'] = 500.0
    assert facts_fingerprint(f3) != facts_fingerprint(FACTS), '数据本体变化必须改变指纹'


def test_publish_and_overlay_lifecycle():
    """用临时 overlay 路径，避免测试污染生产 config/analysis_overlay.json。"""
    import tempfile
    import core.analysis_gate as G
    tmp = os.path.join(tempfile.gettempdir(), f'm7_overlay_test_{os.getpid()}.json')
    orig, G.OVERLAY_PATH = G.OVERLAY_PATH, tmp
    try:
        ok, errors, warnings, path = publish(GOOD, FACTS, out_path=tmp)
        assert ok and path and os.path.exists(path), f'overlay 未落盘: {errors}'
        analysis, reason, _ = load_overlay(FACTS)
        assert analysis and reason is None, f'同日一致数据下 overlay 未生效: {reason}'
        stale = copy.deepcopy(FACTS)
        stale['basis']['value'] = 600.0          # 数据刷新后正文所引 656 失实
        analysis2, reason2, _ = load_overlay(stale)
        assert analysis2 is None and '不再一致' in (reason2 or ''), '引用数字失实时旧分析必须失效（不得沿用）'
        drifted = copy.deepcopy(FACTS)           # 未被引用的字段漂移，不应误杀
        drifted['futures']['si']['open_interest'] = 999999.0
        analysis4, reason4, _ = load_overlay(drifted)
        assert analysis4 is not None, f'未引用字段漂移不应使 V2 失效: {reason4}'
        analysis3, reason3, _ = load_overlay(dict(FACTS, report_date='2026-01-01'))
        assert analysis3 is None and '日期' in (reason3 or ''), '日期不一致必须失效'
    finally:
        G.OVERLAY_PATH = orig
        if os.path.exists(tmp):
            os.remove(tmp)


def run_all():
    fns = [(k, v) for k, v in sorted(globals().items()) if k.startswith('test_') and callable(v)]
    failed = []
    for name, fn in fns:
        try:
            fn()
            print(f'  PASS {name}')
        except Exception as e:
            failed.append((name, e))
            print(f'  FAIL {name}: {type(e).__name__}: {e}')
    print(f'\n{len(fns) - len(failed)}/{len(fns)} 通过')
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(run_all())
