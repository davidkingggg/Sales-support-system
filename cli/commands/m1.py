# -*- coding: utf-8 -*-
"""
cli/commands/m1.py — M1 信息自动回填子命令
功能：
1. parse:    从会议纪要/聊天文本中自动抽取责任人、涉及客户、业务动作、对应标准节点与置信度，
             并登记入待确认台账（data/backfill_pending.json，内容寻址 ID，重复解析幂等）。
2. pending:  列出待确认抽取项（来源/置信度/要素摘要）。
3. confirm:  确认入账（--field 支持修正后入账）；写独立追加式流水 data/backfill_records.json
             （每行一条 JSON），不改 CRM Mock 底表；重复 confirm 同一 id 幂等跳过。
4. sync:     将高置信度要素自动推入台账与企业 CRM 审计流水中。
"""
import os
import re
import sys
import json
import hashlib
import getpass
from datetime import datetime
from typing import List, Dict, Any
from ports import get_port
from cli.ui import print_header, print_table, print_json, print_success, print_info, print_warning, c, Colors

def extract_action_items(raw_text: str) -> List[Dict[str, Any]]:
    """
    智能结构化解析销售晨会纪要与群聊
    对齐《标准阶段与节点字典》的 15 节点体系
    """
    items = []
    lines = raw_text.splitlines()

    # 正则提取：序号. 人名：事项
    pattern = re.compile(r'^\s*(?:\d+[\.、\s]+)?([\u4e00-\u9fa5]{2,4})[：:]\s*(.+)$')

    for line in lines:
        line_clean = line.strip().strip('"').strip("'")
        match = pattern.match(line_clean)
        if match:
            person = match.group(1).strip()
            content = match.group(2).strip()

            # 按分号拆解单个人的多项任务
            sub_tasks = [t.strip() for t in re.split(r'[；;。]', content) if t.strip()]
            for task in sub_tasks:
                node_id = "SAL-01"
                node_name = "日常业务跟进"
                urgency = "普通"
                customer_guess = "内部业务"

                # 规则推导节点分类
                if any(w in task for w in ["款项", "付款", "对账", "回款"]):
                    node_id = "POST-01"
                    node_name = "回款跟进"
                    urgency = "高"
                elif any(w in task for w in ["异常", "无法融化", "客诉", "破损", "超标"]):
                    node_id = "POST-02"
                    node_name = "客诉异常处置"
                    urgency = "紧急红灯"
                elif any(w in task for w in ["送货", "送完", "到货", "提货", "找车", "发货", "箱子", "车"]):
                    node_id = "SAL-04"
                    node_name = "在途/发运/交付"
                    urgency = "高" if "今日" in task or "前" in task else "中"
                elif any(w in task for w in ["报价", "价格", "单子"]):
                    node_id = "PRE-04"
                    node_name = "报价谈判"
                    urgency = "中"
                elif any(w in task for w in ["合同", "定掉", "盖章"]):
                    node_id = "PRE-06"
                    node_name = "合同签订"
                    urgency = "中"

                # 客户识别
                for cust in ["大全", "中铝", "恒业成", "包头", "陕投", "嘉兴", "新特", "天山", "西部硅石", "鲁西", "世培", "苏州世培", "宏柏"]:
                    if cust in task:
                        customer_guess = cust
                        break

                items.append({
                    "owner": person,
                    "customer": customer_guess,
                    "task": task,
                    "node_id": node_id,
                    "node_name": node_name,
                    "urgency": urgency,
                    "confidence": 0.95 if urgency != "普通" else 0.88
                })
    return items


def extract_action_items_llm_first(raw_text: str) -> tuple[List[Dict[str, Any]], str]:
    """
    优先使用本地通义千问大模型进行 15 节点与责任人抽取；若内网离线/超时则无缝回退至正则规则
    返回: (items, engine_name)
    """
    try:
        from ports import get_port
        llm = get_port("llm")
        if not llm.is_mock():
            tasks = llm.extract_tasks_from_memo(raw_text)
            if isinstance(tasks, list) and len(tasks) > 0:
                norm_items = []
                for t in tasks:
                    if not isinstance(t, dict):
                        continue
                    norm_items.append({
                        "owner": t.get("owner", "未指定"),
                        "customer": t.get("customer", "内部业务"),
                        "task": t.get("task", ""),
                        "node_id": t.get("node_id", "SAL-01"),
                        "node_name": t.get("node_name", "业务跟进"),
                        "urgency": t.get("urgency", "普通"),
                        "confidence": float(t.get("confidence", 0.95))
                    })
                if norm_items:
                    return norm_items, "Qwen3.8-27B (本地大模型)"
    except Exception:
        pass

    return extract_action_items(raw_text), "规则引擎 (正则兜底)"


# ---------- 待确认台账 与 追加式确认流水（确认闭环基础设施） ----------

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(BASE_DIR, "data")
PENDING_FILE = os.path.join(DATA_DIR, "backfill_pending.json")
RECORDS_FILE = os.path.join(DATA_DIR, "backfill_records.json")
AUTO_WRITE_LINE = 0.90
CONFIRM_EDITABLE_FIELDS = ("owner", "customer", "task", "node_id", "node_name", "urgency")


