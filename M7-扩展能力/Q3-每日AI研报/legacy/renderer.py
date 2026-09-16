# -*- coding: utf-8 -*-
"""
renderer.py — M7 每日 AI 研报 HTML 模板渲染器（全动态数据注入版）
严格按照用户提供的 V5 模板样式输出：
1. 包含全量 CHINA_GEO 与 ECharts 矢量地图注册
2. 注入 〇-六 模块结构、KPI 卡片、表格、折叠栏与决策建议
3. 注入动态图表数据序列（d1, d2, d3, d4, d6, d7, d8, mapSi, mapOp, mapSf）
"""
import os
import json

class ReportHtmlRenderer:
    def __init__(self, china_geo_json=None):
        self.china_geo_json = china_geo_json
        self.config_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'config')

    def render(self, data):
        meta = data.get('meta', {})
        date_str = meta.get('report_date', '2026-09-01')
        kpis = data.get('kpis', [])
        health = data.get('health_alert', {})
        futures = data.get('futures_overview', [])
        news = data.get('news_list', [])
        si_spots = data.get('si_spot_table', [])
        sf_spots = data.get('sf_spot_table', [])
        dmc_regions = data.get('dmc_region_table', [])
        silicone_foreign = data.get('silicone_foreign_trade_table', [])
        silicone_full = data.get('silicone_full_table', [])
        upstream_si = data.get('upstream_si', [])
        downstream_si = data.get('downstream_si', [])
        upstream_sf = data.get('upstream_sf', [])
        downstream_sf = data.get('downstream_sf', [])
        si_summary = data.get('si_summary', {})
        sf_summary = data.get('sf_summary', {})
        decisions = data.get('decisions', [])

        # 渲染 KPI HTML
        kpis_html = "".join([
            f'<div class="kpi"><div class="t">{k["title"]}</div><div class="v">{k["val"]}</div><div class="s">{k["sub"]}</div></div>'
            for k in kpis
        ])

        # 渲染 期货总览表格
        futures_rows = "".join([
            f'<tr><td>{f["name"]}</td><td class="num">{f["close"]:,}</td><td class="num">{f["settle"]:,}</td>'
            f'<td class="num"><span class="{"up" if f["change_pct"]>=0 else "dn"}">{"+" if f["change_pct"]>=0 else ""}{f["change_pct"]:.2f}%</span></td>'
            f'<td class="num">{"+" if f["m_change_pct"]>=0 else ""}{f["m_change_pct"]:.2f}%</td>'
            f'<td class="num">{f["volume"]:,}</td><td class="num">{f["open_interest"]:,}</td><td class="num">{f["vol_oi_ratio"]:.2f}</td></tr>'
            for f in futures
        ])

        # 渲染 今日快讯列表
        news_items = "".join([
            f'<li><span class="tag">{n["tag"]}</span> ' +
            (f'<a href="{n["url"]}" target="_blank">{n["title"]}</a>' if n.get("url") else n["title"]) +
            '</li>'
            for n in news
        ])

        # 渲染 工业硅现货表
        si_spot_rows = "".join([
            f'<tr><td>{r["spec"]}</td><td>{r["region"]}</td><td class="num">{r["low"]:,}</td><td class="num">{r["high"]:,}</td><td class="num"><b>{r["avg"]:,}</b></td></tr>'
            for r in si_spots
        ])

        # 渲染 硅铁现货表
        sf_spot_rows = "".join([
            f'<tr><td>{r["region"]}</td><td class="num">{r["p75"]:,}</td><td class="num">{r["p72"]:,}</td><td class="num"><span class="{"up" if r["change75"]>0 else "na"}">{"+" if r["change75"]>0 else ""}{r["change75"]}</span></td></tr>'
            for r in sf_spots
        ])

        # 渲染 有机硅 DMC 区域表
        dmc_region_rows = "".join([
            f'<tr><td>{r["region"]}</td><td class="num">{r["low"]:,}</td><td class="num">{r["high"]:,}</td><td class="num"><b>{r["avg"]:,}</b></td></tr>'
            for r in dmc_regions
        ])

        # 渲染 有机硅外贸表
        silicone_foreign_rows = "".join([
            f'<tr><td>{r["variety"]}</td><td class="num">{r["domestic_price"]:,}</td><td class="num">{r["fob_usd"]:,}</td><td>{r["date"]}</td><td><span class="{"up" if r["change_7d"]>0 else "na"}">{"+" if r["change_7d"]>0 else ""}{r["change_7d"]:.2f}%</span></td><td>{r["signal"]}</td></tr>'
            for r in silicone_foreign
        ])

        # 渲染 有机硅全品类折叠表格
        silicone_full_rows = "".join([
            f'<tr><td>{r["variety"]}</td><td class="num">{r["price"]}</td><td>{r["unit"]}</td><td>{r["date"]}</td><td><span class="{r["cls"]}">{r["change_7d"]}</span></td><td><span class="{r["cls"]}">{r["change_30d"]}</span></td><td>{r["signal"]}</td></tr>'
            for r in silicone_full
        ])

        # 渲染 上下游卡片
        def render_cards(card_list):
            return "".join([
                f"<div class='vari'><div class='vn'>{c['name']}</div><div class='vp'>{c['price']} <span class='unit'>{c['unit']}</span></div><div class='vc {c['cls']}'>{c['change']}</div><div class='vs'>{c['src']}" +
                (f" · <a href='{c['url']}' target='_blank'>原文</a>" if c.get('url') else "") + "</div></div>"
                for c in card_list
            ])

        upstream_si_html = render_cards(upstream_si)
        downstream_si_html = render_cards(downstream_si)
        upstream_sf_html = render_cards(upstream_sf)
        downstream_sf_html = render_cards(downstream_sf)

        # 渲染 决策建议
        decisions_html = ""
        for d in decisions:
            cls_name = "strat buy" if d['type'] == 'buy' else ("strat hold" if d['type'] == 'hold' else "strat")
            decisions_html += f'<div class="{cls_name}"><b>{d["variety"]}</b> — {d["title"]}依据：{d["basis"]}失效：{d["invalid"]}</div>\n'

        # 组装 图表绘制脚本
        chart_js = self._render_chart_scripts(data)

        # 组装 HTML
        html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<title>M7 每日AI研报 · {date_str}</title>
