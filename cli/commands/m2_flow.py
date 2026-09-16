# -*- coding: utf-8 -*-
"""
cli/commands/m2_flow.py — 方案 C 落地：短码引擎 + 卡片模板 v2.1 渲染 + 提醒流水台账 + poll 三层回收

设计依据：《M2-提醒引擎/功能文档.md》§4（模板/占位符/链路）、§4.5（方案 C 全链路与三层锚定）。
纯本地 CLI 驱动：AI 多维表格做结果台账（被写，不做触发器）；dws 不可用时一律降级为
pending 计划并如实标注，绝不谎报送达（与 ports/dingtalk_port.py 同一约定）。
"""
import os
import re
import json
import subprocess
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STATE_DIR = os.path.join(ROOT_DIR, "data", "port_state")
LEDGER_FILE = os.path.join(STATE_DIR, "alert_flow_ledger.json")
WATERMARK_FILE = os.path.join(STATE_DIR, "m2_poll_watermark.json")
ROUTES_FILE = os.path.join(STATE_DIR, "dingtalk_routes.json")

# 提醒流水表（AI 多维表格）——真实创建资产，ID 登记于 M2 功能文档 §7
FLOW_BASE_ID = "r1R7q3QmWe7wZA6Gi67pON7QJxkXOEP2"
FLOW_TABLE_ID = "rcAdoZE"

# 字段名 → 列（与建表一致，全部 text）
FLOW_FIELDS = ["单号", "发送时间", "规则", "阶段", "节点", "级别", "客户", "金额",
               "责任人", "待办taskId", "待办截止", "状态", "进展备注", "最近更新"]

SEVERITY_ICON = {"red": "🔴", "amber": "🟡"}
EVENT_RULES = {"RM-07"}          # 事件型用 🟠
NODE_ROLE_FALLBACK = {"PRE": "业务员", "SAL": "跟单/内勤", "POST": "业务员/内勤"}
DONE_KEYWORDS = ["已完成", "已处理", "已闭环", "已回款", "款已收", "已到账", "已签收", "已上传", "已回传", "搞定了", "处理完"]
GROUP_KEYWORDS = ["拉群", "建群", "拉个群"]


# ---------------------------------------------------------------- dws 执行层

def _agent_runtime() -> bool:
    return bool(os.environ.get("QWENWORK_AGENT") or os.environ.get("QODER_AGENT")
                or os.environ.get("QWENWORK_HOST_HOOK"))


def dws_exec(args: List[str], timeout: int = 30) -> Tuple[bool, Any, str]:
    """
    执行 dws 并解析 JSON。返回 (ok, data, note)：
      ok=True  真实执行成功（data 为解析结果）
      ok=False data=None 且 note 说明原因；宿主环境下为 "pending_host"（须由宿主 Bash 直调）
    注意：Windows 下须用 shutil.which 解析出的完整路径（裸 "dws" 可能命中 .cmd 而无法被 CreateProcess 直接启动）；
    宿主拦截时 dws.cmd 会以 rc=0 打印交接占位符而非真实结果，必须识别为 pending，绝不当作送达。
    """
    if _agent_runtime():
        return False, None, "pending_host"
    import shutil
    exe = shutil.which("dws") or shutil.which("dws.cmd") or shutil.which("dws.exe")
    if not exe:
        return False, None, "dws 不在 PATH（请在用户真实终端运行本命令）"
    try:
        r = subprocess.run([exe] + args, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout)
    except FileNotFoundError:
        return False, None, "dws 不可执行"
    except subprocess.TimeoutExpired:
        return False, None, f"dws 超时 {timeout}s"
    out = (r.stdout or "").strip()
    blob = out + (r.stderr or "")
    if "pending-post-tool-use" in blob or "unsupported shell shape" in blob or "host-side execution" in blob:
        return False, None, "pending_host"
    if r.returncode != 0:
        return False, None, (r.stderr or out or "dws 非零退出")[:300]
    try:
        return True, json.loads(out), ""
    except Exception:
        # 有些 leaf 返回非 JSON 文本，原样带回
        return True, out, ""


# ---------------------------------------------------------------- 短码引擎

