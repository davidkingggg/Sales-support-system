# -*- coding: utf-8 -*-
"""
main.py — M7 智能研报子系统主执行控制台
数据分层架构：
1. 期货行情（公开标准数据）：新浪公开 API 实时拉取（即查即用，不存本地库）
2. 非标现货与产业指标：本地 SQLite 数据库持久化驱动（严格更新后出报）
"""
import os
import re
import sys
import argparse
from datetime import datetime

if sys.platform == 'win32' and hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

from core.database import MarketDatabase
from core.collector import MarketDataCollector
from core.engine import ReportAnalysisEngine
from core.renderer import ReportHtmlRenderer
from core.dingtalk_service import DingTalkReportService

_DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')


def validate_date_arg(date_str):
    """P2-01/P2-05 整改：--date 必须为合法 YYYY-MM-DD 的今天（不支持历史回溯），
    否则拒绝执行，杜绝路径穿越与'标题历史日期+内容今日数据'的混装报告。"""
    if not _DATE_RE.match(date_str or ''):
        raise ValueError(f"--date 仅接受 YYYY-MM-DD 格式，收到: {date_str!r}")
    parsed = datetime.strptime(date_str, '%Y-%m-%d').date()  # 非真实日期会抛 ValueError
    today = datetime.now().date()
    if parsed != today:
        raise ValueError(
            f"--date 仅支持生成今日({today})报告，不支持历史回溯（收到 {parsed}）。"
            "历史数据由数据库与 series 沉淀，回溯请直接查看归档文件 reports/每日AI研报_*.html")
    return parsed.strftime('%Y-%m-%d')


def validate_html(html_content):
    """P2-09 整改：正式入口内建 HTML 校验，失败阻断归档"""
    import re as _re
    # 模板占位符按确切名单检查（排除 ECharts 内部标识符 ___EC__*___）
    leftover = _re.findall(r'__(?:D\d+(?:_BASIS)?|D_UP_(?:SI|SF)|MAP_(?:SI|OP|SF))__', html_content)
    checks = {
        'has_title': '<title>' in html_content,
        'has_kpis': 'class="kpis"' in html_content,
        'has_echarts': 'echarts' in html_content,
        'has_c1_chart': 'id="c1"' in html_content,
        'has_maps': all(m in html_content for m in ('mapSi', 'mapOp', 'mapSf')),
        'has_decisions': 'class="strat' in html_content,
        'no_leftover_placeholder': not leftover
    }
    return all(checks.values()), checks


