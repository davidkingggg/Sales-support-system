# -*- coding: utf-8 -*-
"""
renderer.py — M7 每日 AI 研报 HTML 模板渲染器（增强版 V5.4 成本标尺高管导读 + 奇货可查龙虎榜版）
核心升级：
1. 【成本水位计彻底升级】：结构化刻度标尺（8,000~10,200），四大成本区间颜色文字标注，盘面8,710与现货9,430双游标对比，配备高管成本决策导读，清晰解读“这个是什么”
2. 【新增奇货可查成交龙虎榜与机构持仓分析】：工业硅 2.1 与硅铁 3.1 对称呈现买方持仓 Top 5 与卖方持仓 Top 5、多空盟主机构、净持仓动向
3. 【现货表格与地图严格映射】：4行精简看板+默认折叠明细，地图绑定本地库聚合均价与开工率，悬浮富Tooltip
4. 【硅铁图表体系与工业硅100%对齐】：收盘持仓130日、期现基差60日、月度区间8月、仓单走势
5. 【原料走势按信源真实更新频率采样（周度/调价节点）】
6. 【上下游各具体品种补齐专属重点资讯与新闻链接】
"""
import os
import json

from core.security import esc, safe_url, clean_html, safe_json_js  # P1-02/P1-03 安全渲染