def next_alert_code(ledger: List[Dict[str, Any]], now: Optional[datetime] = None) -> str:
    """RB-MMDD-序号，序号按当日已用最大值 +1（台账为唯一计数源，重跑不重号）。"""
    dt = now or datetime.now()
    day = dt.strftime("%m%d")
    prefix = f"RB-{day}-"
    used = [int(str(x.get("单号", ""))[len(prefix):]) for x in ledger
            if str(x.get("单号", "")).startswith(prefix)
            and str(x.get("单号", ""))[len(prefix):].isdigit()]
    return f"{prefix}{(max(used) + 1) if used else 1:02d}"


# ---------------------------------------------------------------- 模板渲染 v2.1

def _extract_amount(detail: str) -> str:
    m = re.search(r"￥([\d,]+(?:\.\d+)?)", detail or "")
    return f"￥{m.group(1)}" if m else "—"


def _extract_overdue_days(detail: str) -> str:
    m = re.search(r"账龄[:：]\s*(\d+)", detail or "")
    return m.group(1) if m else "—"


def _extract_remaining_days(detail: str) -> str:
    m = re.search(r"T-(\d+)", detail or "")
    return m.group(1) if m else "3"


def _extract_date(detail: str) -> str:
    m = re.search(r"(?:到期日|承诺日)[:：]?\s*(\d{4}-\d{2}-\d{2})", detail or "")
    return m.group(1) if m else "—"


def _route_for(rule_id: str) -> Dict[str, Any]:
    try:
        cfg = json.load(open(ROUTES_FILE, encoding="utf-8"))
        return (cfg.get("routes") or {}).get(rule_id, {}) or {}
    except Exception:
        return {}


def render_alert_card(a: Dict[str, Any], code: str) -> str:
    """按 §4.1/4.2 模板渲染（一卡一决策：色标头+单号 → 摘要 → 建议动作+@名单）。"""
    sev = a.get("severity", "red")
    icon = "🟠" if a.get("rule_id") in EVENT_RULES else SEVERITY_ICON.get(sev, "🔴")
    head = f"{icon} {'红灯预警' if sev == 'red' and a.get('rule_id') not in EVENT_RULES else ('事件告警' if a.get('rule_id') in EVENT_RULES else '临期预警')} · {a.get('rule_id')} · {a.get('stage')}/{a.get('node_name')} · 单号 {code}"
    route = _route_for(a.get("rule_id", ""))
    supervisor = " ".join(f"@{n}" for n in (route.get("fixed_cc") or []))
    owner = a.get("owner") or "—"
    participants = NODE_ROLE_FALLBACK.get((a.get("node_id") or "").split("-")[0], "")
    ats = " ".join([f"@{owner}"] + ([supervisor] if supervisor else []) + ([f"@{participants}"] if participants and participants != owner else []))

    if sev == "amber":
        body = (f"**客户**：{a.get('entity')}\n"
                f"**金额**：{_extract_amount(a.get('detail', ''))}\n"
                f"**倒计时**：T-{_extract_remaining_days(a.get('detail', ''))}（承诺日 {_extract_date(a.get('detail', ''))}）\n"
                f"**责任人**：{owner}")
        action = f"▶ 建议动作：{a.get('action_suggestion')}\n▶ 一键待办相关人员：{ats}"
    else:
        body = (f"**客户**：{a.get('entity')}\n"
                f"**金额**：{_extract_amount(a.get('detail', ''))}\n"
                f"**详情**：{a.get('detail')}\n"
                f"**责任人**：{owner}")
        action = (f"▶ 建议动作：{a.get('action_suggestion')}\n"
                  f"▶ 一键待办相关人员：{ats}\n"
                  f"（待办已创建，截止 {route.get('todo_deadline', '今日 18:00 前')}；回复「拉群」拉取相关人员）")
    return f"{head}\n━━━━━━━━━━━━━━━━━━\n{body}\n━━━━━━━━━━━━━━━━━━\n{action}\n—— 千问办公 · 提醒引擎"


def todo_title(a: Dict[str, Any], code: str) -> str:
    return f"【{code}】{a.get('rule_id')} {a.get('entity')} {a.get('node_name')} 风险督办"


# ---------------------------------------------------------------- 真实待办（poll 第②层依赖 taskId）

