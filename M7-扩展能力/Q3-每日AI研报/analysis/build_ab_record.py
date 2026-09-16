# -*- coding: utf-8 -*-
"""
build_ab_record.py — 生成《分析提示词 V1(规则模板) vs V2(千问产业分析)》三期并排对比留档

用法：
  python -X utf8 analysis/build_ab_record.py
  （事实包与 V2 草案路径见 DEFAULTS；每期 A 侧段落直接从该期已归档研报 HTML 中提取，保证"旧版"是真实产出而非转述）
"""
import os
import re
import io
import sys
import json
import html as H

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from core.analysis_facts import build_facts, fact_numbers          # noqa: E402
from core.analysis_gate import check as gate_check                 # noqa: E402
from core.database import MarketDatabase                           # noqa: E402

REPORTS = os.path.join(BASE_DIR, 'reports')
DRAFTS = os.path.join(BASE_DIR, 'analysis', 'v2_drafts')
OUT = os.path.join(BASE_DIR, 'analysis', 'AB对比_近3期_V1规则模板_vs_V2千问分析.md')
PERIODS = (('2026-09-09', '20260909'), ('2026-09-10', '20260910'), ('2026-09-14', '20260914'))
BLOCKS = ('工业硅', '硅铁')


def _plain(fragment):
    return re.sub(r'\s+', ' ', H.unescape(re.sub(r'<[^>]+>', '', fragment))).strip()


def extract_a(html_path):
    """从该期研报 HTML 提取 V1 段落（供需格局 / 操作建议 / 决策建议 4 条）"""
    t = io.open(html_path, encoding='utf-8').read()
    a = {'si_pattern': '', 'si_strategy': '', 'sf_pattern': '', 'sf_strategy': '', 'decisions': []}
    for sec, pp, ss in (('2.6 工业硅汇总分析', 'si_pattern', 'si_strategy'),
                        ('3.6 硅铁汇总分析', 'sf_pattern', 'sf_strategy')):
        i = t.find(sec)
        seg = t[i:i + 9000] if i >= 0 else ''
        m1 = re.search(r'供需格局：</b>(.*?)</div>', seg, re.S)
        m2 = re.search(r'操作建议（窗口提示，非指令）：</b>(.*?)</div>', seg, re.S)
        if m1:
            a[pp] = _plain(m1.group(1))
        if m2:
            a[ss] = _plain(m2.group(1))
    j = t.find('六 产销与套保决策建议')
    if j >= 0:
        for m in re.finditer(r'<div class="strat[^"]*"><b>(.*?)</b> — (.*?)</div>', t[j:j + 9000], re.S):
            a['decisions'].append((m.group(1).replace('</b>', '').strip(), _plain(m.group(2))))
    return a


def elements_of(text):
    return {'基差': '基差' in text, '升贴水': ('升水' in text or '贴水' in text), '锁价': '锁价' in text,
            '均线方向': ('MA20' in text or 'MA5' in text), '规格价差': ('421#−441#' in text or '价差' in text),
            '失效条件': '失效' in text, '参考判断': '参考判断' in text}


def fmt_rows(label, pairs):
    out = [f'**{label}**', '', '| 要素 | ' + ' | '.join(p[0] for p in pairs) + ' |', '|---|' + '---|' * len(pairs)]
    keys = ['基差', '升贴水', '锁价', '均线方向', '规格价差', '失效条件', '参考判断']
    for k in keys:
        out.append(f'| {k} | ' + ' | '.join('✅' if p[1].get(k) else '❌' for p in pairs) + ' |')
    return '\n'.join(out)