def run_subsystem_pipeline(target_date=None, push_dingtalk=True, force=False):
    print(f"\n=======================================================")
    print(f"🚀 每日 AI 研报 · 流水线启动")
    print(f"⏰ 执行时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"=======================================================")

    # P2-01/P2-05：日期入口统一校验（不合法直接终止）
    if target_date:
        target_date = validate_date_arg(target_date)

    db = MarketDatabase()

    # 1. 采集外部行情 ➔ 实时更新非标现货/指标至本地 SQLite 数据库
    print("\n▶ [1/5] 正在采集公开期货盘口，并更新本地非标现货/指标数据库...")
    collector = MarketDataCollector(db=db)
    raw_data = collector.collect_and_sync_db()
    if target_date:
        raw_data['meta']['report_date'] = target_date
    health = raw_data.get('health_status', {})
    db_stats = db.get_db_summary()
    print(f"  ✓ 期货实时盘口: {health.get('live_futures_count')} 个 (公开API实时)")
    print(f"  ✓ 本地现货库: {db_stats['spot_records_count']} 条报价 | 产业指标: {db_stats['indicators_count']} 条 | 行业资讯: {db_stats['news_count']} 条")

    # ★ P0-02 数据时效门槛：基线 STALE 且实时盘口也未连通 → 无任何当日数据，拒绝生成"正常状态"报告
    if health.get('data_freshness') == 'STALE' and not health.get('sina_connected'):
        if not force:
            print("\n❌ [阻断] 基线数据已过期(STALE)且实时盘口未连通 —— 无任何当日有效数据，"
                  "拒绝生成可能误导的报告。确认要强制生成请加 --force。")
            raise SystemExit(2)
        print("\n⚠ [--force] 已知数据全部降级，仍按操作者指令强制生成（报告将带 STALE 横幅）")

    # 2. 从本地 SQLite 数据库与公开期货执行指标推导
    print("\n▶ [2/5] 正在执行全量技术指标计算与规则决策推导...")
    engine = ReportAnalysisEngine(raw_data, db=db)
    analyzed_data = engine.compute_all()
    kpis = analyzed_data.get('kpis', [])
    print(f"  ✓ 计算完成 | 主力收盘: {kpis[0]['val']} | 现货均价: {kpis[1]['val']} | 实时基差: {kpis[2]['val']}")
    print(f"  ✓ 分析引擎: {analyzed_data.get('analysis_engine')} ｜ 事实包 data/analysis_facts_latest.json 已导出")
    if analyzed_data.get('analysis_note'):
        print(f"    ↳ {analyzed_data['analysis_note']}")

    # 3. 增强版 V5.1 HTML 渲染
    print("\n▶ [3/5] 正在渲染增强版 V5.1 HTML 研报（含高管30秒速读与成本标尺）...")
    renderer = ReportHtmlRenderer()
    html_content = renderer.render(analyzed_data)

    # ★ P2-09：校验不通过 → 不归档、不更新 latest、非零退出
    valid, check_details = validate_html(html_content)
    if not valid:
        failed = [k for k, v in check_details.items() if not v]
        print(f"\n❌ [阻断] HTML 校验未通过: {failed}。报告不归档。")
        raise SystemExit(3)
    print("  ✓ HTML 校验通过（DOM 结构 / 图表节点 / 无残留占位符）")

    report_date = analyzed_data['meta'].get('report_date', datetime.now().strftime('%Y-%m-%d'))
    # P2-01：文件名日期只允许来自已校验日期，且输出路径固定在 reports 目录内
    date_clean = report_date.replace('-', '')

    reports_dir = os.path.join(BASE_DIR, 'reports')
    os.makedirs(reports_dir, exist_ok=True)

    archived_html = os.path.abspath(os.path.join(reports_dir, f'每日AI研报_{date_clean}.html'))
    latest_html = os.path.abspath(os.path.join(reports_dir, 'daily_report_latest.html'))
    parent_latest = os.path.abspath(os.path.join(os.path.dirname(BASE_DIR), f'工业硅日度监测_{date_clean}.html'))

    # P2-01：路径边界检查（目标必须位于 reports 目录或上级 M7-扩展能力 目录内）
    _allowed_roots = [os.path.abspath(reports_dir), os.path.abspath(os.path.dirname(BASE_DIR)) + os.sep]
    for _p in (archived_html, latest_html, parent_latest):
        if not (_p.startswith(os.path.abspath(reports_dir) + os.sep) or _p.startswith(_allowed_roots[1])):
            raise SystemExit(f"❌ [阻断] 输出路径越界: {_p}")

    with open(archived_html, 'w', encoding='utf-8') as f:
        f.write(html_content)
    with open(latest_html, 'w', encoding='utf-8') as f:
        f.write(html_content)
    with open(parent_latest, 'w', encoding='utf-8') as f:
        f.write(html_content)

    print(f"  ✓ 报告已生成并归档: {archived_html} ({len(html_content):,} 字节)")

    # 4. 多维表格（本地 JSON 镜像归档；钉钉 API 未接通，如实表述）
    print("\n▶ [4/5] 正在回写结构化指标至本地多维表格镜像（钉钉 API 未接通）...")
    ding_service = DingTalkReportService()
    base_record = ding_service.archive_to_multidimensional_base(analyzed_data, archived_html)
    print(f"  ✓ 本地镜像归档完成 (Record ID: {base_record.get('record_id')})")

    # 5. 钉钉群聊/个人卡片推送
    # ★ P0-02 联动：数据降级（STALE/缺数/兜底）时默认不对外推送，防止过期数据误导群成员
    health_alert = analyzed_data.get('health_alert', {})
    degraded = bool(health_alert.get('degraded')) or health.get('data_freshness') in ('STALE', 'AGED')
    if push_dingtalk and degraded and not force:
        print("\n⏭ [5/5] 已跳过钉钉推送：本次数据存在降级（STALE/缺数/兜底）。确认推送请加 --force。")
    elif push_dingtalk:
        print("\n▶ [5/5] 正在生成 200 字 Markdown 高管决策早报卡片并分发推送...")
        card_md = ding_service.format_markdown_card(analyzed_data, archived_html)
        push_res = ding_service.push_to_groups_and_individuals(card_md, archived_html)
        print(f"  ✓ 钉钉推送状态: {push_res.get('status')} | 群聊: {push_res.get('pushed_groups')} | 人员: {push_res.get('pushed_individuals')}")
        if push_res.get('status') != 'success':
            print(f"    ↳ {push_res.get('detail')}")
    else:
        print("\n▶ [5/5] 已跳过钉钉推送步骤 (--no-push)")

    print(f"\n=======================================================")
    print(f"🎉 每日 AI 研报全链路执行圆满成功！")
    print(f"📁 本地现货库: {db.db_path}")
    print(f"📄 全景 HTML 报告: {archived_html}")
    print(f"🔗 快速镜像入口: {latest_html}")
    print(f"=======================================================\n")
    return archived_html

def main():
    parser = argparse.ArgumentParser(description="M7 智能研报自动化子系统")
    parser.add_argument('--run-now', action='store_true', help='立即执行一次完整研报生成与推送流水线')
    parser.add_argument('--test-push', action='store_true', help='测试钉钉 Markdown 卡片生成与推送')
    parser.add_argument('--date', type=str, default=None, help='指定生成日期 (仅支持今天 YYYY-MM-DD，历史回溯已禁用)')
    parser.add_argument('--no-push', action='store_true', help='生成研报但不推送钉钉')
    parser.add_argument('--daemon', action='store_true', help='启动每日 07:45 定时守护进程')
    parser.add_argument('--force', action='store_true', help='数据降级时仍强制生成并推送（报告将带降级横幅）')

    args = parser.parse_args()

    if args.test_push:
        print("▶ 测试钉钉卡片生成...")
        db = MarketDatabase()
        collector = MarketDataCollector(db=db)
        raw_data = collector.collect_and_sync_db()
        engine = ReportAnalysisEngine(raw_data, db=db)
        analyzed_data = engine.compute_all()
        ding_service = DingTalkReportService()
        card_md = ding_service.format_markdown_card(analyzed_data, "d:/Users/HSGY/Desktop/AI Projects/M7-扩展能力/Q3-每日AI研报/reports/daily_report_latest.html")
        print("\n--- 钉钉 Markdown 卡片预览 ---")
        print(card_md)
        print("----------------------------\n")
        ding_service.push_to_groups_and_individuals(card_md, "reports/daily_report_latest.html")
        return

    if args.daemon:
        from scheduler import start_daemon_scheduler
        start_daemon_scheduler()
        return

    # 默认直接执行全流程
    try:
        run_subsystem_pipeline(target_date=args.date, push_dingtalk=(not args.no_push), force=args.force)
    except ValueError as ve:
        print(f"\n❌ 参数校验失败: {ve}")
        raise SystemExit(1)

if __name__ == '__main__':
    main()