def resolve_userid(name: str) -> str:
    """姓名 → userId：先查路由配置 contacts（本地），再退 dws aisearch 人员搜索。"""
    if not name:
        return ""
    try:
        cfg = json.load(open(ROUTES_FILE, encoding="utf-8"))
        c = (cfg.get("contacts") or {}).get(name) or {}
        if c.get("userid"):
            return str(c["userid"])
    except Exception:
        pass
    ok, data, _ = dws_exec(["aisearch", "person", "--keyword", name, "--format", "json"])
    if ok and data is not None:
        blob = json.dumps(data, ensure_ascii=False) if not isinstance(data, str) else data
        m = re.search(r'"(?:userId|userid)"\s*:\s*"?([\w-]+)"?', blob)
        if m:
            return m.group(1)
    return ""


def _iso_due(due_text: str) -> str:
    """"今日 18:00 前" → ISO8601（+08:00）；解析失败退回今日 18:00。"""
    m = re.search(r"(\d{1,2}):(\d{2})", due_text or "")
    hh, mm = (int(m.group(1)), int(m.group(2))) if m else (18, 0)
    now = datetime.now()
    return now.strftime(f"%Y-%m-%dT{hh:02d}:{mm:02d}:00+08:00")


def create_real_todo(title: str, assignee: str, due_text: str, comment: str = "") -> Tuple[str, str, str]:
    """
    dws todo +create 建真实待办（poll 第②层的权威完成信号依赖真实 taskId）。
    返回 (mode, task_id, note)：delivered / pending / failed。
    """
    uid = resolve_userid(assignee) or resolve_userid("王芏洋")
    if not uid:
        return "failed", "", f"无法解析执行人 userId：{assignee}"
    args = ["todo", "+create", "--title", title, "--executors", uid,
            "--due", _iso_due(due_text), "--priority", "20", "--format", "json", "--yes"]
    ok, data, note = dws_exec(args, timeout=40)
    if not ok:
        return ("pending" if note == "pending_host" else "failed"), "", note
    task_id = ""
    if isinstance(data, dict):
        blob = json.dumps(data, ensure_ascii=False)
        m = re.search(r'"taskId"\s*:\s*"?(\w+)"?', blob)
        task_id = m.group(1) if m else ""
    return "delivered", task_id, ""


def add_todo_comment(task_id: str, content: str) -> str:
    """待办无描述字段 → 评论补充（§2 实测结论）。"""
    if not task_id:
        return "skipped"
    ok, _, note = dws_exec(["todo", "comment", "add", "--task-id", task_id,
                            "--content", content, "--format", "json", "--yes"])
    return "delivered" if ok else ("pending" if note == "pending_host" else "failed")


# ---------------------------------------------------------------- 流水台账（本地镜像）

def load_ledger() -> List[Dict[str, Any]]:
    try:
        if os.path.exists(LEDGER_FILE):
            data = json.load(open(LEDGER_FILE, encoding="utf-8"))
            if isinstance(data, list):
                return data
    except Exception:
        pass
    return []


def save_ledger(ledger: List[Dict[str, Any]]) -> None:
    os.makedirs(STATE_DIR, exist_ok=True)
    tmp = LEDGER_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(ledger, f, ensure_ascii=False, indent=2)
    os.replace(tmp, LEDGER_FILE)


def upsert_ledger(records: List[Dict[str, Any]]) -> int:
    """按单号幂等合并，返回新增条数。"""
    ledger = load_ledger()
    idx = {r.get("单号"): i for i, r in enumerate(ledger)}
    added = 0
    for r in records:
        key = r.get("单号")
        if key in idx:
            ledger[idx[key]].update(r)
        else:
            ledger.append(r)
            idx[key] = len(ledger) - 1
            added += 1
    save_ledger(ledger)
    return added


def build_flow_record(a: Dict[str, Any], code: str, todo_task_id: str = "",
                      status: str = "待处理", note: str = "") -> Dict[str, Any]:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    route = _route_for(a.get("rule_id", ""))
    return {
        "单号": code, "发送时间": now, "规则": a.get("rule_id", ""),
        "阶段": a.get("stage", ""), "节点": f"{a.get('node_id', '')} {a.get('node_name', '')}".strip(),
        "级别": a.get("severity", ""), "客户": a.get("entity", ""),
        "金额": _extract_amount(a.get("detail", "")), "责任人": a.get("owner", ""),
        "待办taskId": todo_task_id, "待办截止": route.get("todo_deadline", "今日 18:00 前"),
        "状态": status, "进展备注": note, "最近更新": now,
    }


