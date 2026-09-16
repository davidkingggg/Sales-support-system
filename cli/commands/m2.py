# -*- coding: utf-8 -*-
"""
cli/commands/m2.py — M2 全流程 SLA 提醒引擎子命令
严格遵循《标准阶段与节点字典》中 RM-01~RM-07 预置规则：
- RM-01: 应收到期前 7/3/1 天提醒，逾期生成待办+抄送主管，超期进驾驶舱红灯区
- RM-06: 合同盖章 3 天未回传扫描件
- RM-07: 物流在途异常事件即刻提醒
- RM-04: 客诉异常响应

阈值自 data/port_state/sla_rules_config.json 动态加载（config_manager 强类型读取），
界面/手工改配置即刻生效，无需改代码；默认阈值与原硬编码行为完全一致。
"""
import os
import re
import sys
import json
from datetime import datetime
from typing import List, Dict, Any, Optional
from ports import get_port
from cli.ui import print_header, print_table, print_json, print_success, print_warning, print_error, print_info, c, Colors
from cli.commands import m2_flow as mf
from config_manager import load_sla_rules

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEDUP_CACHE_FILE = os.path.join(ROOT_DIR, "data", "port_state", "daily_dispatched_cache.json")

def _load_dispatched_cache() -> Dict[str, Any]:
    try:
        if os.path.exists(DEDUP_CACHE_FILE):
            with open(DEDUP_CACHE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return {}

def _save_dispatched_cache(cache: Dict[str, Any]):
    try:
        os.makedirs(os.path.dirname(DEDUP_CACHE_FILE), exist_ok=True)
        with open(DEDUP_CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


NODE_STAGE = {"PRE": "售前", "SAL": "售中", "POST": "售后"}


def _money(v: Any) -> str:
    """金额安全格式化：None/空/非数值 → "—"，避免单行脏数据打挂整次扫描。"""
    if v is None or v == "":
        return "—"
    try:
        return f"￥{float(v):,.2f}"
    except (TypeError, ValueError):
        return f"￥{v}"


def _decorate_alerts(alerts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """为每条预警补机读分级字段（不改变条数与既有字段）。

    - stage：节点 ID 前缀 → 售前/售中/售后
    - severity：优先取规则配置指定的 severity_default（红/黄可配），
      未指定时 amber = 临期预警（提前跟进）；red = 逾期/红灯/事件告警（需立即处置）
    """
    for a in alerts:
        prefix = (a.get("node_id") or "").split("-")[0]
        a["stage"] = NODE_STAGE.get(prefix, "")
        hint = a.pop("_severity_hint", None)
        if hint in ("red", "amber"):
            a["severity"] = hint
        else:
            a["severity"] = "amber" if "临期" in (a.get("level") or "") else "red"
    return alerts


def _parse_days(pattern: str, text: str) -> Optional[int]:
    """从单据状态文本中提取天数（如 "逾期超期5天" → 5、"临期T-3" → 3）。"""
    m = re.search(pattern, text or "")
    return int(m.group(1)) if m else None


def _days_to(date_str: Any) -> Optional[int]:
    """日期字符串距今天数（正=未来，负=已过去）；解析失败返回 None。"""
    try:
        d = datetime.strptime(str(date_str), "%Y-%m-%d").date()
        return (d - datetime.now().date()).days
    except (TypeError, ValueError):
        return None


def scan_all_sla_rules() -> List[Dict[str, Any]]:
    """
    聚合 CRM、物流、合同全链路数据，扫描 SLA 违例项。
    规则阈值全部从 data/port_state/sla_rules_config.json 动态读取（改配置即刻生效）；
    默认阈值下输出与历史硬编码版本完全一致。
    """
    rules = load_sla_rules()
    alerts = []
    crm = get_port("crm")
    supply = get_port("logistics")

    # 1. 扫描应收回款 (POST-01 / RM-01)
    rule01 = rules.get("RM-01")
    if rule01 is not None and rule01.is_enabled:
        advance_days = rule01.get_days_list("advance_days", [7, 3, 1])
        overdue_red_days = rule01.get_int("overdue_red_days", 1)
        min_amount = rule01.get_float("min_amount_threshold", 0.0)

        receivables = crm.list_receivables()
        for r in receivables:
            # 起算金额门槛：小额应收过滤（优先未清金额，缺省回落单据金额）
            amt = r.get("unpaid_amount") or r.get("amount") or 0
            try:
                if float(amt) < min_amount:
                    continue
            except (TypeError, ValueError):
                pass

            r_status = r.get("status") or ""
            if "逾期" in r_status:
                # 逾期天数：优先取单据状态自带数值，取不到按到期日推算
                od = _parse_days(r"逾期超期(\d+)天", r_status)
                if od is None:
                    dt = _days_to(r.get("due_date"))
                    od = -dt if dt is not None and dt < 0 else None
                if od is not None and od < overdue_red_days:
                    level, hint = "逾期跟进", "amber"   # 轻度逾期：黄灯提醒
                else:
                    level, hint = "红灯超期", "red"      # 达到红灯升级天数：督办
                alerts.append({
                    "rule_id": "RM-01",
                    "node_id": "POST-01",
                    "node_name": "回款倒计时",
                    "level": level,
                    "owner": r.get("salesman"),
                    "entity": r.get("customer_name"),
                    "detail": f"应收逾期: {_money(r.get('amount'))} (到期日: {r.get('due_date')}, 账龄: {r.get('aging_days')}天)",
                    "action_suggestion": "升级至驾驶舱红灯区，一键 DING 督办并抄送部门领导",
                    "_severity_hint": hint,
                })
            elif "临期" in r_status:
                # 倒计时天数：优先取状态自带 T-N，取不到按到期日推算
                t = _parse_days(r"临期T-(\d+)", r_status)
                if t is None:
                    dt = _days_to(r.get("due_date"))
                    t = dt if dt is not None and dt >= 0 else None
                # 不在提醒档位内且未到最高档 → 不提醒（改 advance_days 即时生效）
                if t is not None and t not in advance_days and t > max(advance_days):
                    continue
                alerts.append({
                    "rule_id": "RM-01",
                    "node_id": "POST-01",
                    "node_name": "回款倒计时",
                    "level": "临期预警",
                    "owner": r.get("salesman"),
                    "entity": r.get("customer_name"),
                    "detail": f"承诺回款倒计时 T-{t if t is not None else advance_days[-1]}: {_money(r.get('amount'))} (承诺日: {r.get('promise_date')})",
                    "action_suggestion": "下发钉钉卡片提醒责任人提前向客户对账",
                    "_severity_hint": "amber",
                })

    # 2. 扫描合同扫描件回传 (PRE-06 / RM-06)
    rule06 = rules.get("RM-06")
    if rule06 is not None and rule06.is_enabled:
        overdue_days = rule06.get_int("overdue_days", 3)
        contracts = crm.list_contracts()
        for ct in contracts:
            if not ct.get("scanned_copy_uploaded", False):
                # 签订日至今天数；解析失败视为超期（保持保守提醒）
                days_since = _days_to(ct.get("sign_date"))
                if days_since is not None and -days_since < overdue_days:
                    continue
                alerts.append({
                    "rule_id": "RM-06",
                    "node_id": "PRE-06",
                    "node_name": "合同签订",
                    "level": "逾期跟进",
                    "owner": ct.get("salesman"),
                    "entity": ct.get("customer_name"),
                    "detail": f"合同 {ct.get('contract_no')} 盖章后超 {overdue_days} 天未回传正式扫描件",
                    "action_suggestion": "生成钉钉待办，催促业务员上传归档",
                    "_severity_hint": rule06.severity_default,
                })

    # 3. 扫描物流在途异常 (SAL-04 / RM-07，事件型)
    rule07 = rules.get("RM-07")
    if rule07 is not None and rule07.is_enabled:
        trackings = supply.list_logistics_trackings(only_exceptions=True)
        for tr in trackings:
            alerts.append({
                "rule_id": "RM-07",
                "node_id": "SAL-04",
                "node_name": "在途跟踪",
                "level": "事件告警",
                "owner": "跟单/内勤",
                "entity": f"运单 {tr.get('waybill_no')} ({tr.get('origin')}->{tr.get('destination')})",
                "detail": f"异常预警: {tr.get('exception_reason')} (预计送达延误)",
                "action_suggestion": "钉钉卡片一键拉群协调司机与通知客户调整收货计划",
                "_severity_hint": rule07.severity_default,
            })

    return _decorate_alerts(alerts)


def _summary_counts(alerts: List[Dict[str, Any]]) -> Dict[str, int]:
    """预警分级计数（red=需立即处置，amber=提前跟进）。"""
    return {
        "total": len(alerts),
        "red": sum(1 for a in alerts if a.get("severity") == "red"),
        "amber": sum(1 for a in alerts if a.get("severity") == "amber"),
    }


def _handle_alerts(args):
    """预警清单查询：复用扫描引擎，只读不发推送（大屏红灯区同一数据源）。"""
    level = getattr(args, "level", "all") or "all"
    fmt = getattr(args, "format", "table") or "table"

    alerts = []
    try:
        alerts = scan_all_sla_rules()
    except Exception as ex:
        if fmt == "json":
            print_json({"code": 500, "status": "error", "message": f"预警扫描引擎异常: {ex}",
                        "level": level, "counts": {"total": 0, "red": 0, "amber": 0},
                        "returned": 0, "alerts": []})
        else:
            print_error(f"预警扫描引擎异常，无法出具清单: {ex}")
        sys.exit(1)

    counts = _summary_counts(alerts)
    rows = alerts if level == "all" else [a for a in alerts if a.get("severity") == level]
    rows = sorted(rows, key=lambda a: (0 if a.get("severity") == "red" else 1, a.get("rule_id", "")))

    if fmt == "json":
        print_json({
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "level": level,
            "counts": counts,
            "returned": len(rows),
            "alerts": rows,
        })
        return

    scope = {"all": "全部等级", "red": "红灯（需立即处置）", "amber": "黄灯（提前跟进）"}[level]
    print_header("预警查询 · 当前预警清单", f"筛选 {scope} | 共 {len(rows)} 项（红灯 {counts['red']} · 黄灯 {counts['amber']} · 全量 {counts['total']}）· 只读查询不推送")
    headers = ["规则", "阶段", "标准节点", "等级", "责任人", "关联对象", "详情"]
    table_rows = []
    for a in rows:
        color = Colors.RED if a["severity"] == "red" else Colors.YELLOW
        table_rows.append([
            a["rule_id"],
            a["stage"],
            f"{a['node_id']} {a['node_name']}",
            c(a["level"], color),
            a["owner"],
            a["entity"],
            a["detail"],
        ])
    print_table(headers, table_rows)
    if not rows:
        print_info("当前筛选条件下无预警项。")
    else:
        print_info("提示: 红灯项可在大屏红灯区一键拉群跟进 / 发起审批（动作契约见 M2 功能文档）。")


def handle_m2_command(args):
    action = getattr(args, "m2_action", "scan")

    if action == "alerts":
        _handle_alerts(args)

    elif action == "poll":
        _handle_poll(args)

    elif action == "schedule":
        _handle_schedule(args)

    elif action == "scan":
        alerts = scan_all_sla_rules()

        if getattr(args, "json", False):
            print_json({"total_alerts": len(alerts), "alerts": alerts})
            return

        print_header("进度提醒 · 节点 SLA 扫描报告", f"基于标准阶段15节点规则，共侦测到 {len(alerts)} 项风险提醒")
        headers = ["规则编号", "标准阶段", "风险等级", "责任角色", "关联对象/客户", "风险详情", "AI 处置建议"]
        rows = []
        for a in alerts:
            lvl_color = Colors.RED if "红灯" in a["level"] else (Colors.YELLOW if "临期" in a["level"] else Colors.MAGENTA)
            rows.append([
                a["rule_id"],
                f"{a['node_id']} {a['node_name']}",
                c(a["level"], lvl_color),
                a["owner"],
                a["entity"],
                a["detail"],
                a["action_suggestion"]
            ])
        print_table(headers, rows)
        print_info("提示: 运行 'sales-cli m2 dispatch' 可一键将提醒推送到钉钉卡片与待办中心。")

    elif action == "dispatch":
        force = getattr(args, "force", False)
        dry = getattr(args, "dry_run", False)
        alerts = scan_all_sla_rules()
        ding = get_port("dingtalk")

        today_str = datetime.now().strftime("%Y-%m-%d")
        cache = _load_dispatched_cache()
        today_sent = cache.get(today_str, {})

        print_header("进度提醒 · 一键分发",
                     f"模式 {ding.mode.upper()}{' · DRY-RUN 演练（零推送）' if dry else ''} | 每日防轰炸去重: {'强制关闭(--force)' if force else '开启(每条每天仅发1次)'}")
        delivered, planned, failed, skipped = 0, 0, 0, 0
        pending_cmds: List[str] = []
        ledger = mf.load_ledger()
        flow_records: List[dict] = []

        def tally(resp) -> int:
            """0=已下发 1=待直调计划 2=失败"""
            data = resp.data or {}
            if not resp.success:
                return 2
            if data.get("delivered") is False and (data.get("pending_dws") or data.get("deferred")):
                for cmd in data.get("pending_dws", []) or []:
                    pending_cmds.append(cmd)
                return 1
            return 0

        for a in alerts:
            alert_key = f"{a.get('rule_id')}_{a.get('node_id')}_{a.get('entity')}_{a.get('level')}"
            if not force and alert_key in today_sent:
                skipped += 1
                print_info(f"  ⏭ 本日已下发该预警，自动跳过: [{a.get('rule_id')}] {a.get('entity')} ({a['node_name']})")
                continue

            code = mf.next_alert_code(ledger + flow_records)
            card_md = mf.render_alert_card(a, code)
            route = mf._route_for(a.get("rule_id", ""))

            if dry:
                print_info(f"  [演练] {code} · {a.get('rule_id')} · {a.get('entity')} → 群卡片+@{a.get('owner')}"
                           + ("；红灯将建真实待办" if a.get("severity") == "red" else ""))
                flow_records.append(mf.build_flow_record(a, code, todo_task_id=f"<dry:{code}>", status="演练"))
                continue

            # ① 群卡片推送（webhook 机器人 + @相关人），正文为 v2.1 决策卡片模板
            if hasattr(ding, "dispatch_routed_event"):
                resps = ding.dispatch_routed_event(
                    event_type=a.get("rule_id", "RM-01"),
                    title=f"【SLA预警】{a['node_name']} - {a['entity']} · {code}",
                    markdown=card_md,
                    owner=a.get("owner"),
                    actions=[{"label": "一键跟进", "action": "follow_up"}, {"label": "申请展期", "action": "delay"}]
                )
                r = tally(resps[0]) if resps else 0
            else:
                resp = ding.send_interactive_card(
                    title=f"【SLA预警】{a['node_name']} - {a['entity']} · {code}",
                    markdown=card_md,
                    actions=[{"label": "一键跟进", "action": "follow_up"}, {"label": "申请展期", "action": "delay"}],
                    target_users=[a["owner"]],
                )
                r = tally(resp)
            delivered += r == 0; planned += r == 1; failed += r == 2

            # ② 红灯 → 真实钉钉待办（poll 第②层权威完成信号依赖真实 taskId）
            auto_todo = route.get("auto_todo", True)
            todo_deadline = route.get("todo_deadline", "今日 18:00 前")
            task_id = ""
            if auto_todo and a.get("severity") == "red":
                tmode, task_id, tnote = mf.create_real_todo(mf.todo_title(a, code), a.get("owner") or "王芏洋", todo_deadline)
                if task_id:
                    mf.add_todo_comment(task_id, a.get("detail", ""))
                if tmode == "pending":
                    planned += 1
                    print_warning(f"  待办待宿主直调: {code}（dws todo +create 未在本环境执行）")
                elif tmode == "failed":
                    failed += 1
                    print_error(f"  待办创建失败: {code} · {tnote}")
                else:
                    delivered += 1

            # ③ 流水台账记录（本地镜像 + AI 表格，§4.5 表格做结果台账不做触发器）
            flow_records.append(mf.build_flow_record(a, code, todo_task_id=task_id))

            today_sent[alert_key] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        if not dry:                       # 演练严格零副作用：不写去重缓存
            cache[today_str] = today_sent
            _save_dispatched_cache(cache)

        if flow_records:
            if not dry:
                mf.upsert_ledger(flow_records)
                mode, enriched = mf.flow_table_create(flow_records)
                if mode == "delivered":
                    with_id = [e for e in enriched if e.get("recordId")]
                    if with_id:
                        led = mf.load_ledger()
                        for e in with_id:
                            for row in led:
                                if row.get("单号") == e["单号"]:
                                    row["recordId"] = e["recordId"]
                        mf.save_ledger(led)
                    print_success(f"提醒流水已写入 AI 表格 {len(enriched)} 条（本地台账镜像同步）")
                else:
                    print_warning(f"AI 表格写入状态: {mode}（本地台账已先行落库，表格待补写，不谎报）")

        if delivered:
            if getattr(ding, "mode", "").lower() == "mock":
                print_success(f"Mock 发件箱捕获 {delivered} 项（演示留痕，未实际下发钉钉）")
            else:
                print_success(f"已真实下发钉钉：{delivered} 项")
        if skipped:
            print_info(f"今日已下发并自动去重跳过：{skipped} 项 (避免刷屏群聊)")
        if planned:
            print_warning(f"待直调下发（千问办公宿主 dws 未实际执行）：{planned} 项")
            print_info("由千问办公按下列 dws 命令 Bash 直调执行：")
            for cmd in pending_cmds:
                print(f"     {c(cmd, Colors.DIM)}")
        if failed:
            print_error(f"下发失败：{failed} 项（请检查 userId 解析 / dws 授权）")
        if not alerts:
            print_info("本次无风险提醒可下发。")

    elif action == "todo":
        ding = get_port("dingtalk")
        assignee = getattr(args, "assignee", None) or "王芏洋"
        title = getattr(args, "title", None) or "催收逾期款项与回传盖章合同"
        due_time = getattr(args, "due", None) or "今日 18:00 前"
        comment = getattr(args, "comment", None) or "请责任人加急跟进处理，完成请在群内回复闭环。"
        all_overdue = getattr(args, "overdue", False)

        print_header("进度提醒 · 钉钉待办一键派发", f"模式: {ding.mode.upper()}")

        if all_overdue:
            alerts = scan_all_sla_rules()
            overdue_alerts = [a for a in alerts if "红灯" in a["level"] or "逾期" in a["level"]]
            print_info(f"正在为扫描到的 {len(overdue_alerts)} 笔逾期单据批量生成待办督办任务...")
            sent_count = 0
            for a in overdue_alerts:
                resps = ding.dispatch_routed_todo(
                    event_type=a.get("rule_id", "RM-01"),
                    title=f"处理 {a['entity']} {a['node_name']} 风险",
                    assignee=a.get("owner", assignee),
                    due_time=due_time,
                    comment=a.get("detail", ""),
                    priority=20
                )
                if resps and any(r.success for r in resps):
                    sent_count += 1
                    print_success(f"  ✓ 待办已派发: [{a.get('rule_id')}] {a.get('entity')} -> 执行人: {a.get('owner')}")
            print_success(f"🎉 逾期督办待办批量派发完成，共送达 {sent_count} 项！")
        else:
            event_type = getattr(args, "event", "RM-01")
            resps = ding.dispatch_routed_todo(
                event_type=event_type,
                title=title,
                assignee=assignee,
                due_time=due_time,
                comment=comment,
                priority=20
            )
            if resps and any(r.success for r in resps):
                print_success(f"🎉 钉钉待办任务已成功派发！执行人: {assignee}，时限: {due_time}")
            else:
                err = resps[0].error if resps else "未知错误"
                print_error(f"待办派发失败: {err}")



def _handle_poll(args):
    """进度回收（方案C §4.5 三层锚定）：待办 isDone 权威完成 → 短码扫描 → 软匹配兜底。"""
    dry = getattr(args, "dry_run", False)
    as_json = getattr(args, "json", False) or getattr(args, "format", "table") == "json"

    res = mf.run_poll(dry_run=dry)
    if as_json:
        print_json(res)
        return

    print_header("进度提醒 · 回收轮询",
                 f"{'DRY-RUN 演练（零写入）' if dry else '已执行'} | 在办 {res['checked']} 条 | 完成 {len(res['done'])} | 有进展 {len(res['progress'])} | 拉群请求 {len(res['group_requests'])} | 声称完成待核 {len(res.get('pending_confirm', []))} | 歧义待人工 {len(res['ambiguous'])}")
    if res["done"]:
        for d in res["done"]:
            print_success(f"  ✓ {d['单号']} ← {d['来源']}")
    for p in res["progress"]:
        print_info(f"  · {p['单号']} 进展：{p['text']}")
    for g in res["group_requests"]:
        print_warning(f"  ⚑ {g['单号']} 收到拉群请求（一期登记意图，拉群动作待宿主执行）")
    for pc in res.get("pending_confirm", []):
        print_info(f"  ⏳ {pc['单号']} 群内声称已完成，待办未勾选 → 不判完成（下轮以 isDone 核实）")
    for amb in res["ambiguous"]:
        print_warning(f"  ? 歧义不回填（宁漏不错）: {amb['text']} → 候选 {amb['candidates']}")
    if res["todo_probe"] == "unavailable":
        print_info("  待办状态查询不可用（宿主环境或无 taskId），本轮仅群消息层生效")
    if res["table_write"] == "pending":
        print_warning("  AI 表格回填待宿主直调（本地台账已更新）")
    if not res["done"] and not res["progress"] and not res["group_requests"]:
        print_info("  本轮无状态变化。")


def _handle_schedule(args):
    """Windows 任务计划注册（方案C 调度落地，08:30 dispatch / 11:00+17:00 poll）。"""
    import sys
    py = sys.executable
    repo = mf.ROOT_DIR
    if getattr(args, "install", False):
        print_header("进度提醒 · 任务计划注册", f"Python: {py}")
        for line in mf.schedule_install(py, repo):
            print_info("  " + line)
        print_info("提示: 任务以当前用户身份运行；dws 需在 PATH（用户真实终端默认满足）。")
    elif getattr(args, "uninstall", False):
        for line in mf.schedule_uninstall():
            print_info("  " + line)
    else:
        print_header("进度提醒 · 任务计划状态", "schtasks 查询")
        for line in mf.schedule_status():
            print_info("  " + line)
        print_info("注册: m2 schedule --install | 卸载: m2 schedule --uninstall")