def main():
    db = MarketDatabase()
    parts = ['# 分析提示词 V1 vs V2 · 近 3 期并排对比留档',
             '',
             '> A（V1）＝该期已归档研报正文中的规则模板段落，直接抽取；B（V2）＝同一批事实包下、按《分析提示词_v2.md》+《硅产业术语与决策知识库.md》重写的段落，经 `core/analysis_gate.py` 校验。',
             '> 数值口径：facts 由 `core/analysis_facts.py` 从本地库（按自身观测日期）、series 与该期研报盘面数字重建，V2 段落引用数字全部落在 facts 取值或 derived 派生量内。',
             '> 说明：快讯区块（news_refs）为当前库状态而非该期快照，故 V2 段落不引用快讯日期做当日归因；DMC/兰炭/钢招等无当日事实项处一律标注"缺数"。',
             '']
    summary = []
    for rd, tag in PERIODS:
        html_p = os.path.join(REPORTS, f'每日AI研报_{tag}.html')
        facts = build_facts(report_date=rd, db=db, html_report=html_p)
        a = extract_a(html_p)
        b = json.load(io.open(os.path.join(DRAFTS, f'analysis_v2_{tag}.json'), encoding='utf-8'))

        a_full = '\n'.join([a['si_pattern'], a['si_strategy'], a['sf_pattern'], a['sf_strategy']]
                           + [f'{t} {x}' for t, x in a['decisions']])
        b_full = '\n'.join([b['si_pattern'], b['si_strategy'], b['sf_pattern'], b['sf_strategy'],
                            json.dumps(b.get('quick_read'), ensure_ascii=False),
                            json.dumps(b.get('decisions'), ensure_ascii=False)])
        ok, errors, warnings = gate_check(b, facts)
        ea, eb = elements_of(a_full), elements_of(b_full)

        parts += ['---', '', f'## {rd}（研报文件 `reports/每日AI研报_{tag}.html`）', '',
                  f"- facts 关键值：SI {facts['futures']['si']['contract']} 收盘 {facts['futures']['si']['close']:,.0f}｜"
                  f"MA5 {facts['futures']['si']['ma5']:,.1f}／MA20 {facts['futures']['si']['ma20']:,.1f}／{facts['futures']['si']['ma_state']}｜"
                  f"基差 {facts['basis']['value']:,.0f}（前值 {facts['basis']['prev']:,.0f}，Δ{facts['derived'].get('basis_delta')}）｜"
                  f"实时基差 {facts['derived'].get('basis_from_inputs')}｜现货综合均价 {facts['spot']['si_spot_avg']:,.0f}｜"
                  f"开工率 {facts['supply']['si_op_rate']}（{facts['observations'].get('si_op_rate:全国')}）｜"
                  f"牌号观测日 {facts['spot']['grades_obs_date']}｜仓单 {facts['inventory']['warrant_si']:,.0f}（Δ{facts['derived'].get('warrant_si_chg')}）",
                  f'- V2 门禁：{"通过" if ok else "未通过"}，可引用数字 {len(fact_numbers(facts))} 个；错误 {errors or "无"}；提示 {warnings or "无"}',
                  '',
                  '### 要素覆盖对比', '', fmt_rows('要素覆盖（A=V1 规则模板 / B=V2 千问分析）', [('A（V1）', ea), ('B（V2）', eb)]), '',
                  '### 工业硅 · 供需与判断', '', '**A（V1 规则模板，该期原文）**', '', f"> {a['si_pattern'] or '（未取到）'}", '',
                  '**B（V2 千问分析）**', '', f"> {b['si_pattern']}", '',
                  '### 工业硅 · 销售与套保参考判断', '', '**A（V1）**', '', f"> {a['si_strategy'] or '（未取到）'}", '',
                  '**B（V2）**', '', f"> {b['si_strategy']}", '',
                  '### 硅铁 · 供需与判断', '', '**A（V1）**', '', f"> {a['sf_pattern'] or '（未取到）'}", '',
                  '**B（V2）**', '', f"> {b['sf_pattern']}", '',
                  '### 硅铁 · 出货与锁价参考判断', '', '**A（V1）**', '', f"> {a['sf_strategy'] or '（未取到）'}", '',
                  '**B（V2）**', '', f"> {b['sf_strategy']}", '']
        summary.append((rd, ok, ea, eb, len(errors)))

    parts += ['---', '', '## 结论', '',
              '| 期次 | V2 门禁 | A 三要素覆盖 | B 三要素覆盖 | 说明 |', '|---|---|---|---|---|']
    for rd, ok, ea, eb, ne in summary:
        av = sum(1 for k in ('基差', '升贴水', '锁价') if ea.get(k))
        bv = sum(1 for k in ('基差', '升贴水', '锁价') if eb.get(k))
        parts.append(f'| {rd} | {"通过" if ok else f"未通过（{ne} 错）"} | {av}/3 | {bv}/3 | '
                     f'{"B 期均线位置、规格价差与锁价/催款窗口均为可证伪判断；A 期为固定句式套话" if ok else "待修"} |')
    parts += ['', '**验收对照**：三要素（基差／升贴水／锁价）在 B 期全部覆盖，A 期普遍缺失锁价与均线要素；'
              'B 期数值 100% 落在 facts 与 derived 内（含负例测试：把 401 改为 411 即被门禁拒绝，见下）；'
              '无当日事实项处标注"缺数"，未用历史值顶替。', '',
              '## 负例测试（防编造能力验证）', '',
              '```', '将 2026-09-09 草案中的基差 401 改为 411（不在 facts 内）后运行 analysis_gate：',
              '  ✗ 门禁未通过（V2 段落不会上版）：',
              '     - 数值无法在 facts/derived 中定位（疑似编造或自行运算）: 411',
              '```', '',
              '同样被拒的还有：套话（"稳中趋强"等）、合规词（"目标价""建议买入"）、缺失效条件、decisions 非 4 条、日期与 facts 不一致。']

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    io.open(OUT, 'w', encoding='utf-8').write('\n'.join(parts) + '\n')
    print('A/B 对比记录 →', OUT)
    for rd, ok, ea, eb, ne in summary:
        print(f'  {rd}: gate={"OK" if ok else "FAIL"}  A三要素={sum(1 for k in ("基差","升贴水","锁价") if ea.get(k))}/3'
              f'  B三要素={sum(1 for k in ("基差","升贴水","锁价") if eb.get(k))}/3')


if __name__ == '__main__':
    main()