# ---------------------------------------------------------------- AI 表格读写

def flow_table_create(records: List[Dict[str, Any]]) -> Tuple[str, List[Dict[str, Any]]]:
    """
    写提醒流水表。返回 (mode, enriched)：
      delivered → 真实写入，enriched 带 recordId
      pending   → 宿主环境，enriched 为待执行计划（不谎报）
    实测契约：记录体键名为 cells（非 fields）；create 返回 data.newRecordIds。
    """
    payload = json.dumps([{"cells": {k: r.get(k, "") for k in FLOW_FIELDS}} for r in records], ensure_ascii=False)
    ok, data, note = dws_exec(["aitable", "record", "create",
                               "--base-id", FLOW_BASE_ID, "--table-id", FLOW_TABLE_ID,
                               "--records", payload, "--format", "json", "--yes"])
    ids = _extract_record_ids(data) if ok else []
    if not ok and "newRecordIds" not in str(note):
        return ("pending" if note == "pending_host" else "failed"), [{"_note": note} for _ in records]
    if not ok and not ids:
        return "applied_unverified", [{"recordId": ""} for _ in records]
    enriched = []
    for i, r in enumerate(records):
        rr = dict(r)
        rr["recordId"] = ids[i] if i < len(ids) else ""
        enriched.append(rr)
    return "delivered", enriched


def _extract_record_ids(data: Any) -> List[str]:
    ids: List[str] = []
    if isinstance(data, dict):
        for k in ("newRecordIds", "recordIds", "records", "data", "result"):
            v = data.get(k)
            if v is not None:
                ids.extend(_extract_record_ids(v))
                if ids:
                    break
    elif isinstance(data, list):
        for it in data:
            if isinstance(it, str):
                ids.append(it)
            elif isinstance(it, dict):
                rid = it.get("recordId") or it.get("id") or it.get("record_id")
                if rid:
                    ids.append(str(rid))
                else:
                    ids.extend(_extract_record_ids(it))
    return ids


def flow_table_update(single_no: str, record_id: str, fields: Dict[str, Any]) -> str:
    """
    按 recordId 更新状态/备注。实测：服务端写入成功但复合校验可能报 read-back mismatch
    （假阴性），此时如实返回 applied_unverified，不判为失败也不谎报 delivered。
    """
    if not record_id:
        return "no_record_id"
    payload = json.dumps([{"recordId": record_id, "cells": fields}], ensure_ascii=False)
    ok, _, note = dws_exec(["aitable", "+record-update",
                            "--base-id", FLOW_BASE_ID, "--table-id", FLOW_TABLE_ID,
                            "--records", payload, "--format", "json", "--yes"])
    if ok:
        return "delivered"
    if note == "pending_host":
        return "pending"
    if "read-back mismatch" in str(note) or "Successfully updated" in str(note):
        return "applied_unverified"
    return "failed"


# ---------------------------------------------------------------- poll 三层锚定

def _resolve_group_cid(group_name: str, write_cache: bool = True) -> str:
    """群名 → openConversationId（缓存进 watermark，避免每轮搜索）；dry 下只查不写。"""
    wm = _load_watermark()
    cached = (wm.get("group_cids") or {}).get(group_name)
    if cached:
        return cached
    ok, data, _ = dws_exec(["chat", "+chat-search", "--query", group_name, "--format", "json"])
    cid = ""
    if ok and isinstance(data, (dict, list)):
        blob = json.dumps(data, ensure_ascii=False)
        m = re.search(r'"(?:openConversationId|conversationId|id)"\s*:\s*"([^"]+)"', blob)
        cid = m.group(1) if m else ""
    if cid and write_cache:
        wm.setdefault("group_cids", {})[group_name] = cid
        _save_watermark(wm)
    return cid


def _load_watermark() -> Dict[str, Any]:
    try:
        return json.load(open(WATERMARK_FILE, encoding="utf-8"))
    except Exception:
        return {}