def make_item_id(item: Dict[str, Any]) -> str:
    """内容寻址 ID：同内容重复 parse 不产生新条目（幂等基础）"""
    raw = "|".join([str(item.get(k, "")) for k in ("owner", "customer", "task")])
    return "BD-" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:8].upper()


def _load_json_dict(path: str) -> Dict[str, Any]:
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, OSError):
        # 告警走 stderr：--json 模式下 stdout 必须保持纯 JSON（机器消费契约）
        sys.stderr.write(f"[WARN] 数据文件损坏或不可读，按空处理: {path}\n")
        return {}


def _save_json_dict(path: str, data: Dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _confirmed_ids() -> set:
    """从追加式流水（JSONL，每行一条）读取已入账 ID 集合"""
    ids = set()
    if not os.path.exists(RECORDS_FILE):
        return ids
    with open(RECORDS_FILE, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if rec.get("id"):
                ids.add(rec["id"])
    return ids


def _append_record(record: Dict[str, Any]) -> None:
    """追加式写入：只 append，永不重写既有流水"""
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(RECORDS_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def stage_items(items: List[Dict[str, Any]], source_label: str):
    """parse 结果登记入待确认台账，返回 (本次新增数, 累计待确认数)"""
    store = _load_json_dict(PENDING_FILE)
    now = datetime.now().isoformat(timespec="seconds")
    new_count = 0
    for it in items:
        iid = make_item_id(it)
        if iid in store:
            continue
        entry = dict(it)
        entry.update({"id": iid, "source": source_label, "status": "pending", "staged_at": now})
        store[iid] = entry
        new_count += 1
    if new_count:
        _save_json_dict(PENDING_FILE, store)
    pending_total = sum(1 for v in store.values() if v.get("status") == "pending")
    return new_count, pending_total


def handle_m1_command(args):
    action = getattr(args, "m1_action", "parse")

    if action == "parse":
        raw_text = ""
        file_path = getattr(args, "file", None)
        text_arg = getattr(args, "text", None)

        if file_path:
            if not os.path.exists(file_path):
                print_warning(f"文件不存在: {file_path}")
                sys.exit(1)
            with open(file_path, "r", encoding="utf-8") as f:
                raw_text = f.read()
        elif text_arg:
            raw_text = text_arg
        else:
            # 默认演示解析 9.4晨会待办.md
            default_path = os.path.join("日报优化", "9.4晨会待办.md")
            if os.path.exists(default_path):
                print_info(f"未指定输入，默认解析演示文件: {default_path}")
                with open(default_path, "r", encoding="utf-8") as f:
                    raw_text = f.read()
            else:
                print_warning("请通过 --file 或 --text 提供输入内容")
                return

        items, engine_used = extract_action_items_llm_first(raw_text)
        source_label = file_path if file_path else ("text-input" if text_arg else default_path)
        staged_new, pending_total = stage_items(items, source_label)

        if getattr(args, "json", False):
            print_json({"engine": engine_used, "extracted_count": len(items), "staged_new": staged_new,
                        "pending_total": pending_total, "items": items})
            return

        print_header(f"智能录入 · 结构化要素抽取结果 [{engine_used}]", f"共从文本中自动析出 {len(items)} 条责任人行动项")
        headers = ["责任人", "关联实体/客户", "标准阶段节点", "优先级", "置信度", "待办具体内容"]
        rows = []
        for it in items:
            urg_color = Colors.RED if "红灯" in it["urgency"] else (Colors.YELLOW if it["urgency"] == "高" else Colors.WHITE)
            rows.append([
                c(it["owner"], Colors.BOLD),
                it["customer"],
                f"{it['node_id']} ({it['node_name']})",
                c(it["urgency"], urg_color),
                f"{int(it['confidence']*100)}%",
                it["task"]
            ])
        print_table(headers, rows)
        print_info(f"本次新入待确认台账 {staged_new} 条（累计待确认 {pending_total} 条）。")
        print_info("提示: 'm1 pending' 查看待确认清单，'m1 confirm --id <ID>' 确认入账；'m1 sync' 可将高置信要素直写台账与 CRM。")

    elif action == "sync":
        # 执行回填
        file_path = getattr(args, "file", None) or os.path.join("日报优化", "9.4晨会待办.md")
        if not os.path.exists(file_path):
            print_warning(f"文件不存在: {file_path}")
            return
        with open(file_path, "r", encoding="utf-8") as f:
            raw_text = f.read()

        items, engine_used = extract_action_items_llm_first(raw_text)
        crm = get_port("crm")
        ding = get_port("dingtalk")

        print_header("智能录入 · 自动回填至台账与 CRM", f"准备回填 {len(items)} 条记录")

        synced_count = 0
        for it in items:
            if it["confidence"] >= 0.90:
                # 高置信度直写
                crm.sync_back(
                    entity_type="商机待办",
                    entity_id=it["customer"],
                    field="action_item",
                    value=it["task"],
                    audit_user=f"AI抽取-责任人({it['owner']})"
                )
                ding.write_base_record("销售任务台账", it)
                synced_count += 1

        print_success(f"自动回填流水执行完成！")
        print_info(f"已回填高置信记录: {synced_count} 条至企业 CRM 审计表与钉钉多维表格")

    elif action == "pending":
        _handle_pending(args)

    elif action == "confirm":
        _handle_confirm(args)


def _handle_pending(args):
    """列出待确认抽取项（来源/置信度/要素摘要）"""
    store = _load_json_dict(PENDING_FILE)
    pend = sorted((v for v in store.values() if v.get("status") == "pending"),
                  key=lambda x: (x.get("staged_at", ""), x.get("id", "")))
    if getattr(args, "json", False):
        print_json({"count": len(pend), "auto_write_line": AUTO_WRITE_LINE, "items": pend})
        return

    print_header("智能录入 · 待确认清单", f"共 {len(pend)} 项待确认（台账文件: data/backfill_pending.json）")
    if not pend:
        print_info("暂无待确认项。可先执行: python sales_cli.py m1 parse --file <纪要文件>")
        return
    headers = ["ID", "来源", "责任人", "关联客户", "标准节点", "优先级", "置信度", "要素摘要"]
    rows = []
    for it in pend:
        pct = int(it.get("confidence", 0) * 100)
        conf_text = c(f"{pct}%", Colors.GREEN if pct >= int(AUTO_WRITE_LINE * 100) else Colors.YELLOW)
        task = str(it.get("task", ""))
        summary = task if len(task) <= 26 else task[:25] + "…"
        rows.append([c(it["id"], Colors.BOLD), it.get("source", ""), it.get("owner", ""),
                     it.get("customer", ""), f"{it.get('node_id')}·{it.get('node_name')}",
                     it.get("urgency", ""), conf_text, summary])
    print_table(headers, rows)
    print_info("确认入账: m1 confirm --id <ID>；修正后入账: 追加 --field 列=新值（可多次）")


def _resolve_confirm_id(raw_id: str, store: Dict[str, Any]):
    """支持完整 ID（BD-XXXXXXXX）、去前缀写法与后 8 位唯一后缀"""
    for cand in (raw_id, "BD-" + raw_id):
        if cand in store:
            return cand
    if len(raw_id) == 8:
        matches = [k for k in store if k.endswith("-" + raw_id)]
        if len(matches) == 1:
            return matches[0]
    return None


def _handle_confirm(args):
    """确认入账：写独立追加式流水，不改 CRM Mock 底表；重复 confirm 幂等跳过"""
    raw_id = args.id.strip().upper()
    store = _load_json_dict(PENDING_FILE)
    iid = _resolve_confirm_id(raw_id, store)

    if iid is None:
        # 台账中找不到时再对流水直查，识别"已确认"的重复提交
        for cand in (raw_id, "BD-" + raw_id):
            if cand in _confirmed_ids():
                print_info(f"{cand} 已确认入账，重复 confirm 幂等跳过（不产生重复流水）")
                return
        print_warning(f"未找到待确认项: {args.id}（先用 m1 pending 查看清单）")
        sys.exit(1)

    item = store[iid]
    if item.get("status") == "confirmed" or iid in _confirmed_ids():
        print_info(f"{iid} 已确认入账，重复 confirm 幂等跳过（不产生重复流水）")
        return

    overrides = {}
    for kv in (args.field or []):
        if "=" not in kv:
            print_warning(f"--field 需为 列=新值 形式: {kv}")
            sys.exit(1)
        k, v = kv.split("=", 1)
        k = k.strip()
        if k not in CONFIRM_EDITABLE_FIELDS:
            print_warning(f"不可修正字段: {k}（可修正: {'、'.join(CONFIRM_EDITABLE_FIELDS)}）")
            sys.exit(1)
        overrides[k] = v.strip()

    fields = {key: item.get(key) for key in CONFIRM_EDITABLE_FIELDS + ("confidence",)}
    fields.update(overrides)
    action = "modify" if overrides else "confirm"
    operator = (args.operator or "").strip() or getpass.getuser()
    now = datetime.now().isoformat(timespec="seconds")
    record = {"id": iid, "time": now, "source": item.get("source", ""),
              "confidence": item.get("confidence"), "fields": fields,
              "action": action, "operator": operator}

    _append_record(record)
    item["status"] = "confirmed"
    item["confirmed_at"] = now
    item["operator"] = operator
    if overrides:
        item["corrections"] = overrides
    _save_json_dict(PENDING_FILE, store)

    if getattr(args, "json", False):
        print_json({"ok": True, "recorded": True, "action": action, "record": record})
        return
    print_success(f"{iid} 已{'修正后' if overrides else ''}确认入账（action={action} · operator={operator}）")
    for k, v in overrides.items():
        print_info(f"  修正 {k}: {item.get(k, '')} → {v}")
    print_info("流水已追加至 data/backfill_records.json（独立追加式存储，不改 CRM 底表）")