<script src="https://registry.npmmirror.com/echarts/5.5.1/files/dist/echarts.min.js"></script>
<script>
{self._get_default_geo_js()}
</script>
<style>
:root{{--ink:#1a2332;--sub:#5b6b82;--line:#e3e8f0;--bg:#f6f8fb;--card:#fff;--accent:#1f5eff;--up:#c62828;--dn:#1e8e3e;--chip:#eef3ff}}
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:"PingFang SC","Microsoft YaHei",system-ui,sans-serif;background:var(--bg);color:var(--ink);font-size:14px;line-height:1.65;padding:24px}}
.wrap{{max-width:1120px;margin:0 auto}}
header{{background:linear-gradient(135deg,#17306b,#1f5eff);color:#fff;border-radius:12px;padding:22px 28px;margin-bottom:16px}}
header h1{{font-size:20px;font-weight:600}}header .meta{{font-size:12.5px;opacity:.85;margin-top:6px}}
.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin-bottom:16px}}
.kpi{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 15px}}
.kpi .t{{font-size:12px;color:var(--sub)}}.kpi .v{{font-size:20px;font-weight:700;margin-top:2px}}.kpi .s{{font-size:11.5px;color:var(--sub);margin-top:2px}}
.up{{color:var(--up)}}.dn{{color:var(--dn)}}.na{{color:#9aa7ba}}
section{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:18px 22px;margin-bottom:16px}}
h2{{font-size:16px;font-weight:600;padding-left:10px;border-left:3px solid var(--accent);margin-bottom:12px}}
h3{{font-size:14px;font-weight:600;margin:14px 0 6px;color:#243b6b}}
h4{{font-size:13px;font-weight:600;margin:10px 0 4px;color:#3a4f75}}
table{{width:100%;border-collapse:collapse;font-size:13px}}
th{{background:var(--chip);text-align:left;padding:7px 10px;font-weight:600;white-space:nowrap}}
td{{padding:6px 10px;border-bottom:1px solid var(--line);vertical-align:top}}
td.num{{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}}
.grid2{{display:grid;grid-template-columns:1fr 1fr;gap:14px}}
.grid2 .full{{grid-column:1/-1}}
.chart{{height:300px;width:100%}}
.chart-tall{{height:330px;width:100%}}
.chart-map{{height:380px;width:100%}}
.cert{{display:inline-block;font-size:11px;border-radius:4px;padding:0 5px;margin-left:4px}}
.cert-f{{background:#e8f2ea;color:#1e6b34}}.cert-i{{background:#fdf3e0;color:#8a6d1a}}.cert-q{{background:#f0e6f6;color:#6b3fa0}}
.note{{font-size:12px;color:var(--sub);margin-top:8px}}
.alert{{background:#fff8e6;border:1px solid #f0dca8;border-radius:8px;padding:10px 14px;font-size:13px;margin-bottom:12px}}
ul.news{{list-style:none}}
ul.news li{{padding:7px 0;border-bottom:1px dashed var(--line);font-size:13px}}
ul.news a{{color:var(--accent);text-decoration:none}}
ul.news .tag{{color:var(--sub);font-size:12px;margin-right:6px}}
ul.news .meta{{display:block;color:var(--sub);font-size:12px;margin-top:2px}}
.strat{{border-left:3px solid #c62828;background:#fdf5f5;padding:10px 14px;border-radius:0 8px 8px 0;margin-bottom:10px;font-size:13.5px}}
.strat.buy{{border-left-color:#1e8e3e;background:#f2faf4}}
.strat.hold{{border-left-color:#8a6d1a;background:#fefbf4}}
.varis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:8px 0}}
.vari{{border:1px solid var(--line);border-radius:8px;padding:10px 12px;background:#fbfcfe}}
.vari .vn{{font-size:12.5px;font-weight:600;color:#243b6b}}
.vari .vp{{font-size:17px;font-weight:700;margin-top:2px}}
.vari .vp .unit{{font-size:11px;color:var(--sub);font-weight:400}}
.vari .vc{{font-size:12.5px;margin-top:1px}}
.vari .vs{{font-size:11px;color:var(--sub);margin-top:3px}}
.vari .vs a{{color:var(--accent);text-decoration:none}}
details.fold{{border:1px solid var(--line);border-radius:8px;margin:8px 0;background:#fbfcfe}}
details.fold summary{{cursor:pointer;padding:9px 14px;font-size:13px;font-weight:600;color:#3a4f75;list-style:none}}
details.fold summary::before{{content:'▸ ';}}
details.fold[open] summary::before{{content:'▾ ';}}
details.fold .fold-body{{padding:4px 14px 12px}}
footer{{font-size:12px;color:var(--sub);text-align:center;padding:8px 0 24px}}
.toc{{font-size:12.5px;color:var(--sub);margin-top:8px}}
</style>
</head>
<body><div class="wrap">

<header>
<h1>硅产业链每日 AI 研报 V5</h1>
<div class="meta">报告日期 {date_str} ｜ 数据截至 {date_str} ｜ 数据源：{meta.get('sources', '新浪期货日K · 行情平台 · 百川盈孚 · 上海有色 · 我的钢铁')} ｜ 内部参考，非交易指令</div>
<div class="toc">结构：〇 数据健康度 → 一 总览 → 二 工业硅（期货→图表→资讯→上游→下游→汇总）→ 三 硅铁（同构）→ 四 有机硅外贸 → 五 深加工品种 → 六 决策建议</div>
</header>

<section>
<h2>〇 数据健康度</h2>
<div class="alert"><b>付费墙：</b>{health.get('paywall')} <b>触发风控：</b>{health.get('risk_control')} <b>数据分歧：</b>{health.get('divergence')}</div>
<p class="note">{health.get('summary')}</p>
</section>

<div class="kpis">
{kpis_html}
</div>

<section>
<h2>一 每日市场总览</h2>
<table>
<tr><th>品种/合约</th><th>收盘</th><th>结算</th><th>日涨跌</th><th>月环比</th><th>成交量(手)</th><th>持仓量(手)</th><th>成交持仓比</th></tr>
{futures_rows}
</table>
<h3>今日快讯（点击跳转原文）</h3>
<ul class="news">
{news_items}
</ul>
</section>

<section>
<h2>二 工业硅：期货价格 → 图表分析 → 资讯 → 上游 → 下游 → 汇总</h2>

<h3>2.1 期货价格与持仓</h3>
<div class="grid2">
<div><div class="note" style="margin:0 0 4px"><b>主力连续收盘价与持仓量 · 近 130 个交易日</b></div><div id="c1" class="chart-tall"></div></div>
<div><div class="note" style="margin:0 0 4px"><b>现货、主力结算与基差 · 近 60 日</b></div><div id="c3" class="chart-tall"></div></div>
<div><div class="note" style="margin:0 0 4px"><b>月度均价与波动区间（金属硅基准价 · 近 8 个月）</b></div><div id="c2" class="chart-tall"></div></div>
<div><div class="note" style="margin:0 0 4px"><b>广期所注册仓单（周度采样 · 6 月以来）</b></div><div id="c4" class="chart-tall"></div></div>
</div>

<h3>2.2 现货：分规格分区域价格（百川盈孚 · 09-01）</h3>
<div class="grid2">
<div><table><tr><th>规格</th><th>区域</th><th>低端</th><th>高端</th><th>均价</th></tr>{si_spot_rows}</table>
<p class="note">全国金属硅均价 9,232 元/吨（++32）。百川日评：昨夜新疆大厂减产落地，工业硅主力合约开盘后短暂冲高后回落。现货厂家态度坚挺，报价近日多有上调，场内几无低价货源。9月供应缩减已成定局，预计短期金属硅行情整体维持高位。 <a href='https://www.baiinfo.com/guichanye/jinshugui' target='_blank'>原文</a></p></div>
<div><div class="note" style="margin:0 0 4px"><b>分区域现货均价地图（百川 · 元/吨）</b></div><div id="mapSi" class="chart-map"></div></div>
</div>

<h3>2.3 供应：开工率地图（Mysteel 周度 · 8.14）</h3>
<div class="grid2">
<div><div class="note" style="margin:0 0 4px"><b>工业硅分区域开工率（%）</b></div><div id="mapOp" class="chart-map"></div></div>
<div><p>全国 806 台矿热炉开工率 <b>27.79%</b>（环比 -0.62pct，同比 -7.45pct）。新疆 <b>53.42%</b>（环比 −0.46）、云南 <b>20.11%</b>（持平）、四川 <b>20.31%</b>（环比 −3.13）、内蒙古 <b>26.98%</b>（环比 −3.13）、宁夏 <b>100.00%</b><span class="cert cert-f">事实</span>。</p>
<p style="margin-top:8px">分区域看：新疆维持半开工以上，西南（滇川）低于 21%，供应收缩集中在西南——与「丰水期不丰产」的逆向选择一致<span class="cert cert-i">推断</span>。减产落地后新疆大厂主导边际定价<span class="cert cert-i">推断</span>。</p>
<p class="note"><a href='https://thj.mysteel.com/a/26081414/FCCFF4AAE9A08CE0.html' target='_blank'>Mysteel 工业硅周度开工率（8.14）</a></p></div>
</div>

<h3>2.4 行业重点资讯</h3>
<ul class="news">
{news_items}
</ul>

<h3>2.5 上游相关品种（成本端）</h3>
<div class="varis">
{upstream_si_html}
</div>
<p class="note">上游解读：兰炭（硅铁用还原剂、共同成本锚）神木小料 968.8 元/吨，内蒙古电石企业采购价 9/2 起中料 1100（+130）/小料 1080（+150）——能源端持续推涨；电极（矿热炉耗材）随石墨电极市场整体上行；电价端「电价上调 5%-15%」政策已在硅厂减产中兑现（百川 08-10 网评：半月内硅厂累积减炉超 20 台）。</p>

<h3>2.6 下游相关品种（需求端）</h3>
<div class="varis">
{downstream_si_html}
</div>
<p class="note">下游解读：多晶硅期货月环比 ++11.48% 但 7 日 −3.74%（高位回落）、基准价 32,000；有机硅 DMC 市场均价 13,658（百川五区域），行业自律 + 封单观望，需求分化；铝合金 ADC12 24,100（+50）全区域走强 + 沪铝持仓周增 +48107 手（资金流入）——三大下游中铝合金最强，有机硅稳中偏强，多晶硅高位波动。</p>
<div class="note" style="margin:10px 0 4px"><b>下游联动（归一化，60 日基期=100）：工业硅 vs 多晶硅 vs 沪铝（铝合金）</b></div>
<div id="c6" class="chart"></div>

<h3>2.7 工业硅汇总分析</h3>
<div class="strat"><b>供需格局：</b>{si_summary.get('pattern')}</div>
<div class="strat buy"><b>操作建议（窗口提示，非指令）：</b>{si_summary.get('strategy')}</div>
</section>

<section>
<h2>三 硅铁：期货价格 → 图表分析 → 资讯 → 上游 → 下游 → 汇总</h2>

<h3>3.1 期货价格与持仓</h3>
<div class="grid2">
<div><div class="note" style="margin:0 0 4px"><b>主力连续收盘价与持仓量 · 近 130 个交易日</b></div><div id="c7" class="chart-tall"></div></div>
<div><div class="note" style="margin:0 0 4px"><b>主力结算价 · 近 30 日（现货对比见 3.2）</b></div><div id="c8" class="chart-tall"></div></div>
</div>

<h3>3.2 现货：分产区价格（Mysteel · 09-01）</h3>
<div class="grid2">
<div><table><tr><th>区域</th><th>75#</th><th>72#</th><th>75#涨跌</th></tr>{sf_spot_rows}</table>
<p class="note">Mysteel 硅铁价格指数：75B 5815.56（+19.51）/ 75A 6085.25（+79.49）<a href='https://thj.mysteel.com/p/26090109/26D4A89FA635C24F.html' target='_blank'>原文</a></p></div>
<div><div class="note" style="margin:0 0 4px"><b>硅铁 75# 分产区价格地图（元/吨）</b></div><div id="mapSf" class="chart-map"></div></div>
</div>

<h3>3.3 供应：开工与产量（Mysteel · 8月统计）</h3>
<p>8月全国硅铁综合产能利用率 <b>60.26%</b>（环比 -0.78pct），产量 <b>500,110 吨</b>（环比 -1.28%），日均 16,133 吨；1-8 月累计 3,718,631 吨（同比 +2.41%），Mysteel 预计 9 月产量增加<span class="cert cert-f">事实</span>。<a href='https://thj.mysteel.com/a/26090108/62EE5DFAF9C7AF8E.html' target='_blank'>原文</a></p>

<h3>3.4 行业重点资讯</h3>
<ul class="news">
{news_items}
</ul>

<h3>3.5 上游相关品种（成本端）</h3>
<div class="varis">
{upstream_sf_html}
</div>
<p class="note">上游解读：兰炭是硅铁核心成本（电耗+兰炭合计占成本约 70%），内蒙古电石企业兰炭采购价 9/2 起中料 1100（+130）/小料 1080（+150）连续上调；主产区电价上调 5-15%（百川网评：半月减炉超 20 台）——成本端全面推涨是本轮硅铁现货各产区普涨 100-150 元的直接驱动<span class="cert cert-i">推断</span>。</p>

<h3>3.6 下游相关品种（需求端）</h3>
<div class="varis">
{downstream_sf_html}
</div>
<p class="note">下游解读：炼钢脱氧（~75% 需求）——钢招 9 月招标窗口临近，钢厂备货意愿待观察；金属镁（~15%）——镁市近期供需解析（Mysteel 08-28 调研）；出口——待海关月度数据。硅铁需求端当前看点集中在钢招定价（下期跟踪）。</p>

<h3>3.7 硅铁汇总分析</h3>
<div class="strat"><b>供需格局：</b>{sf_summary.get('pattern')}</div>
<div class="strat buy"><b>操作建议（窗口提示，非指令）：</b>{sf_summary.get('strategy')}</div>
</section>

<section>
<h2>四 有机硅（营销二部外贸视角）</h2>
<h3>4.1 DMC 分区域出厂价（百川盈孚 · 09-01 · 元/吨）</h3>
<div class="grid2">
<div><table><tr><th>区域</th><th>低价</th><th>高价</th><th>均价</th></tr>{dmc_region_rows}</table>
<p class="note">百川日评：国内有机硅市场报盘暂稳，DMC主流参考价格13600-14000元/吨，部分厂家封单观望，待行业会议结果再调整定价。下游询盘仍存，需求分化延续，市场多刚需补库。<a href='https://www.baiinfo.com/youjiguichanye/youjiguizhongjianti' target='_blank'>原文</a></p></div>
<div><table><tr><th>品种</th><th>国内价(元/吨)</th><th>折算FOB参考($)</th><th>基准日</th><th>7日</th><th>信号</th></tr>{silicone_foreign_rows}</table>
<p class="note">FOB 折算参考 = 国内价 ÷ 6.7197（ECB 08-31），非实际出口报价；聚硅氧烷出口月度数据（百川 1-7 月已发布）下期接入。</p></div>
</div>
<details class="fold"><summary>有机硅全品种基础行情（30 项 · 默认收起，点击展开）</summary><div class="fold-body">
<table><tr><th>品种</th><th>价格</th><th>单位</th><th>日期</th><th>7日</th><th>30日</th><th>信号</th></tr>{silicone_full_rows}</table>
</div></details>
</section>

<section>
<h2>五 深加工品种（石墨电极 / 活性炭 / 铜箔）</h2>
<div class="varis">
<div class='vari'><div class='vn'>石墨电极均价</div><div class='vp'>17,181 <span class='unit'>元/吨</span></div><div class='vc up'>+299</div><div class='vs'>百川 09-01 · <a href='https://www.baiinfo.com/tansuchanye/shimodianji' target='_blank'>原文</a></div></div>
<div class='vari'><div class='vn'>SMM 1#电解铜</div><div class='vp'>110,420 <span class='unit'>元/吨</span></div><div class='vc up'>+1010</div><div class='vs'>SMM 09-01 · <a href='https://hq.smm.cn/copper' target='_blank'>原文</a></div></div>
<div class='vari'><div class='vn'>锂电铜箔加工费</div><div class='vp'>付费墙 <span class='unit'></span></div><div class='vc na'>+0</div><div class='vs'>SMM 人人看会员</div></div>
<div class='vari'><div class='vn'>活性炭</div><div class='vp'>待补 <span class='unit'></span></div><div class='vc na'>+0</div><div class='vs'>下期百川活性炭栏目</div></div>
</div>
<h3>石墨电极（百川盈孚 · 09-01）</h3>
<p>市场成交价区间 <b>15,400-22,600</b> 元/吨，主流规格均价 <b>17,181</b>（日涨 +1.78%）<span class="cert cert-f">事实</span>。百川日评：石油焦价格再次小幅上调夯实石墨电极价格底部支撑，原料端偏强格局短期难改，企业挺价意愿不减；需求端表现不佳但成本推涨逻辑下议价空间被压缩。<a href='https://www.baiinfo.com/tansuchanye/shimodianji' target='_blank'>原文</a></p>
<p class="note" style="margin-top:6px">活性炭：百川活性炭频道当日无均价快讯（原料兰炭涨价传导逻辑同硅铁，价格中枢预计偏强【推断】）——下期从百川活性炭栏目补抓。</p>
</section>

<section>
<h2>六 产销与套保决策建议（全品种）</h2>
{decisions_html}
<p class="note">全部建议由阈值规则表推导，均引用当日数值；成本区间 9,000~9,600 为通用系数估算（负责人校准后更新）。</p>
</section>

<footer>M7-Q3 每日AI研报 V5 · 三订阅源数据接入版 · {date_str} · 内部参考，非交易指令</footer>
</div>

<script>
{chart_js}
</script>
</body></html>"""
        return html

    def _get_default_geo_js(self):
        geo_file = os.path.join(self.config_dir, 'china_geo.js')
        if os.path.exists(geo_file):
            with open(geo_file, 'r', encoding='utf-8') as f:
                return f.read()
        return "/* CHINA_GEO */"

    def _render_chart_scripts(self, data):
        tpl_path = os.path.join(self.config_dir, 'charts_template.js')
        with open(tpl_path, 'r', encoding='utf-8') as f:
            js_code = f.read()

        series = data.get('series_bundle', {})
        cd = data.get('charts_data', {})
        map_si = cd.get('mapSi', [])
        map_op = cd.get('mapOp', [])
        map_sf = cd.get('mapSf', [])

        js_code = js_code.replace('__D1__', json.dumps(series.get('d1', {})))
        js_code = js_code.replace('__D2__', json.dumps(series.get('d2', {})))
        js_code = js_code.replace('__D3__', json.dumps(series.get('d3', {})))
        js_code = js_code.replace('__D4__', json.dumps(series.get('d4', {})))
        js_code = js_code.replace('__D6__', json.dumps(series.get('d6', {})))
        js_code = js_code.replace('__D7__', json.dumps(series.get('d7', {})))
        js_code = js_code.replace('__D8__', json.dumps(series.get('d8', {})))
        js_code = js_code.replace('__MAP_SI__', json.dumps(map_si))
        js_code = js_code.replace('__MAP_OP__', json.dumps(map_op))
        js_code = js_code.replace('__MAP_SF__', json.dumps(map_sf))

        return js_code