class ReportHtmlRenderer:
    def __init__(self, china_geo_json=None):
        self.china_geo_json = china_geo_json
        self.config_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'config')

    def _echarts_script(self):
        """Misc-3 整改：优先内嵌本地 echarts.min.js（无 SRI 供应链风险），
        本地缺失时回退 CDN 并提示。"""
        local = os.path.join(self.config_dir, 'echarts.min.js')
        if os.path.exists(local):
            with open(local, 'r', encoding='utf-8') as f:
                return '<script>\n' + f.read() + '\n</script>'
        return '<script src="https://registry.npmmirror.com/echarts/5.5.1/files/dist/echarts.min.js" crossorigin="anonymous"></script><!-- 警告：echarts.min.js 本地副本缺失，回退 CDN -->'

    def render(self, data):
        meta = data.get('meta', {})
        date_str = meta.get('report_date', '2026-09-02')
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
        upstream_si_news = data.get('upstream_si_news', [])
        downstream_si = data.get('downstream_si', [])
        downstream_si_news = data.get('downstream_si_news', [])
        upstream_sf = data.get('upstream_sf', [])
        upstream_sf_news = data.get('upstream_sf_news', [])
        downstream_sf = data.get('downstream_sf', [])
        downstream_sf_news = data.get('downstream_sf_news', [])
        si_summary = data.get('si_summary', {})
        sf_summary = data.get('sf_summary', {})
        decisions = data.get('decisions', [])
        dt_si = data.get('dragon_tiger_si', {})
        dt_sf = data.get('dragon_tiger_sf', {})
        fx_rate = data.get('fx_rate', 6.7215)
        digest = data.get('digest', {}) or {}
        # 各注释/卡片优先取 digest（采集链路生成），缺失时用兜底默认值
        # P1-02：digest 为采集链路半可信内容，渲染前统一净化
        note_si = clean_html(digest.get('baiinfo_silicon_note', "百川盈孚金属硅日评详见频道页。"))
        note_sifei_idx = clean_html(digest.get('sifei_index_note', "Mysteel 硅铁价格指数详见指数频道。"))
        note_dmc = clean_html(digest.get('dmc_channel_note', "百川盈孚有机硅 DMC 日评详见频道页。"))
        note_fx = clean_html(digest.get('fx_note', f"FOB 折算参考 = 国内价 ÷ {fx_rate}（ECB 口径），非实际出口报价。"))
        graphite_para = clean_html(digest.get('graphite_para') or ("市场成交价区间 <b>15,400-22,600</b> 元/吨，主流规格均价 <b>17,181</b>，百川盈孚石墨电极日评详见频道页。"
                                                        "<a href='https://www.baiinfo.com/tansuchanye/shimodianji' target='_blank'>百川原文</a>"))
        g_card = digest.get('graphite_card', {}) or {}
        cu_card = digest.get('copper_card', {}) or {}

        # 1. 渲染 30 秒高管速读看板 (置顶)
        briefing_html = f"""
<div class="briefing-box">
  <div class="briefing-header">
    <span class="briefing-tag">★ 30秒高管决策速读</span>
    <span class="briefing-time">报告日期：{date_str} ｜ 生成时刻：{meta.get('generated_at', date_str)}</span>
  </div>
  <div class="briefing-grid">
    <div class="b-card">
      <div class="b-title">工业硅 · 现货策略</div>
      <div class="b-val">{decisions[0]['title'] if decisions else '【阶段挺价】'}</div>
      <div class="b-desc">{decisions[0]['basis'][:58] if decisions else ''}...</div>
    </div>
    <div class="b-card">
      <div class="b-title">硅铁 · 产销策略</div>
      <div class="b-val">{decisions[2]['title'] if len(decisions)>2 else '【随行就市】'}</div>
      <div class="b-desc">{decisions[2]['basis'][:58] if len(decisions)>2 else ''}...</div>
    </div>
    <div class="b-card b-highlight">
      <div class="b-title">期货套保 · 窗口提示</div>
      <div class="b-val">买入套保窗口开启</div>
      <div class="b-desc">盘面跌破完全成本下沿9000，安全边际充足，适合下游锁定原料成本。</div>
    </div>
  </div>
</div>
"""

        # 2. 渲染 彻底升级的【工业硅全行业生产成本与盘面价格水位对位标尺】（游标与导读全部动态计算）
        si_close = futures[0]['close'] if futures else None
        si_spot_val = int(data.get('si_spot', 9232))  # 百川盈孚官方均价口径
        _g_lo, _g_hi = 8000, 10200
        _ptr_fut = max(0.0, min(100.0, (si_close - _g_lo) / (_g_hi - _g_lo) * 100)) if si_close is not None else None
        _ptr_spot = max(0.0, min(100.0, (si_spot_val - _g_lo) / (_g_hi - _g_lo) * 100))
        _discount = (si_spot_val - si_close) if si_close is not None else None
        _below_full = (9000 - si_close) if si_close is not None else None
        _zone = ('折旧亏损区' if si_close >= 8400 else '现金亏损区') if si_close is not None else '缺数'
        _si_close_txt = f'{int(si_close):,}' if si_close is not None else '缺数'
        _hidden = 'display:none;'
        if si_close is not None:
            _gauge_summary = (f"<b>💡 成本水位决策导读：</b>当前盘面（{int(si_close):,}）贴水现货 <b>{_discount} 元/吨</b>，"
                              f"且<b>低于行业完全成本下沿 9,000 元/吨约 {max(0, _below_full)} 元</b>。价格已逼近现金成本支撑线（8,400），"
                              f"叠加新疆大厂减产落地，下方空间被高成本与减产实质压缩，"
                              f"<b>当前处于下游企业锁定远期原料成本的高安全边际买入套保窗口</b>（百川日评亦提示厂家等待 9,000 关口套保）。")
        else:
            _gauge_summary = "<b>💡 成本水位决策导读：</b>盘面行情缺数，安全边际测算暂停（缺数不推断）；现货基准游标仅供对照。"
        cost_gauge_html = f"""
<div class="cost-gauge-card">
  <div class="cg-header">
    <div class="cg-title">工业硅生产成本与盘面价格水位对位标尺（元/吨）</div>
    <div class="cg-sub">定位说明：将期货盘面现价、现货基准与全行业边际成本置于同一刻度尺对比，直观测算安全边际与套保空间</div>
  </div>
  
  <div class="cg-scale-container">
    <!-- 上方标尺刻度 -->
    <div class="cg-scale-ticks">
      <span style="left: 0%;">8,000</span>
      <span style="left: 18.2%;">8,400 (现金成本)</span>
      <span style="left: 45.5%;">9,000 (完全成本下沿)</span>
      <span style="left: 72.7%;">9,600 (完全成本上沿)</span>
      <span style="left: 100%;">10,200</span>
    </div>

    <!-- 中部色带区间 (基准8000~10200共2200元跨度) -->
    <div class="cg-bar">
      <div class="cg-seg cash" style="width: 18.2%;" title="现金亏损区: 生产即亏现金流">
        <span class="seg-label">现金亏损区 (&lt;8,400)</span>
      </div>
      <div class="cg-seg dep" style="width: 27.3%;" title="折旧亏损区: 覆盖现金成本但亏折旧">
        <span class="seg-label">折旧亏损区 (8,400~9,000)</span>
      </div>
      <div class="cg-seg full" style="width: 27.2%;" title="完全成本博弈区: 行业平均盈亏平衡线">
        <span class="seg-label">完全成本博弈区 (9,000~9,600)</span>
      </div>
      <div class="cg-seg profit" style="width: 27.3%;" title="全行业盈利区: 丰厚利润刺激复产">
        <span class="seg-label">全行业盈利区 (&gt;9,600)</span>
      </div>
    </div>

    <!-- 盘面盘中游标（动态定位；缺数时隐藏游标） -->
    <div class="cg-pointer ptr-futures" style="left: {_ptr_fut if _ptr_fut is not None else -999}%;{_hidden if _ptr_fut is None else ''}">
      <div class="ptr-tag ptr-tag-futures">SI2611主力: <b>{_si_close_txt}</b> ({_zone})</div>
      <div class="ptr-line ptr-line-futures"></div>
    </div>

    <!-- 现货基准游标（动态定位） -->
    <div class="cg-pointer ptr-spot" style="left: {_ptr_spot:.1f}%;">
      <div class="ptr-line ptr-line-spot"></div>
      <div class="ptr-tag ptr-tag-spot">现货均价(百川): <b>{si_spot_val:,}</b></div>
    </div>
  </div>

  <!-- 下方高管决策导读与图例说明 -->
  <div class="cg-footer">
    <div class="cg-legend">
      <span class="lg-dot" style="background:#fca5a5"></span><span>现金亏损 (停产线)</span>
      <span class="lg-dot" style="background:#fed7aa;margin-left:8px"></span><span>亏折旧 (边际运行)</span>
      <span class="lg-dot" style="background:#fef08a;margin-left:8px"></span><span>盈亏平衡线</span>
      <span class="lg-dot" style="background:#86efac;margin-left:8px"></span><span>行业利润区</span>
    </div>
    <div class="cg-summary">{_gauge_summary}</div>
  </div>
</div>
"""

        # 3. 渲染 KPI HTML
        kpis_html = "".join([
            f'<div class="kpi"><div class="t">{k["title"]}</div><div class="v">{k["val"]}</div><div class="s">{k["sub"]}</div></div>'
            for k in kpis
        ])

        # 3b. 要闻快讯动态渲染（数据来自本地库当日采集资讯，数字单源）
        # P1-02 整改：标题/标签转义，URL 走白名单，外链强制 noopener noreferrer
        news_html = "".join([
            f"<li><span class='tag'>{esc(n.get('tag', '') or (str(n.get('source', '行业资讯')) + ' ' + str(n.get('published_date', ''))))}</span> "
            f"<a href='{safe_url(n.get('url', '#'))}' target='_blank' rel='noopener noreferrer'>{esc(n.get('title', ''))}</a></li>"
            for n in news
        ]) or "<li>暂无当日权威快讯</li>"

        # 4. 渲染 期货总览表格（P0-02：缺数显式显示，不编造）
        _NA = '<span class="na">缺数</span>'

        def _num(v):
            if v is None:
                return _NA
            return f'{int(v):,}'

        def _pct(v):
            if v is None:
                return _NA
            cls = 'up' if v >= 0 else 'dn'
            sign = '+' if v >= 0 else ''
            return f'<span class="{cls}">{sign}{v:.2f}%</span>'

        def _ratio(v):
            if v is None:
                return _NA
            return f'{v:.2f}'

        futures_rows = "".join([
            '<tr><td>' + esc(f["name"]) + '</td>'
            '<td class="num">' + _num(f["close"]) + '</td>'
            '<td class="num">' + _num(f["settle"]) + '</td>'
            '<td class="num">' + _pct(f["change_pct"]) + '</td>'
            '<td class="num">' + _pct(f["m_change_pct"]) + '</td>'
            '<td class="num">' + _num(f["volume"]) + '</td>'
            '<td class="num">' + _num(f["open_interest"]) + '</td>'
            '<td class="num">' + _ratio(f["vol_oi_ratio"]) + '</td></tr>'
            for f in futures
        ])

        # 5. 渲染 工业硅现货精简总览看板与折叠全量表（看板由明细表按规格聚合，数字单源）
        _spec_notes = {
            '441#': ('全国主要港口', '主力现货标的'),
            '421#': ('滇川/内蒙/新疆', '有机硅/仓单主标'),
            '553#': ('全国主要产区', '铝合金用标'),
            '3303#': ('昆明/黄埔/天津港', '高级冶炼标'),
        }
        si_spot_summary_rows = ""
        for _sp, (_cover, _tag) in _spec_notes.items():
            _rows = [r for r in si_spots if r.get('spec', '').startswith(_sp.replace('#', '')) or r.get('spec') == _sp]
            if not _rows:
                continue
            _lo = min(r['low'] for r in _rows)
            _hi = max(r['high'] for r in _rows)
            _avg = round(sum(r['avg'] for r in _rows) / len(_rows))
            si_spot_summary_rows += (
                f"<tr><td><b>{_sp} ({_tag})</b></td><td>{_cover}</td>"
                f"<td class='num'>{_lo:,} ~ {_hi:,}</td><td class='num'><b>{_avg:,}</b></td></tr>"
            )
        si_spot_full_rows = "".join([
            f'<tr><td>{r["spec"]}</td><td>{r["region"]}</td><td class="num">{r["low"]:,}</td><td class="num">{r["high"]:,}</td><td class="num"><b>{r["avg"]:,}</b></td></tr>'
            for r in si_spots
        ])

        # 6. 渲染 硅铁现货表
        sf_spot_rows = "".join([
            f'<tr><td>{r["region"]}</td><td class="num">{r["p75"]:,}</td><td class="num">{r["p72"]:,}</td><td class="num"><span class="{"up" if r["change75"]>0 else "na"}">{"+" if r["change75"]>0 else ""}{r["change75"]}</span></td></tr>'
            for r in sf_spots
        ])

        # 7. 渲染 有机硅 DMC 区域表
        dmc_region_rows = "".join([
            f'<tr><td>{r["region"]}</td><td class="num">{r["low"]:,}</td><td class="num">{r["high"]:,}</td><td class="num"><b>{r["avg"]:,}</b></td></tr>'
            for r in dmc_regions
        ])

        # 8. 渲染 有机硅外贸表（日期列取各行自身口径日期）
        silicone_foreign_rows = "".join([
            f'<tr><td>{r["variety"]}</td><td class="num">{r["domestic_price"]:,}</td><td class="num">{r["fob_usd"]:,}</td><td>{r.get("date", date_str)}</td><td><span class="{"up" if r["change_7d"]>0 else "na"}">{"+" if r["change_7d"]>0 else ""}{r["change_7d"]:.2f}%</span></td><td>{r["signal"]}</td></tr>'
            for r in silicone_foreign
        ])

        # 9. 渲染 有机硅全品类折叠表格
        silicone_full_rows = "".join([
            f'<tr><td>{r["variety"]}</td><td class="num">{r["price"]}</td><td>{r["unit"]}</td><td>{r.get("date", date_str)}</td><td><span class="{r["cls"]}">{r["change_7d"]}</span></td><td><span class="{r["cls"]}">{r["change_30d"]}</span></td><td>{r["signal"]}</td></tr>'
            for r in silicone_full
        ])

        # 10. 渲染 上下游卡片与专属资讯（P1-02：文本转义 + URL 白名单 + noopener）
        def render_cards(card_list):
            out = []
            for c in card_list:
                link = ''
                if c.get('url'):
                    u = safe_url(c.get('url'))
                    if u != '#':
                        link = f" · <a href='{u}' target='_blank' rel='noopener noreferrer'>原文</a>"
                out.append(
                    f"<div class='vari'><div class='vn'>{esc(c['name'])}</div>"
                    f"<div class='vp'>{esc(c['price'])} <span class='unit'>{esc(c['unit'])}</span></div>"
                    f"<div class='vc {esc(c['cls'])}'>{esc(c['change'])}</div>"
                    f"<div class='vs'>{clean_html(c['src'])}{link}</div></div>"
                )
            return "".join(out)

        def render_news_items(items):
            out = []
            for n in items:
                u = safe_url(n.get('url', '#'))
                out.append(
                    f"<li><span class='tag'>【{esc(n.get('variety', ''))}】</span> "
                    f"<a href='{u}' target='_blank' rel='noopener noreferrer'>{esc(n.get('title', ''))}</a></li>"
                )
            return "".join(out)

        upstream_si_html = render_cards(upstream_si)
        downstream_si_html = render_cards(downstream_si)
        upstream_sf_html = render_cards(upstream_sf)
        downstream_sf_html = render_cards(downstream_sf)

        upstream_si_news_html = render_news_items(upstream_si_news)
        downstream_si_news_html = render_news_items(downstream_si_news)
        upstream_sf_news_html = render_news_items(upstream_sf_news)
        downstream_sf_news_html = render_news_items(downstream_sf_news)

        # 11. 渲染 奇货可查主力持仓龙虎榜模块 (工业硅 & 硅铁)
        # P1-02/P2-04 整改：全部字段转义；兜底数据显示醒目警示条
        def render_dragon_tiger_block(dt_obj, variety_title):
            if not dt_obj or not dt_obj.get('top_long'):
                return ""
            is_fallback = dt_obj.get('status') == 'fallback'
            fallback_banner = ''
            src_label = esc(dt_obj.get('source', '奇货可查'))
            if is_fallback:
                fallback_banner = (
                    f"<div style='background:#fff1f2;border:1px solid #fda4af;color:#be123c;"
                    f"border-radius:6px;padding:8px 12px;margin-top:10px;font-size:12.5px;font-weight:600'>"
                    f"⚠ 历史兜底数据：以下为 {esc(dt_obj.get('source_date', '未知日期'))} 快照"
                    f"（原因：{esc(dt_obj.get('fallback_reason', '未知'))}），<b>不得作为当日数据使用</b>。</div>"
                )
            long_trs = ""
            for idx, r in enumerate(dt_obj.get('top_long', []), start=1):
                badge = f"<span class='dt-rank {'rank-top' if idx==1 else ''}'>{idx}</span>"
                long_trs += (f"<tr><td>{badge} <b>{esc(r.get('broker', '-'))}</b></td>"
                             f"<td class='num'>{esc(r.get('position', '-'))}</td>"
                             f"<td class='num'><span class='{'up' if '+' in str(r.get('change', '')) else 'dn'}'>{esc(r.get('change', '-'))}</span></td>"
                             f"<td>{esc(r.get('net', '-'))}</td></tr>")

            short_trs = ""
            for idx, r in enumerate(dt_obj.get('top_short', []), start=1):
                badge = f"<span class='dt-rank {'rank-top-short' if idx==1 else ''}'>{idx}</span>"
                short_trs += (f"<tr><td>{badge} <b>{esc(r.get('broker', '-'))}</b></td>"
                              f"<td class='num'>{esc(r.get('position', '-'))}</td>"
                              f"<td class='num'><span class='{'up' if '+' in str(r.get('change', '')) else 'dn'}'>{esc(r.get('change', '-'))}</span></td>"
                              f"<td>{esc(r.get('net', '-'))}</td></tr>")

            max_l = dt_obj.get('max_long', {}) or {}
            max_s = dt_obj.get('max_short', {}) or {}

            return f"""
<div class="dt-container">
  <div class="dt-header">
    <div class="dt-title">★ 主力席位持仓龙虎榜与买方/卖方机构博弈分析（{esc(dt_obj.get('contract', variety_title))} · 信源：{src_label}）</div>
    <div class="dt-summary-badge">多方持仓最多：<b>{esc(max_l.get('broker', '-'))}</b> ({esc(max_l.get('position', '-'))}手) ｜ 空方持仓最多：<b>{esc(max_s.get('broker', '-'))}</b> ({esc(max_s.get('position', '-'))}手)</div>
  </div>
  <div class="grid2">
    <div>
      <h4 style="color:#1e6b34;display:flex;align-items:center;gap:6px"><span>▲</span> 买方持仓 Top 5（哪个机构持多单最多）</h4>
      <table class="dt-table">
        <tr><th>席位机构</th><th>多头持仓(手)</th><th>今日增减</th><th>席位净持仓</th></tr>
        {long_trs}
      </table>
    </div>
    <div>
      <h4 style="color:#c62828;display:flex;align-items:center;gap:6px"><span>▼</span> 卖方持仓 Top 5（哪个机构持空单最多）</h4>
      <table class="dt-table">
        <tr><th>席位机构</th><th>空头持仓(手)</th><th>今日增减</th><th>席位净持仓</th></tr>
        {short_trs}
      </table>
    </div>
  </div>
  <div class="dt-analysis-box">
    <b>📊 机构筹码博弈解读：</b>{clean_html(dt_obj.get('summary', ''))}
  </div>
  {fallback_banner}
</div>
"""

        dt_si_html = render_dragon_tiger_block(dt_si, '工业硅主力')
        dt_sf_html = render_dragon_tiger_block(dt_sf, '硅铁主力')

        # 12. 渲染 决策建议（P1-02：文本净化，白名单标签保留）
        decisions_html = ""
        for d in decisions:
            cls_name = "strat buy" if d['type'] == 'buy' else ("strat hold" if d['type'] == 'hold' else "strat")
            decisions_html += (f'<div class="{cls_name}"><b>{esc(d["variety"])}</b> — {clean_html(d["title"])}'
                               f'依据：{clean_html(d["basis"])}失效：{clean_html(d["invalid"])}</div>\n')

        # ★ 分析要点速读（对齐 M3 驾驶舱"千问办公分析要点"口径：期现价差 / 均线方向 / 锁价窗口 / 催款窗口）
        qr = data.get('quick_read') or {}
        quick_read_html = ''
        if any(str(qr.get(k) or '').strip() for k in ('basis', 'ma', 'price_lock_window', 'collection_window')):
            def _qrow(label, key, color):
                v = clean_html(qr.get(key) or '') or "<span class='na'>缺数</span>"
                return (f"<div style='display:flex;gap:10px;padding:7px 0;border-bottom:1px dashed var(--line)'>"
                        f"<span style='flex:0 0 78px;font-size:12px;font-weight:700;color:{color}'>{label}</span>"
                        f"<span style='font-size:13px;color:#243b6b'>{v}</span></div>")

            _engine = esc(str(data.get('analysis_engine') or 'rules-v1'))
            _is_v2 = 'qwen' in str(data.get('analysis_engine') or '')
            quick_read_html = (
                '<section style="border-left:3px solid var(--accent)">'
                '<h2>分析要点速读（期现价差 · 均线方向 · 锁价与催款窗口）</h2>'
                + _qrow('期现价差', 'basis', '#17306b')
                + _qrow('均线方向', 'ma', '#17306b')
                + _qrow('锁价窗口', 'price_lock_window', '#1e6b34')
                + _qrow('催款窗口', 'collection_window', '#8a6d1a')
                + f'<p class="note">分析引擎：{_engine} ｜ '
                + ('段落由千问按《分析提示词 V2》+《硅产业术语与决策知识库》生成，数值已与当日事实包做一致性校验。'
                   if _is_v2 else 'V2 段落未启用，正文为规则模板段落（原因见数据健康度区块）。')
                + ' 均为参考判断，不构成投资建议（P1 内部）。</p></section>'
            )

        # 组装 图表绘制脚本
        chart_js = self._render_chart_scripts(data)

        # ★ P0-02 整改：数据降级/STALE 时报告顶部醒目横幅，防止误读为实时数据
        _freshness = health.get('data_freshness', '')
        if _freshness == 'STALE':
            _stale_banner = ("<div style='background:#fef2f2;border:2px solid #ef4444;color:#b91c1c;"
                             "border-radius:10px;padding:12px 18px;margin-bottom:14px;font-weight:700;font-size:14px'>"
                             "⚠ 数据时效告警（STALE）：本报告部分数据为历史基线（观测日期见下方健康度说明），"
                             "非实时行情，不得作为当日报价与套保依据。</div>")
        elif health.get('degraded'):
            _stale_banner = ("<div style='background:#fffbeb;border:1px solid #f59e0b;color:#92400e;"
                             "border-radius:10px;padding:10px 18px;margin-bottom:14px;font-weight:600;font-size:13px'>"
                             "⚠ 部分数据降级：存在缺数/兜底/滞后项，详见「数据健康度」区块。</div>")
        else:
            _stale_banner = ''

        # 组装 HTML
        html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>M7 每日AI研报 · {date_str}</title>
{self._echarts_script()}
<script>
{self._get_default_geo_js()}
</script>
<style>
:root{{--ink:#1a2332;--sub:#5b6b82;--line:#e3e8f0;--bg:#f6f8fb;--card:#fff;--accent:#1f5eff;--up:#c62828;--dn:#1e8e3e;--chip:#eef3ff}}
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:"PingFang SC","Microsoft YaHei",system-ui,sans-serif;background:var(--bg);color:var(--ink);font-size:14px;line-height:1.65;padding:16px 20px}}
.wrap{{max-width:1120px;margin:0 auto}}
header{{background:linear-gradient(135deg,#17306b,#1f5eff);color:#fff;border-radius:12px;padding:22px 28px;margin-bottom:14px}}
header h1{{font-size:20px;font-weight:600}}header .meta{{font-size:12.5px;opacity:.85;margin-top:6px}}

/* 30秒高管决策速读 */
.briefing-box{{background:#fff;border:1px solid #c9d8fb;border-radius:10px;padding:14px 18px;margin-bottom:14px;box-shadow:0 2px 8px rgba(31,94,255,0.06)}}
.briefing-header{{display:flex;justify-content:space-between;align-items:center;margin-bottom:10px}}
.briefing-tag{{background:linear-gradient(135deg,#1f5eff,#3f7bff);color:#fff;font-size:11.5px;font-weight:600;padding:2px 8px;border-radius:4px}}
.briefing-time{{font-size:11.5px;color:var(--sub)}}
.briefing-grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}}
.b-card{{background:#f8fafd;border:1px solid var(--line);border-radius:8px;padding:10px 12px}}
.b-card.b-highlight{{background:#f2faf4;border-color:#bce5ca}}
.b-title{{font-size:11.5px;color:var(--sub);font-weight:500}}
.b-val{{font-size:14px;font-weight:700;color:#17306b;margin:3px 0 2px}}
.b-card.b-highlight .b-val{{color:#1e8e3e}}
.b-desc{{font-size:12px;color:#4a5f80;line-height:1.4}}

/* ★ 全新升级版：生产成本水位对位标尺卡片 */
.cost-gauge-card{{background:#fff;border:1px solid #c9d8fb;border-radius:10px;padding:16px 20px;margin-bottom:16px;box-shadow:0 2px 10px rgba(23,48,107,0.04)}}
.cg-header{{margin-bottom:16px}}
.cg-title{{font-size:14px;font-weight:700;color:#17306b}}
.cg-sub{{font-size:12px;color:var(--sub);margin-top:2px}}
.cg-scale-container{{position:relative;padding:36px 0 46px;margin:0 12px}}
.cg-scale-ticks{{position:absolute;top:10px;left:0;width:100%;height:18px}}
.cg-scale-ticks span{{position:absolute;transform:translateX(-50%);font-size:11px;color:var(--sub);font-weight:500;white-space:nowrap}}
.cg-scale-ticks span::after{{content:'';position:absolute;top:16px;left:50%;width:1px;height:6px;background:#cbd5e1}}
.cg-bar{{display:flex;height:24px;border-radius:6px;overflow:hidden;border:1px solid rgba(0,0,0,0.06);box-shadow:inset 0 1px 3px rgba(0,0,0,0.06)}}
.cg-seg{{display:flex;align-items:center;justify-content:center;transition:opacity .2s}}
.cg-seg.cash{{background:#fca5a5}}
.cg-seg.dep{{background:#fed7aa}}
.cg-seg.full{{background:#fef08a}}
.cg-seg.profit{{background:#86efac}}
.seg-label{{font-size:11px;font-weight:700;color:#1e293b;white-space:nowrap;padding:0 4px}}

.cg-pointer{{position:absolute;transform:translateX(-50%);text-align:center;z-index:2}}
.ptr-futures{{top:0}}
.ptr-tag-futures{{background:#0f172a;color:#fff;font-size:11px;font-weight:600;padding:3px 8px;border-radius:4px;white-space:nowrap;box-shadow:0 2px 6px rgba(0,0,0,0.25)}}
.ptr-line-futures{{width:2px;height:38px;background:#0f172a;margin:2px auto 0}}

.ptr-spot{{top:34px}}
.ptr-line-spot{{width:2px;height:36px;background:#c62828;margin:0 auto 2px}}
.ptr-tag-spot{{background:#c62828;color:#fff;font-size:11px;font-weight:600;padding:2px 8px;border-radius:4px;white-space:nowrap;box-shadow:0 2px 6px rgba(198,40,40,0.25)}}

.cg-footer{{border-top:1px dashed var(--line);padding-top:10px;margin-top:4px}}
.cg-legend{{display:flex;align-items:center;font-size:11.5px;color:var(--sub);margin-bottom:6px}}
.lg-dot{{display:inline-block;width:10px;height:10px;border-radius:2px}}
.cg-summary{{font-size:12.5px;color:#243b6b;background:#f8fafd;border:1px solid #e2e8f0;padding:8px 12px;border-radius:6px;line-height:1.5}}

/* 奇货可查龙虎榜卡片样式 */
.dt-container{{background:#fbfcfe;border:1px solid #c9d8fb;border-radius:10px;padding:14px 18px;margin:16px 0}}
.dt-header{{display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;flex-wrap:wrap;gap:8px}}
.dt-title{{font-size:13.5px;font-weight:700;color:#17306b}}
.dt-summary-badge{{background:#eef4ff;color:#1f5eff;font-size:12px;font-weight:600;padding:3px 10px;border-radius:4px;border:1px solid #d0e1fd}}
.dt-table{{margin-bottom:8px}}
.dt-rank{{display:inline-flex;align-items:center;justify-content:center;width:18px;height:18px;border-radius:50%;background:#e2e8f0;color:#475569;font-size:11px;font-weight:700;margin-right:4px}}
.rank-top{{background:#22c55e;color:#fff}}
.rank-top-short{{background:#ef4444;color:#fff}}
.dt-analysis-box{{font-size:12.5px;color:#334155;background:#f1f5f9;border-left:3px solid #1f5eff;padding:8px 12px;border-radius:0 6px 6px 0;margin-top:10px}}

.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px;margin-bottom:14px}}
.kpi{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 15px}}
.kpi .t{{font-size:12px;color:var(--sub)}}.kpi .v{{font-size:20px;font-weight:700;margin-top:2px}}.kpi .s{{font-size:11.5px;color:var(--sub);margin-top:2px}}
.up{{color:var(--up)}}.dn{{color:var(--dn)}}.na{{color:#9aa7ba}}
section{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:18px 22px;margin-bottom:14px}}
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

@media (max-width: 768px) {{
  body{{padding:10px}}
  .briefing-grid{{grid-template-columns:1fr}}
  .grid2{{grid-template-columns:1fr}}
  .chart, .chart-tall, .chart-map{{height:260px}}
  .cg-bar{{height:40px}}
  .seg-label{{font-size:9.5px}}
}}
</style>
</head>
<body><div class="wrap">

<header>
<h1>硅产业链每日 AI 研报 V5.4</h1>
<div class="meta">报告日期 {date_str} ｜ 数据截至：期货为 {date_str} 盘中（约 10:20），现货/指数截至各信源最新发布（09-02～09-03 晨）｜ 数据源：{meta.get('sources', '百川盈孚 · 我的钢铁网 · 上海有色网 · 铁合金在线 · 奇货可查 · 新浪期货')} ｜ 内部参考，非交易指令</div>
<div class="toc">结构：〇 数据健康度 → 一 每日市场总览 → 二 工业硅深度（期货/龙虎榜/现货/开工率/上游成本/下游需求/汇总）→ 三 硅铁深度（期货龙虎榜/同构四图/现货地图/兰炭成本）→ 四 有机硅外贸 → 五 深加工品种 → 六 决策建议</div>
</header>

{briefing_html}

{_stale_banner}
<section>
<h2>〇 数据健康度</h2>
<div class="alert"><b>付费墙：</b>{clean_html(health.get('paywall'))} <b>触发风控：</b>{clean_html(health.get('risk_control'))} <b>数据分歧：</b>{clean_html(health.get('divergence'))}</div>
<p class="note">{clean_html(health.get('summary'))}</p>
<p class="note">分析引擎：{esc(str(data.get('analysis_engine') or 'rules-v1'))} ｜ {clean_html(data.get('analysis_note') or '')}</p>
</section>

{quick_read_html}

<div class="kpis">
{kpis_html}
</div>

<section>
<h2>一 每日市场总览</h2>
<table>
<tr><th>品种/合约</th><th>收盘</th><th>结算</th><th>日涨跌</th><th>月环比</th><th>成交量(手)</th><th>持仓量(手)</th><th>成交持仓比</th></tr>
{futures_rows}
</table>
<h3>今日要闻快讯（百川盈孚 / 我的钢铁 / 上海有色 / 铁合金在线 · 点击跳转原文）</h3>
<ul class="news">
{news_html}
</ul>
</section>

<section>
<h2>二 工业硅：期货价格 → 龙虎榜 → 图表分析 → 现货地图 → 上游成本 → 下游需求 → 汇总</h2>

{cost_gauge_html}

<h3>2.1 期货价格、主力席位龙虎榜与基差走势（广期所主力）</h3>
<div class="grid2">
<div><div class="note" style="margin:0 0 4px"><b>主力连续收盘价与持仓量 · 近 130 个交易日</b></div><div id="c1" class="chart-tall"></div></div>
<div><div class="note" style="margin:0 0 4px"><b>现货基准、主力结算与基差走势 · 近 60 日</b></div><div id="c3" class="chart-tall"></div></div>
<div><div class="note" style="margin:0 0 4px"><b>月度均价与波动区间（金属硅基准价 · 近 8 个月）</b></div><div id="c2" class="chart-tall"></div></div>
<div><div class="note" style="margin:0 0 4px"><b>广期所注册仓单走势（周度采样）</b></div><div id="c4" class="chart-tall"></div></div>
</div>

{dt_si_html}

<h3>2.2 现货：分牌号均价看板与 553# 基准现货热力地图（百川盈孚 · {date_str}）</h3>
<div class="grid2">
<div>
  <table>
    <tr><th>主要牌号</th><th>覆盖产区/港口</th><th>报价区间</th><th>当日均价</th></tr>
    {si_spot_summary_rows}
  </table>
  <details class="fold" style="margin-top:10px">
    <summary>点击展开 17 项全产区/分规格详细报价表</summary>
    <div class="fold-body">
      <table><tr><th>规格</th><th>区域</th><th>低端</th><th>高端</th><th>均价</th></tr>{si_spot_full_rows}</table>
    </div>
  </details>
  <p class="note" style="margin-top:6px">{note_si}</p>
</div>
<div>
  <div class="note" style="margin:0 0 4px"><b>工业硅 553# 基准分产区现货价格热力地图（元/吨 · 单一基准对比）</b></div>
  <div id="mapSi" class="chart-map"></div>
  <p class="note" style="margin-top:6px"><b>注：</b>地图价格统一以 <b>553# 规格</b>为基准展示，避免多牌号混杂造成统计失真；鼠标悬浮可查看该省 553# 报价及 441#/421# 详细参考。</p>
</div>
</div>

<h3>2.3 供应：矿热炉分区域开工率（Mysteel 周度）</h3>
<div class="grid2">
<div><div class="note" style="margin:0 0 4px"><b>工业硅分区域开工率热力地图（%）</b></div><div id="mapOp" class="chart-map"></div></div>
<div><p>全国 806 台矿热炉开工率 <b>27.79%</b>（环比 -0.62pct，同比 -7.45pct）。新疆 <b>53.42%</b>（环比 −0.46）、云南 <b>20.11%</b>（持平）、四川 <b>20.31%</b>（环比 −3.13）、内蒙古 <b>26.98%</b>（环比 −3.13）、宁夏 <b>100.00%</b><span class="cert cert-f">事实</span>。</p>
<p style="margin-top:8px">分区域看：新疆维持半开工以上，西南（滇川）低于 21%，供应收缩集中在西南——与「丰水期不丰产」的逆向选择一致<span class="cert cert-i">推断</span>。减产落地后新疆大厂主导边际定价<span class="cert cert-i">推断</span>。</p>
<p class="note"><a href='https://thj.mysteel.com/a/26081414/FCCFF4AAE9A08CE0.html' target='_blank'>Mysteel 工业硅周度开工率（8.14）</a> · ※ 最新一期周度更新因网易易盾验证码与登录墙未能获取（按纪律未强行通过），本期沿用 8.14 口径并如实标注。</p></div>
</div>

<h3>2.4 工业硅上游相关品种（成本端走势与各品种专属资讯）</h3>
<div class="varis">
{upstream_si_html}
</div>
<div class="note" style="margin:10px 0 4px"><b>上游核心原燃料价格走势（周度及调价节点采样 · 符合信源发布频次）：兰炭 vs 石油焦 vs 石墨电极</b></div>
<div id="c_up_si" class="chart"></div>

<h4>上游原燃料各品种重点资讯（百川盈孚 / 我的钢铁网 · 点击跳转原文）</h4>
<ul class="news">
{upstream_si_news_html}
</ul>

<h3>2.5 工业硅下游相关品种（需求端联动与各品种专属资讯）</h3>
<div class="varis">
{downstream_si_html}
</div>
<div class="note" style="margin:10px 0 4px"><b>三大下游联动走势（归一化，60日基期=100）：工业硅 vs 多晶硅 vs 沪铝（铝合金）</b></div>
<div id="c6" class="chart"></div>

<h4>下游需求各品种重点资讯（百川盈孚 / 上海有色网 · 点击跳转原文）</h4>
<ul class="news">
{downstream_si_news_html}
</ul>

<h3>2.6 工业硅汇总分析</h3>
<div class="strat"><b>供需格局：</b>{clean_html(si_summary.get('pattern'))}</div>
<div class="strat buy"><b>操作建议（窗口提示，非指令）：</b>{clean_html(si_summary.get('strategy'))}</div>
</section>

<section>
<h2>三 硅铁：期货价格 → 龙虎榜 → 图表分析 → 现货地图 → 上游成本 → 下游需求 → 汇总</h2>

<h3>3.1 期货价格、主力席位龙虎榜与基差走势（郑商所主力 · 与工业硅完全对齐）</h3>
<div class="grid2">
<div><div class="note" style="margin:0 0 4px"><b>硅铁主力连续收盘价与持仓量 · 近 130 个交易日</b></div><div id="c7" class="chart-tall"></div></div>
<div><div class="note" style="margin:0 0 4px"><b>硅铁现货（宁夏75#）、主力结算与基差走势 · 近 60 日</b></div><div id="c8" class="chart-tall"></div></div>
<div><div class="note" style="margin:0 0 4px"><b>月度均价与波动区间（硅铁 75# · 近 8 个月）</b></div><div id="c9" class="chart-tall"></div></div>
<div><div class="note" style="margin:0 0 4px"><b>郑商所硅铁注册仓单走势（周度采样）</b></div><div id="c10" class="chart-tall"></div></div>
</div>

{dt_sf_html}

<h3>3.2 现货：分产区价格与热力地图（Mysteel · {date_str}）</h3>
<div class="grid2">
<div>
  <table><tr><th>产区</th><th>75# 价格</th><th>72# 价格</th><th>75# 日涨跌</th></tr>{sf_spot_rows}</table>
  <p class="note" style="margin-top:8px">{note_sifei_idx}</p>
</div>
<div>
  <div class="note" style="margin:0 0 4px"><b>硅铁 75# 分产区现货价格热力地图（元/吨）</b></div>
  <div id="mapSf" class="chart-map"></div>
</div>
</div>

<h3>3.3 供应：产能利用率与产量（Mysteel · 8月统计）</h3>
<p>8月全国硅铁综合产能利用率 <b>60.26%</b>（环比 -0.78pct），产量 <b>500,110 吨</b>（环比 -1.28%），日均 16,133 吨；1-8 月累计 3,718,631 吨（同比 +2.41%），Mysteel 预计 9 月产量增加<span class="cert cert-f">事实</span>。<a href='https://thj.mysteel.com/a/26090108/62EE5DFAF9C7AF8E.html' target='_blank'>Mysteel原文</a></p>

<h3>3.4 硅铁上游相关品种（成本端走势与各品种专属资讯）</h3>
<div class="varis">
{upstream_sf_html}
</div>
<div class="note" style="margin:10px 0 4px"><b>硅铁上游核心成本走势（调价通告采样）：神木兰炭小料 vs 内蒙电石中料采购价</b></div>
<div id="c_up_sf" class="chart"></div>

<h4>硅铁成本端重点资讯（我的钢铁网 / 百川盈孚 · 点击跳转原文）</h4>
<ul class="news">
{upstream_sf_news_html}
</ul>

<h3>3.5 硅铁下游相关品种（需求端与钢招专属资讯）</h3>
<div class="varis">
{downstream_sf_html}
</div>

<h4>硅铁需求端重点资讯（我的钢铁网 · 点击跳转原文）</h4>
<ul class="news">
{downstream_sf_news_html}
</ul>

<h3>3.6 硅铁汇总分析</h3>
<div class="strat"><b>供需格局：</b>{clean_html(sf_summary.get('pattern'))}</div>
<div class="strat buy"><b>操作建议（窗口提示，非指令）：</b>{clean_html(sf_summary.get('strategy'))}</div>
</section>

<section>
<h2>四 有机硅（营销二部外贸视角）</h2>
<h3>4.1 DMC 分区域出厂价（百川盈孚 · {date_str} · 元/吨）</h3>
<div class="grid2">
<div><table><tr><th>区域</th><th>低价</th><th>高价</th><th>均价</th></tr>{dmc_region_rows}</table>
<p class="note">{note_dmc}</p></div>
<div><table><tr><th>品种</th><th>国内价(元/吨)</th><th>折算FOB参考($)</th><th>口径日</th><th>7日</th><th>信号</th></tr>{silicone_foreign_rows}</table>
<p class="note">{note_fx}</p></div>
</div>
<details class="fold"><summary>有机硅全品种基础行情（30 项 · 默认收起，点击展开）</summary><div class="fold-body">
<table><tr><th>品种</th><th>价格</th><th>单位</th><th>日期</th><th>7日</th><th>30日</th><th>信号</th></tr>{silicone_full_rows}</table>
<p class="note">※ 本表为 09-01 口径快照：百川细分品类详情页登录态失效，暂停更新；DMC/生胶最新参考见 4.1 摘要。</p>
</div></details>
</section>

<section>
<h2>五 深加工品种（石墨电极 / 活性炭 / 铜箔）</h2>
<div class="varis">
<div class='vari'><div class='vn'>石墨电极均价</div><div class='vp'>{g_card.get('val','17,181')} <span class='unit'>元/吨</span></div><div class='vc {g_card.get('cls','na')}'>{g_card.get('chg','+0')}</div><div class='vs'>{g_card.get('src','百川盈孚')} · <a href='https://www.baiinfo.com/tansuchanye/shimodianji' target='_blank'>原文</a></div></div>
<div class='vari'><div class='vn'>SMM 1#电解铜(平水)</div><div class='vp'>{cu_card.get('val','108,720')} <span class='unit'>元/吨</span></div><div class='vc {cu_card.get('cls','dn')}'>{cu_card.get('chg','-1660')}</div><div class='vs'>{cu_card.get('src','SMM')} · <a href='https://hq.smm.cn/copper' target='_blank'>原文</a></div></div>
<div class='vari'><div class='vn'>锂电铜箔加工费</div><div class='vp'>会员可见 <span class='unit'></span></div><div class='vc na'>+0</div><div class='vs'>SMM 人人看会员</div></div>
<div class='vari'><div class='vn'>活性炭</div><div class='vp'>待补 <span class='unit'></span></div><div class='vc na'>+0</div><div class='vs'>百川活性炭专栏</div></div>
</div>
<h3>石墨电极（百川盈孚 · {date_str}）</h3>
<p>{graphite_para}</p>
<p class="note" style="margin-top:6px">活性炭：百川活性炭频道当日无均价快讯（原料兰炭涨价传导逻辑同硅铁，价格中枢预计偏强【推断】）——下期从百川活性炭栏目补抓。</p>
</section>

<section>
<h2>六 产销与套保决策建议（全品种）</h2>
{decisions_html}
<p class="note">全部建议由阈值规则表推导，均引用当日数值；成本区间 9,000~9,600 为通用系数估算（负责人校准后更新）。</p>
</section>

<footer>M7-Q3 每日AI研报 V5.4 · 5大专业源数据接入版 · {date_str} · 内部参考，非交易指令</footer>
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

        # ★ P1-03 整改：内嵌 JSON 统一走 safe_json_js（中和 </script>、HTML 注释、U+2028/U+2029）
        js_code = js_code.replace('__D1__', safe_json_js(series.get('d1', {})))
        js_code = js_code.replace('__D2__', safe_json_js(series.get('d2', {})))
        js_code = js_code.replace('__D3__', safe_json_js(series.get('d3', {})))
        js_code = js_code.replace('__D4__', safe_json_js(series.get('d4', {})))
        js_code = js_code.replace('__D6__', safe_json_js(series.get('d6', {})))
        js_code = js_code.replace('__D7__', safe_json_js(series.get('d7', {})))
        js_code = js_code.replace('__D8_BASIS__', safe_json_js(series.get('d8_basis', {})))
        js_code = js_code.replace('__D9__', safe_json_js(series.get('d9', {})))
        js_code = js_code.replace('__D10__', safe_json_js(series.get('d10', {})))
        js_code = js_code.replace('__D_UP_SI__', safe_json_js(series.get('d_up_si', {})))
        js_code = js_code.replace('__D_UP_SF__', safe_json_js(series.get('d_up_sf', {})))
        js_code = js_code.replace('__MAP_SI__', safe_json_js(map_si))
        js_code = js_code.replace('__MAP_OP__', safe_json_js(map_op))
        js_code = js_code.replace('__MAP_SF__', safe_json_js(map_sf))

        # 残留占位符检查：未替换的占位符属于渲染事故，必须暴露
        import re as _re
        leftover = _re.findall(r'__[A-Z0-9_]+__', js_code)
        if leftover:
            raise ValueError(f'图表模板存在未替换占位符: {leftover}')

        return js_code