def _save_watermark(wm: Dict[str, Any]) -> None:
    os.makedirs(STATE_DIR, exist_ok=True)
    tmp = WATERMARK_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(wm, f, ensure_ascii=False, indent=2)
    os.replace(tmp, WATERMARK_FILE)


def _norm_time(v: str) -> str:
    """统一为 'YYYY-MM-DD HH:MM:SS' 供水位字符串比较；秒/毫秒时间戳同样归一。"""
    v = (v or "").strip()
    if v.isdigit():
        num = int(v)
        if num > 10 ** 12:
            num //= 1000
        try:
            return datetime.fromtimestamp(num).strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            return ""
    m = re.match(r"(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})(?::\d{2})?", v)
    if not m:
        return ""
    return m.group(1) + " " + m.group(2) + ":00"


def _msg_key(msg: Dict[str, Any]) -> str:
    """无 messageId 时用 发言者+正文+时间 合成稳定键，保证水位仍能去重。"""
    if msg.get("id"):
        return str(msg["id"])
    import hashlib
    raw = "%s|%s|%s" % (msg.get("sender", ""), msg.get("text", ""), msg.get("time", ""))
    return "syn-" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def _fetch_group_messages(cid: str, since: str) -> List[Dict[str, Any]]:
    ok, data, _ = dws_exec(["chat", "+chat-messages", "--group", cid, "--format", "json"], timeout=45)
    if not ok or data is None:
        return []
    msgs: List[Dict[str, Any]] = []
    blob = json.dumps(data, ensure_ascii=False) if not isinstance(data, str) else data
    for m in re.finditer(r'\{[^{}]*\}', blob):
        try:
            obj = json.loads(m.group(0))
        except Exception:
            continue
        if isinstance(obj, dict):
            text = obj.get("text") or obj.get("content") or obj.get("msgContent") or ""
            if isinstance(text, dict):
                text = text.get("content", "")
            msgs.append({"id": str(obj.get("messageId") or obj.get("msgId") or obj.get("id") or ""),
                         "sender": str(obj.get("senderName") or obj.get("sender") or obj.get("creatorName") or ""),
                         "text": str(text),
                     "time": _norm_time(str(obj.get("create_time") or obj.get("createTime")
                                          or obj.get("createdTime") or ""))})
    if since:
        msgs = [x for x in msgs if (x.get("time") or "") >= since]
    return msgs


def _todo_is_done(task_id: str) -> Optional[bool]:
    """dws todo task get 查 isDone；查不到返回 None（不猜测）。"""
    if not task_id:
        return None
    ok, data, _ = dws_exec(["todo", "+get", "--task-id", task_id, "--format", "json"])
    if not ok or data is None:
        return None
    blob = json.dumps(data, ensure_ascii=False) if not isinstance(data, str) else data
    m = re.search(r'"(?:isDone|done|finished)"\s*:\s*(true|false)', blob)
    if not m:
        return None
    return m.group(1) == "true"


CODE_RE = re.compile(r"RB-\d{4}-\d{1,3}")


