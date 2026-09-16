# -*- coding: utf-8 -*-
"""
sales_cli.py — 销售支持系统统一命令行总控制台
统一封装智能录入 / 进度提醒 / 经营驾驶舱 / 客户画像 / 培训中心 / 知识库 / 每日研报与外部端口管理。
天然支持人类友好彩色输出与机器自动化 --json 模式。
"""
import os
import sys
import argparse

# 确保项目根目录在 sys.path 中
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from cli.ui import print_header, print_table, c, Colors


class _LenientChoiceMap(dict):
    """argparse choices 的宽松视图：未知首 token 交由子命令动作自行回退。"""

    def __contains__(self, item):
        return True

    def __iter__(self):
        return dict.__iter__(self)

def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sales-cli",
        description="AI 销售支持系统统一命令行终端 (CLI-First 架构底座)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例指令:
  python sales_cli.py ports test --all             # 检测所有外部端口连通性 (CRM/钉钉/ERP等)
  python sales_cli.py m1 parse --file 日报优化/9.4晨会待办.md  # 智能提取晨会纪要行动项
  python sales_cli.py m2 scan                      # 扫描15标准节点超时与SLA预警
  python sales_cli.py m3 export                    # 聚合导出领导驾驶舱看板数据
  python sales_cli.py m6 ask --query "421工业硅"   # 检索行业知识库
  python sales_cli.py m7 run --no-push             # 运行每日AI研报生成流水线
        """
    )
    parser.add_argument("--json", action="store_true", help="启用纯机器 JSON 格式输出")

    subparsers = parser.add_subparsers(dest="module", help="功能子模块")

    # 1. ports 端口管理
    p_ports = subparsers.add_parser("ports", help="外部集成端口管理 (CRM/钉钉/ERP/物流/财务/行情)")
    p_ports_sub = p_ports.add_subparsers(dest="port_action", help="端口操作")
    
    p_ports_list = p_ports_sub.add_parser("list", help="查看所有预留端口状态与端点")
    p_ports_list.add_argument("--json", action="store_true")

    p_ports_test = p_ports_sub.add_parser("test", help="测试端口连通性与健康状态")
    p_ports_test.add_argument("--name", type=str, help="指定端口标识 (crm/dingtalk/erp/logistics/finance/market/knowledge)")
    p_ports_test.add_argument("--all", action="store_true", help="测试全量端口")
    p_ports_test.add_argument("--json", action="store_true")

    p_ports_switch = p_ports_sub.add_parser("switch", help="切换端口运行模式 (mock <-> live)")
    p_ports_switch.add_argument("--name", type=str, required=True, help="端口标识")
    p_ports_switch.add_argument("--mode", type=str, choices=["mock", "live"], required=True, help="运行模式")

    # 2. m1: 智能录入（原 M1）
    p_m1 = subparsers.add_parser("m1", help="智能录入 · 信息自动采集与回填")
    p_m1_sub = p_m1.add_subparsers(dest="m1_action", help="智能录入动作")

    p_m1_parse = p_m1_sub.add_parser("parse", help="解析文本或会议纪要，提取责任人行动项")
    p_m1_parse.add_argument("--file", type=str, help="待解析文件路径 (如: 日报优化/9.4晨会待办.md)")
    p_m1_parse.add_argument("--text", type=str, help="待解析纯文本内容")
    p_m1_parse.add_argument("--json", action="store_true")

    p_m1_sync = p_m1_sub.add_parser("sync", help="将抽取要素自动回填至台账与CRM")
    p_m1_sync.add_argument("--file", type=str, help="输入源文件")

    p_m1_pending = p_m1_sub.add_parser("pending", help="列出待确认的抽取项（来源/置信度/要素摘要）")
    p_m1_pending.add_argument("--json", action="store_true")

    p_m1_confirm = p_m1_sub.add_parser("confirm", help="确认抽取项入账（追加式流水，幂等，不改CRM底表）")
    p_m1_confirm.add_argument("--id", type=str, required=True, help="待确认项 ID（来自 pending 清单）")
    p_m1_confirm.add_argument("--field", type=str, action="append", metavar="列=新值",
                              help="修正后入账，可多次（owner/customer/task/node_id/node_name/urgency）")
    p_m1_confirm.add_argument("--operator", type=str, default="", help="确认人（默认当前系统用户）")
    p_m1_confirm.add_argument("--json", action="store_true")

    # 3. m2: 进度提醒（原 M2）
    p_m2 = subparsers.add_parser("m2", help="进度提醒 · 全流程节点 SLA 预警引擎")
    p_m2_sub = p_m2.add_subparsers(dest="m2_action", help="进度提醒动作")

    p_m2_scan = p_m2_sub.add_parser("scan", help="扫描售前/售中/售后 15 节点 SLA 状态")
    p_m2_scan.add_argument("--json", action="store_true")

    p_m2_alerts = p_m2_sub.add_parser("alerts", help="查询当前预警清单（只读，不推送）")
    p_m2_alerts.add_argument("--level", type=str, choices=["red", "amber", "all"], default="all",
                             help="预警等级筛选：red=红灯需立即处置，amber=黄灯提前跟进，all=全部（默认）")
    p_m2_alerts.add_argument("--format", type=str, choices=["table", "json"], default="table",
                              help="输出格式：table=彩色表格（默认），json=机器可解析 JSON")

    p_m2_disp = p_m2_sub.add_parser("dispatch", help="一键下发预警钉钉卡片与紧急待办 (默认按日去重，每天每条只推一次)")
    p_m2_disp.add_argument("--force", action="store_true", help="强制全量下发，忽略今日去重记录")
    p_m2_disp.add_argument("--dry-run", action="store_true", help="演练模式：只出待发清单与短码，零推送零落库")

    p_m2_poll = p_m2_sub.add_parser("poll", help="进度回收：待办完成状态+群消息短码扫描，回填提醒流水")
    p_m2_poll.add_argument("--dry-run", action="store_true", help="演练模式：只报回收结果，不写台账与表格")
    p_m2_poll.add_argument("--format", type=str, choices=["table", "json"], default="table", help="输出格式")
    p_m2_poll.add_argument("--json", action="store_true")

    p_m2_sched = p_m2_sub.add_parser("schedule", help="Windows 任务计划管理（08:30 分发 / 11:00、17:00 回收）")
    p_m2_sched.add_argument("--install", action="store_true", help="注册两条每日任务")
    p_m2_sched.add_argument("--uninstall", action="store_true", help="删除已注册任务")

    p_m2_todo = p_m2_sub.add_parser("todo", help="向钉钉一键派发督办待办任务")
    p_m2_todo.add_argument("--assignee", type=str, default="王芏洋", help="执行人 (如: 王芏洋)")
    p_m2_todo.add_argument("--title", type=str, default="催收逾期款项与回传盖章合同", help="待办标题")
    p_m2_todo.add_argument("--due", type=str, default="今日 18:00 前", help="截止时限")
    p_m2_todo.add_argument("--comment", type=str, default="", help="任务备注说明")
    p_m2_todo.add_argument("--event", type=str, default="RM-01", help="关联事件类型 (RM-01/RM-06/RM-07)")
    p_m2_todo.add_argument("--overdue", action="store_true", help="一键为所有逾期红灯项自动生成待办")

    # 4. m3: 经营驾驶舱（原 M3）
    p_m3 = subparsers.add_parser("m3", help="经营驾驶舱 · 指标聚合导出")
    p_m3_sub = p_m3.add_subparsers(dest="m3_action", help="驾驶舱动作")

    p_m3_exp = p_m3_sub.add_parser("export", help="汇总导出驾驶舱全景数据包")
    p_m3_exp.add_argument("--output", type=str, default="outputs/cockpit_data.json", help="输出文件路径")
    p_m3_exp.add_argument("--json", action="store_true")

    # 5. m4: 客户画像（原 M4）
    p_m4 = subparsers.add_parser("m4", help="客户画像 · 分层与流失预警")
    p_m4_sub = p_m4.add_subparsers(dest="m4_action", help="客户画像动作")

    p_m4_list = p_m4_sub.add_parser("list", help="查看客户画像分层与指标一览")
    p_m4_list.add_argument("--tier", type=str, default="all",
                           help="按客户分层过滤: 战略/重点/潜力/观察/挽留/all（兼容 '战略客户'、'战略档' 写法）")
    p_m4_list.add_argument("--json", action="store_true")

    p_m4_prof = p_m4_sub.add_parser("profile", help="生成客户 360 度全景画像卡片")
    p_m4_prof.add_argument("--id", type=str, help="客户编号 (如: CUST-1001 / CUST-1005)")
    p_m4_prof.add_argument("--json", action="store_true")

    p_m4_churn = p_m4_sub.add_parser("churn-risk", help="扫描并输出流失风险预警清单")
    p_m4_churn.add_argument("--json", action="store_true")

    p_m4_tier = p_m4_sub.add_parser("confirm-tier", help="导出季度分层确认清单（系统建议 vs 当前层级，只出清单不推送不改级）")
    p_m4_tier.add_argument("--quarter", type=str, default="", help="季度标识 YYYYQn，留空取当季 (如: 2026Q3)")
    p_m4_tier.add_argument("--json", action="store_true")

    # 6. m5: 培训中心（原 M5）
    p_m5 = subparsers.add_parser("m5", help="培训中心 · 五册行业知识与结业考核")
    p_m5_sub = p_m5.add_subparsers(dest="m5_action", help="培训中心动作")

    p_m5_syl = p_m5_sub.add_parser("syllabus", help="查看五册知识地图大纲")
    p_m5_syl.add_argument("--book", type=str, help="指定册号 (01~05)")
    p_m5_syl.add_argument("--json", action="store_true")

    p_m5_quiz = p_m5_sub.add_parser("quiz", help="提取行业考核与保密测验试题")
    p_m5_quiz.add_argument("--book", type=str, help="指定册号 (01~05)")
    p_m5_quiz.add_argument("--random", type=int, nargs="?", const=5, default=None, metavar="N",
                           help="从题库随机抽 N 题（可组合 --book 限册；不带数值默认 5）")
    p_m5_quiz.add_argument("--json", action="store_true")

    p_m5_aud = p_m5_sub.add_parser("audit", help="任务制结业标准按人达标审查")
    p_m5_aud.add_argument("--name", type=str, help="考核学员姓名（不指定则输出在册学员达标概览）")
    p_m5_aud.add_argument("--student", type=str, default=None, help=argparse.SUPPRESS)
    p_m5_aud.add_argument("--json", action="store_true")

    # 7. m6: 知识库（原 M6）
    class M6Subparsers(argparse._SubParsersAction):
        """子命令可省略：'m6 \"421工业硅指标\"' 这类裸问题按 ask 处理（全景总表缺省用法）。"""

        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self._name_map = self.choices
            self.choices = _LenientChoiceMap(self._name_map)

        def add_parser(self, name, **k):
            p = super().add_parser(name, **k)
            self._name_map[name] = p
            return p

        def __call__(self, parser, namespace, values, option_string=None):
            if not values or values[0] not in self._name_map:
                values = ["ask"] + list(values)
            super().__call__(parser, namespace, values, option_string)

    p_m6 = subparsers.add_parser("m6", help="知识库 · 销售问答溯源检索 / 文档入库 / 规模统计")
    p_m6_sub = p_m6.add_subparsers(dest="m6_action", action=M6Subparsers,
                                   metavar="{ask,import,stats}", help="知识库动作")

    p_m6_ask = p_m6_sub.add_parser("ask", help="检索问答（缺省动作，可直接给裸问题）")
    p_m6_ask.add_argument("query", nargs="?", default="", help="检索问题或关键词")
    p_m6_ask.add_argument("--query", dest="query_flag", type=str, default="", help="检索问题（等号写法，与裸问题等价）")
    p_m6_ask.add_argument("--top-k", type=int, default=3, help="返回结果数量")
    p_m6_ask.add_argument("--json", dest="m6_json", action="store_true", help="输出机器 JSON")

    p_m6_imp = p_m6_sub.add_parser("import", help="文档入库与索引维护（幂等，重复导入不产生重复条目）")
    p_m6_imp.add_argument("--file", type=str, help="待入库文档路径 (.md/.markdown/.txt)")
    p_m6_imp.add_argument("--rebuild", action="store_true", help="先重建全量索引；不带 --file 时仅重建索引")
    p_m6_imp.add_argument("--level", type=str, choices=["P0", "P1", "P2"],
                          help="入库密级（省略则自动判定，含限内部/禁发标记者按 P2）")
    p_m6_imp.add_argument("--json", dest="m6_json", action="store_true", help="输出机器 JSON")

    p_m6_stat = p_m6_sub.add_parser("stats", help="文档数、检索条目数与命中统计")
    p_m6_stat.add_argument("--recent", type=int, default=10, help="最近检索流水条数")
    p_m6_stat.add_argument("--json", dest="m6_json", action="store_true", help="输出机器 JSON")

    # 8. m7: 每日研报（原 M7）
    p_m7 = subparsers.add_parser("m7", help="每日研报 · AI 行情研报生成与推送")
    p_m7_sub = p_m7.add_subparsers(dest="m7_action", help="每日研报动作")

    p_m7_run = p_m7_sub.add_parser("run", help="执行一次研报生成与推送流水线")
    p_m7_run.add_argument("--date", type=str, help="指定报告日期 (YYYY-MM-DD)")
    p_m7_run.add_argument("--no-push", action="store_true", help="跳过钉钉推送步骤")
    p_m7_run.add_argument("--force", action="store_true", help="强制模式：即使数据存在降级(STALE)仍执行推送")

    p_m7_status = p_m7_sub.add_parser("status", help="查看行情数据库与研报就绪状态")
    p_m7_status.add_argument("--json", action="store_true")

    p_m7_sub.add_parser("test-push", help="测试钉钉卡片预览推送")
    p_m7_sub.add_parser("daemon", help="启动每日晨间定时守护进程")

    # 9. GUI 本地 Web 驾驶舱与统一 API 网关 (默认协同拉起钉钉Stream机器人)
    for alias in ["gui", "web"]:
        p_g = subparsers.add_parser(alias, help="启动本地 Web 驾驶舱大屏与统一 API 网关服务 (并联动拉起钉钉Stream机器人)")
        p_g.add_argument("--port", type=int, default=8866, help="指定本地服务监听起始端口 (默认: 8866，遇占用自动顺延)")
        p_g.add_argument("--no-browser", action="store_true", help="不自动弹出浏览器")
        p_g.add_argument("--no-stream", action="store_true", help="不联动启动钉钉Stream机器人")

    return parser

def main():
    parser = create_parser()
    args = parser.parse_args()

    if not args.module:
        print_header("AI 销售支持系统 · 统一命令行中台控制台", "System Version: 1.1.0 | Environment: Ready")
        headers = ["模块指令", "功能描述", "主要命令示例"]
        rows = [
            ["ports", "外部端口接入管理 (CRM/钉钉/ERP/物流/财务/行情/搜索)", "python sales_cli.py ports test --all"],
            ["m1",    "信息自动采集、要素抽取与台账回填",                   "python sales_cli.py m1 parse"],
            ["m2",    "售前-售中-售后 15 节点 SLA 扫描与预警引擎",             "python sales_cli.py m2 scan"],
            ["m3",    "领导驾驶舱全景数据聚合与前端桥接导出",                 "python sales_cli.py m3 export"],
            ["m4",    "客户画像打标、分层与流失预警 (P3合规隔离)",            "python sales_cli.py m4 profile --id CUST-1005"],
            ["m5",    "培训中心行业五册学习地图与任务制结业考核",             "python sales_cli.py m5 quiz"],
            ["m6",    "销售内部 Q&A 行业知识库精准溯源检索",                  "python sales_cli.py m6 '工业硅421'"],
            ["m7",    "每日 AI 研报自动化生成、现货推导与推送",               "python sales_cli.py m7 run --no-push"],
            ["gui",   "启动本地 Web 驾驶舱大屏 (联动钉钉Stream机器人)",        "python sales_cli.py gui"],
        ]
        print_table(headers, rows)
        print("使用 'python sales_cli.py [module] --help' 查看各模块详细参数。\n")
        return

    # 路由分发
    if args.module in ["gui", "web"]:
        import web_server
        port = getattr(args, "port", 8866)
        open_browser = not getattr(args, "no_browser", False)
        start_stream = not getattr(args, "no_stream", False)
        web_server.start_gui_server(port=port, open_browser=open_browser, blocking=True, start_stream_bot=start_stream)
    elif args.module == "ports":
        from cli.commands.ports import handle_ports_command
        handle_ports_command(args)
    elif args.module == "m1":
        from cli.commands.m1 import handle_m1_command
        handle_m1_command(args)
    elif args.module == "m2":
        from cli.commands.m2 import handle_m2_command
        handle_m2_command(args)
    elif args.module == "m3":
        from cli.commands.m3 import handle_m3_command
        handle_m3_command(args)
    elif args.module == "m4":
        from cli.commands.m4 import handle_m4_command
        handle_m4_command(args)
    elif args.module == "m5":
        from cli.commands.m5 import handle_m5_command
        handle_m5_command(args)
    elif args.module == "m6":
        from cli.commands.m6 import handle_m6_command
        handle_m6_command(args)
    elif args.module == "m7":
        from cli.commands.m7 import handle_m7_command
        handle_m7_command(args)

if __name__ == "__main__":
    main()