def run_poll(dry_run: bool = False) -> Dict[str, Any]:
    """
    三层锚定回收：②待办 isDone（权威完成）→ ①短码扫描（进展/拉群意图）→ ③软匹配（宁漏不错）。
    """
    ledger = load_ledger()
    open_rows = [r for r in ledger if r.get("状态") != "已完成"]
    result = {"checked": len(open_rows), "done": [], "progress": [], "group_requests": [],
              "pending_confirm": [], "ambiguous": [], "todo_probe": "skipped",
              "table_write": "skipped", "dry_run": dry_run}
    if not open_rows:
        return result

    # ② 待办状态（权威信号）
    done_ids = set()
    probe = "unavailable"
    for r in open_rows:
        tid = r.get("待办taskId", "")
        if not tid:
            continue
        st = _todo_is_done(tid)
        if st is None:
            continue
        probe = "ok"
        if st:
            done_ids.add(r["单号"])
            result["done"].append({"单号": r["单号"], "来源": "待办勾选完成"})
    result["todo_probe"] = probe

    # ①③ 群消息
    wm = _load_watermark()
    seen_msg_ids = set(wm.get("seen_msg_ids") or [])
    groups = sorted({g for route in (_route_for(r.get("规则", "")) for r in open_rows)
                     for g in (route.get("target_groups") or [])})
    messages: List[Dict[str, Any]] = []
    for gname in groups:
        cid = _resolve_group_cid(gname, write_cache=not dry_run)
        if not cid:
            continue
        for msg in _fetch_group_messages(cid, wm.get(f"since_{gname}", "")):
            msg["_group"] = gname
            msg["_key"] = _msg_key(msg)
            if msg["_key"] in seen_msg_ids:
                continue
            messages.append(msg)

    by_code = {r["单号"]: r for r in open_rows}
    for msg in messages:
        text = msg.get("text") or ""
        if not text:
            continue
        m = CODE_RE.search(text)
        target = None
        if m and m.group(0) in by_code:
            target = by_code[m.group(0)]                      # ① 短码命中
        else:
            # ③ 软匹配：以**客户/运单名出现在正文**为准（同事或领导代报同样有效），
            #    多义时用发言者消歧；仍多义则不回填（宁漏不错）。
            cands = [r for r in open_rows
                     if (r.get("客户") and len(r["客户"]) >= 4 and r["客户"][:4] in text)]
            if len(cands) > 1:
                by_sender = [c for c in cands if c.get("责任人") and c["责任人"] == msg.get("sender")]
                if len(by_sender) == 1:
                    cands = by_sender
                else:
                    result["ambiguous"].append({"text": text[:60], "candidates": [c["单号"] for c in cands]})
                    continue
            if len(cands) == 1:
                target = cands[0]
        if not target or target["单号"] in done_ids:
            continue                      # 本轮已判完成的记录不再回填，避免备注污染
        code_hit = bool(m)
        if any(k in text for k in GROUP_KEYWORDS):
            result["group_requests"].append({"单号": target["单号"], "群": msg.get("_group", "")})
            _append_note(ledger, target["单号"], f"收到拉群请求（{msg.get('sender', '')}），拉群动作待宿主执行")
        elif any(k in text for k in DONE_KEYWORDS):
            # §4.5 口径：完成以**待办勾选**为权威。群消息只在两种情况下生效：
            #   a) 该记录无待办可核（如黄灯提醒未建待办）→ 直接判完成并标注来源；
            #   b) 有待办 → 记"完成待确认"，等第②层 isDone 核实，绝不越权置已完成。
            if target.get("待办taskId"):
                result["pending_confirm"].append({"单号": target["单号"], "text": text[:60]})
                _append_note(ledger, target["单号"], f"声称已完成待核（{msg.get('sender', '')}）：{text[:60]}")
            else:
                done_ids.add(target["单号"])
                result["done"].append({"单号": target["单号"], "来源": "群消息完成表述（无待办可核）"})
        else:
            _append_note(ledger, target["单号"], f"进展：{text[:80]}")
            result["progress"].append({"单号": target["单号"], "text": text[:60], "短码命中": code_hit})

    # 状态回填（本地台账 + AI 表格）
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    updates = []
    for r in ledger:
        no = r.get("单号")
        if no in done_ids:
            r["状态"] = "已完成"
            r["最近更新"] = now
            updates.append(r)
        elif (no in {p["单号"] for p in result["progress"]}
              or no in {g["单号"] for g in result["group_requests"]}
              or no in {c["单号"] for c in result["pending_confirm"]}):
            if r.get("状态") == "待处理":
                r["状态"] = "有进展"
            r["最近更新"] = now
            updates.append(r)

    if dry_run:
        result["table_write"] = "dry_run"
    else:
        save_ledger(ledger)
        # 有序追加 + 尾部截断（保新丢旧）；set→list 乱序会丢新键导致重放
        ordered = list(wm.get("seen_msg_ids") or []) + [msg["_key"] for msg in messages]
        wm["seen_msg_ids"] = ordered[-2000:]
        for gname in groups:
            times = [msg.get("time") for msg in messages if msg.get("_group") == gname and msg.get("time")]
            if times:
                wm[f"since_{gname}"] = max([wm.get(f"since_{gname}", "")] + times)
        _save_watermark(wm)
        modes = set()
        recovered = 0
        for r in updates:
            rid = r.get("recordId", "")
            if not rid:
                rid = _recover_record_id(r["单号"])   # 按单号回查补回，避免台账与表格脱钩
                if rid:
                    r["recordId"] = rid
                    recovered += 1
                else:
                    result["record_recover_failed"] = result.get("record_recover_failed", 0) + 1
            modes.add(flow_table_update(r["单号"], rid,
                                        {"状态": r["状态"], "进展备注": r.get("进展备注", ""),
                                         "最近更新": r["最近更新"]}))
        if recovered:
            save_ledger(ledger)                       # 一次性落盘，避免循环内写放大
        result["table_write"] = ",".join(sorted(modes)) if modes else "noop"
    result["updated"] = len(updates)
    return result


def _recover_record_id(code: str) -> str:
    """
    recordId 丢失时按单号回查补回。**必须校验命中行的某一列恰好等于该单号**——
    服务端 --query 为模糊匹配，直接取首条会改错行；零命中或多命中一律放弃（只更新本地台账）。
    """
    ok, data, _ = dws_exec(["aitable", "+record-query", "--base-id", FLOW_BASE_ID,
                            "--table-id", FLOW_TABLE_ID, "--query", code, "--format", "json"])
    if not ok or data is None:
        return ""
    blob = json.dumps(data, ensure_ascii=False) if not isinstance(data, str) else data
    hits = []
    for m in re.finditer(r"\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", blob):
        seg = m.group(0)
        if '"recordId"' not in seg:
            continue
        try:
            obj = json.loads(seg)
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue
        rid = obj.get("recordId") or obj.get("id")
        cells = obj.get("cells") or obj.get("fields") or {}
        vals = [str(v) for v in cells.values()] if isinstance(cells, dict) else []
        if rid and (code in vals or str(cells.get("单号", "")) == code):
            hits.append(str(rid))
    return hits[0] if len(hits) == 1 else ""


def _append_note(ledger: List[Dict[str, Any]], code: str, note: str) -> None:
    ts = datetime.now().strftime("%m-%d %H:%M")
    for r in ledger:
        if r.get("单号") == code:
            old = (r.get("进展备注") or "").strip()
            r["进展备注"] = (old + f"\n{ts} {note}").strip()
            return


# ---------------------------------------------------------------- Windows 任务计划

TASKS = {"dispatch": ("M2-提醒引擎-扫描", "08:30"), "poll": ("M2-提醒引擎-回收", "11:00,17:00")}


def schedule_status() -> List[str]:
    lines = []
    for key, (tn, _) in TASKS.items():
        r = subprocess.run(["schtasks", "/query", "/tn", tn], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        lines.append(f"{tn}: {'已注册' if r.returncode == 0 else '未注册'}")
    return lines


def schedule_install(python_exe: str, repo_dir: str) -> List[str]:
    out = []
    plans = [
        ("M2-提醒引擎-扫描", "/sc daily /st 08:30", f'"{python_exe}" "{os.path.join(repo_dir, "sales_cli.py")}" m2 dispatch'),
        ("M2-提醒引擎-回收", "/sc daily /st 11:00", f'"{python_exe}" "{os.path.join(repo_dir, "sales_cli.py")}" m2 poll'),
        ("M2-提醒引擎-回收", "/sc daily /st 17:00", f'"{python_exe}" "{os.path.join(repo_dir, "sales_cli.py")}" m2 poll'),
    ]
    for i, (tn, when, cmd) in enumerate(plans):
        name = tn if i < 2 else f"{tn}B"
        full = f'/create /f /tn "{name}" /tr "{cmd}" {when}'
        r = subprocess.run(f"schtasks {full}", shell=True, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        out.append(f"{name}: {'OK' if r.returncode == 0 else (r.stderr or r.stdout).strip()[:120]}")
    return out


def schedule_uninstall() -> List[str]:
    out = []
    for name in ["M2-提醒引擎-扫描", "M2-提醒引擎-回收", "M2-提醒引擎-回收B"]:
        r = subprocess.run(["schtasks", "/delete", "/tn", name, "/f"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        out.append(f"{name}: {'已删除' if r.returncode == 0 else '未注册或删除失败'}")
    return out
