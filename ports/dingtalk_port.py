# -*- coding: utf-8 -*-
"""
dingtalk_port.py — 钉钉 dws 端口适配器（live 分支）
对齐总体方案 + 《集成层-端口与CLI-交接备忘》§4：
1. 钉钉是系统唯一交互入口。
2. 当前阶段真实环境通过 dws 个人连接器落地：
   待办 `dws todo task create`、单聊 `dws chat message send`、AI 表格 `dws aitable record upsert`。
3. 双运行环境：
   - 用户真实终端：dws 在 PATH，端口直接 subprocess 执行并回传真实 taskId（delivered=True）。
   - 千问办公宿主（本 Agent）：dws 须由 Bash 直调、子进程取不到 → 端口不谎报成功，
     而是返回 pending_dws 结构化下发计划，交上层（千问办公）按 Bash 直调执行。
4. 责任人中文姓名先经 `dws aisearch person --dimension name` 解析成 userId
   （本地缓存 data/port_state/dingtalk_userid_cache.json，避免重复查询）。
5. 二期接入企业自建机器人与互动卡片。
"""
import os
import time
import json
import shlex
import shutil
import subprocess
import hmac
import hashlib
import base64
import urllib.request
import urllib.parse
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from ports.base import BaseConnector, PortResponse


ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE_DIR = os.path.join(ROOT_DIR, "data", "port_state")
USERID_CACHE_FILE = os.path.join(STATE_DIR, "dingtalk_userid_cache.json")
ROUTES_CONFIG_FILE = os.path.join(STATE_DIR, "dingtalk_routes.json")
DWS_TIMEOUT = 25

def load_routes_config() -> Dict[str, Any]:
    """读取多群聊与消息路由配置"""
    if os.path.exists(ROUTES_CONFIG_FILE):
        try:
            with open(ROUTES_CONFIG_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"groups": {}, "contacts": {}, "routes": {}}

def save_routes_config(cfg: Dict[str, Any]):
    """持久化多群聊与消息路由配置"""
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(ROUTES_CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)



def _agent_runtime() -> bool:
    """是否运行在千问办公宿主环境（dws 需 Bash 直调、python 子进程不可用）。"""
    return bool(os.environ.get("QWENWORK_AGENT")
                or os.environ.get("QODER_AGENT")
                or os.environ.get("QWENWORK_HOST_HOOK"))


def _q(x: Any) -> str:
    """为展示用的 shell 安全引用（pending_dws 计划里回显完整命令）。"""
    return shlex.quote(str(x))


class DingTalkConnector(BaseConnector):
    def __init__(self, config: Dict[str, Any]):
        super().__init__("钉钉 MCP 与开放能力", config)
        self.corp_id = config.get("corp_id", "")
        self.app_key = config.get("app_key", "")
        self.outbox_logs: List[Dict[str, Any]] = []
        self._userid_cache = self._load_userid_cache()

    # ---------------- 健康检查 ----------------
    def health_check(self) -> PortResponse:
        start_t = time.time()
        if self.is_mock():
            elapsed = (time.time() - start_t) * 1000 + 0.8
            return PortResponse(
                success=True,
                data={
                    "status": self.status,
                    "target": self.name,
                    "mcp_endpoint": self.config.get("mcp_endpoint"),
                    "supported_actions": ["单聊消息(chat message send)", "一键待办(todo task create)",
                                          "DING(降级单聊)", "AI表格沉淀(aitable record upsert)"],
                    "note": "Mock 发件箱就绪（所有动作自动捕获并留痕）",
                },
                mode="mock", latency_ms=elapsed,
            )
        # live：优先探测是否配置了官方群机器人 Webhook
        webhook_url = self.config.get("webhook_url", "")
        if webhook_url and "PRESET_ROBOT_TOKEN" not in webhook_url:
            elapsed = (time.time() - start_t) * 1000
            return PortResponse(
                success=True, mode="live", latency_ms=elapsed,
                data={"status": "已接通(群机器人Webhook)", "target": self.name,
                      "info": "钉钉群机器人通道已就绪，已配置加签密钥，支持实时下发卡片与提醒"},
            )

        # 其次探测 dws 是否可用
        dws_bin = shutil.which("dws")
        elapsed = (time.time() - start_t) * 1000
        if _agent_runtime():
            return PortResponse(
                success=True, mode="live", latency_ms=elapsed,
                data={"status": "已接通(千问办公直调)", "target": self.name,
                      "info": "运行于千问办公宿主，live 动作为端口出计划 + 千问办公 Bash 直调 dws"},
            )
        if dws_bin:
            return PortResponse(
                success=True, mode="live", latency_ms=elapsed,
                data={"status": "已接通(dws)", "target": self.name, "dws_path": dws_bin,
                      "info": "dws 个人连接器就绪，端口可直接下发待办与单聊"},
            )
        return PortResponse(
            success=False, mode="live", latency_ms=elapsed,
            error="未检测到 dws 命令或有效的 Webhook。请检查 webhook_url 或切换到 mock 模式。",
        )

    def _send_to_specific_webhook(self, webhook_url: str, secret: str, title: str, markdown: str,
                                  at_users: Optional[List[str]] = None,
                                  is_at_all: bool = False,
                                  contacts: Optional[Dict[str, Any]] = None) -> Optional[PortResponse]:
        if not webhook_url or "PRESET_ROBOT_TOKEN" in webhook_url:
            return None
        if self.is_mock() or "YOUR_DINGTALK" in webhook_url or "PRESET" in webhook_url:
            return PortResponse(
                success=True, mode="mock",
                data={"delivered": True, "kind": "webhook_mock", "detail": "[Mock] 钉钉群机器人发送仿真成功", "at_users": at_users}
            )
        try:
            final_url = webhook_url
            if secret:
                timestamp = str(round(time.time() * 1000))
                secret_enc = secret.encode("utf-8")
                string_to_sign = f"{timestamp}\n{secret}"
                hmac_code = hmac.new(secret_enc, string_to_sign.encode("utf-8"), digestmod=hashlib.sha256).digest()
                sign = urllib.parse.quote_plus(base64.b64encode(hmac_code))
                final_url = f"{webhook_url}&timestamp={timestamp}&sign={sign}"

            # 解析待 @ 的人员信息 (支持姓名映射、手机号、钉钉 userId)
            contacts_map = contacts if contacts is not None else self.config.get("contacts", {})
            at_mobiles = []
            at_user_ids = []
            at_tags = []

            if is_at_all:
                at_tags.append("@所有人")

            for u in (at_users or []):
                if not u:
                    continue
                u_str = str(u).strip()
                # 兼容 contacts 格式: 可以是字符串或字典 {"mobile": "...", "userid": "..."}
                c_item = contacts_map.get(u_str)
                mobile_val = ""
                userid_val = ""
                if isinstance(c_item, dict):
                    mobile_val = c_item.get("mobile", "")
                    userid_val = c_item.get("userid", "")
                elif isinstance(c_item, str):
                    if len(c_item) == 11 and c_item.isdigit() and c_item.startswith("1"):
                        mobile_val = c_item
                    else:
                        userid_val = c_item

                if not mobile_val and not userid_val:
                    # 查本地 cache
                    cached = self._userid_cache.get(u_str, "")
                    if len(cached) == 11 and cached.isdigit() and cached.startswith("1"):
                        mobile_val = cached
                    elif cached:
                        userid_val = cached
                    else:
                        # 直认原值
                        if len(u_str) == 11 and u_str.isdigit() and u_str.startswith("1"):
                            mobile_val = u_str
                        elif u_str.isdigit():
                            userid_val = u_str

                if mobile_val:
                    at_mobiles.append(mobile_val)
                    at_tags.append(f"@{mobile_val}")
                elif userid_val:
                    at_user_ids.append(userid_val)
                    at_tags.append(f"@{userid_val}")

            final_markdown = markdown
            if at_tags:
                unique_tags = " ".join(dict.fromkeys(at_tags))
                final_markdown = f"{markdown}\n\n> 🎯 **待办跟进**: {unique_tags}"

            payload = {
                "msgtype": "markdown",
                "markdown": {
                    "title": title,
                    "text": final_markdown
                },
                "at": {
                    "atMobiles": list(set(at_mobiles)),
                    "atUserIds": list(set(at_user_ids)),
                    "isAtAll": bool(is_at_all)
                }
            }
            req = urllib.request.Request(
                final_url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"}
            )
            with urllib.request.urlopen(req, timeout=8) as resp:
                resp_data = json.loads(resp.read().decode("utf-8"))
                if resp_data.get("errcode") == 0:
                    return PortResponse(
                        success=True, mode="live",
                        data={"delivered": True, "kind": "webhook", "detail": "钉钉群机器人发送成功", "at_mobiles": at_mobiles, "at_user_ids": at_user_ids}
                    )
                else:
                    return PortResponse(
                        success=False, mode="live",
                        error=f"钉钉返回错误: {resp_data.get('errmsg')} (errcode={resp_data.get('errcode')})"
                    )
        except Exception as e:
            return PortResponse(success=False, mode="live", error=f"钉钉 Webhook 异常: {e}")

    def _send_via_webhook(self, title: str, markdown: str,
                          at_users: Optional[List[str]] = None,
                          is_at_all: bool = False) -> Optional[PortResponse]:
        """默认向当前主端口配置的 Webhook 发送"""
        webhook_url = self.config.get("webhook_url", "")
        secret = self.config.get("secret", "")
        return self._send_to_specific_webhook(
            webhook_url=webhook_url,
            secret=secret,
            title=title,
            markdown=markdown,
            at_users=at_users,
            is_at_all=is_at_all,
            contacts=self.config.get("contacts")
        )

    def dispatch_routed_event(self, event_type: str, title: str, markdown: str,
                              owner: Optional[str] = None,
                              actions: Optional[List[Dict[str, str]]] = None) -> List[PortResponse]:
        """
        根据 dingtalk_routes.json 中的路由矩阵，将事件精准分发到指定的多个目标群聊，并 @ 对应人员
        """
        cfg = load_routes_config()
        routes = cfg.get("routes", {})
        groups = cfg.get("groups", {})
        contacts = cfg.get("contacts", {})

        route_rule = routes.get(event_type, {})
        target_group_ids = route_rule.get("target_groups", [])
        if not target_group_ids:
            target_group_ids = ["default_sales"]

        dynamic_owner = route_rule.get("dynamic_owner", True)
        fixed_cc = route_rule.get("fixed_cc", [])
        is_at_all = route_rule.get("is_at_all", False)

        # 组装待 @ 的人员集合
        target_users = []
        if dynamic_owner and owner:
            target_users.append(owner)
        for cc_user in fixed_cc:
            if cc_user and cc_user not in target_users:
                target_users.append(cc_user)

        responses = []
        for gid in target_group_ids:
            grp = groups.get(gid)
            if not grp:
                continue
            wh_url = grp.get("webhook_url", "")
            sec = grp.get("secret", "")
            if not wh_url:
                continue

            resp = self._send_to_specific_webhook(
                webhook_url=wh_url,
                secret=sec,
                title=title,
                markdown=markdown,
                at_users=target_users,
                is_at_all=is_at_all,
                contacts=contacts
            )
            if resp:
                responses.append(resp)

        if not responses:
            # 回落到默认端口发送
            responses.append(self.send_interactive_card(title, markdown, actions or [], target_users))

        return responses

    def dispatch_routed_todo(self, event_type: str, title: str, assignee: str,
                             due_time: str, comment: str = "", priority: int = 20) -> List[PortResponse]:
        """
        根据路由配置，向对应群聊与责任人分发专属【待办督办】卡片并精准 @ 执行人与抄送人
        """
        cfg = load_routes_config()
        routes = cfg.get("routes", {})
        groups = cfg.get("groups", {})
        contacts = cfg.get("contacts", {})

        route_rule = routes.get(event_type, {})
        target_group_ids = route_rule.get("target_groups", [])
        if not target_group_ids:
            target_group_ids = ["default_sales"]

        fixed_cc = route_rule.get("fixed_cc", [])

        # 组装待 @ 的人员集合
        target_users = [assignee] if assignee else []
        for cc_user in fixed_cc:
            if cc_user and cc_user not in target_users:
                target_users.append(cc_user)

        pri_badge = "🔴 紧急督办 (P1)" if priority >= 20 else "🟡 标准任务 (P2)"
        todo_md = (
            f"### 📌 【待办督办任务】{title}\n\n"
            f"- **🎯 责任执行人**: {assignee}\n"
            f"- **⏰ 截止时限**: {due_time}\n"
            f"- **⚡ 督办优先级**: {pri_badge}\n"
            f"- **📝 任务说明**: {comment or '暂无额外说明'}\n"
            f"- **💡 建议动作**: 请业务员登录 CRM/ERP 尽快处置，完成请在群内回复或打卡闭环。"
        )

        responses = []
        for gid in target_group_ids:
            grp = groups.get(gid)
            if not grp:
                continue
            wh_url = grp.get("webhook_url", "")
            sec = grp.get("secret", "")
            if not wh_url:
                continue

            resp = self._send_to_specific_webhook(
                webhook_url=wh_url,
                secret=sec,
                title=f"【待办督办】{title}",
                markdown=todo_md,
                at_users=target_users,
                contacts=contacts
            )
            if resp:
                responses.append(resp)

        if not responses:
            # 回退到单任务创建
            responses.append(self.create_todo_task(
                assignee=assignee, title=title, due_time=due_time,
                priority=priority, comment=comment
            ))

        return responses




    # ---------------- 基础设施 ----------------
    @staticmethod
    def _load_userid_cache() -> Dict[str, str]:
        try:
            with open(USERID_CACHE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    @staticmethod
    def _save_userid_cache(cache: Dict[str, str]):
        try:
            os.makedirs(STATE_DIR, exist_ok=True)
            with open(USERID_CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(cache, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _run_dws(self, argv: List[str]) -> Optional[Dict[str, Any]]:
        """真实终端里执行 dws 并解析 JSON；不可用/异常返回 None（触发降级为计划）。"""
        if _agent_runtime() or not shutil.which("dws"):
            return None
        try:
            proc = subprocess.run(argv, check=True, capture_output=True, text=True, timeout=DWS_TIMEOUT)
        except Exception:
            return None
        out = (proc.stdout or "").strip()
        if not out:
            return {"_empty": True}          # 成功但无回体（如 chat message send）
        try:
            return json.loads(out)
        except Exception:
            return {"_raw": out}

    def _resolve_userid(self, name: str) -> Optional[str]:
        name = (name or "").strip()
        if not name:
            return None
        if name in self._userid_cache:
            return self._userid_cache[name]
        if name.isdigit():
            return name
        parsed = self._run_dws(["dws", "aisearch", "person", "--query", name,
                                "--dimension", "name", "--format", "json"])
        if parsed:
            for r in parsed.get("result", []) or []:
                uid = r.get("userId")
                if uid:
                    self._userid_cache[name] = uid
                    self._save_userid_cache(self._userid_cache)
                    return uid
        return None

    @staticmethod
    def _iso_due(due: Optional[str]) -> str:
        """把自由文本截止时间规整为 ISO(+08:00)；无法识别时默认当天 18:00。"""
        if due and "T" in due and ("+" in due or due.strip().endswith("Z")):
            return due.strip()
        now = datetime.utcnow() + timedelta(hours=8)
        return now.replace(hour=18, minute=0, second=0, microsecond=0).strftime("%Y-%m-%dT18:00:00+08:00")

    def _deliver_or_plan(self, argv_list: List[List[str]], kind: str) -> PortResponse:
        """先尝试真实执行 dws；任一子进程不可用则整体回落为 pending_dws 计划，绝不谎报已下发。"""
        def plan(reason: str) -> PortResponse:
            return PortResponse(
                success=True, mode="live",
                data={"delivered": False, "deferred": reason, "kind": kind,
                      "pending_dws": [" ".join(_q(t) for t in a) for a in argv_list],
                      "note": "dws 未在本环境实际执行（千问办公宿主需 Bash 直调）；已生成待执行命令计划，交上层落地"},
            )

        if _agent_runtime():
            return plan("agent-runtime")

        task_ids, errors, hard_fail = [], [], False
        for argv in argv_list:
            res = self._run_dws(argv)
            if res is None:            # 子进程不可用/抛错 → 无法真实执行
                hard_fail = True
                break
            if res.get("_empty") or res.get("_raw"):
                continue               # 成功但无回体（如 chat message send）
            if res.get("success"):
                tid = (res.get("result") or {}).get("taskId")
                if tid:
                    task_ids.append(tid)
            else:
                errors.append(res.get("errorMsg") or "dws 返回失败")
        if hard_fail:
            return plan("dws-subprocess-unavailable")
        return PortResponse(
            success=bool(argv_list) and not errors, mode="live",
            data={"delivered": True, "kind": kind, "task_ids": task_ids, "errors": errors},
        )


    # ---------------- 动作方法 ----------------
    def create_todo_task(self, assignee: str, title: str, due_time: str,
                         priority: int = 20, comment: str = "") -> PortResponse:
        payload = {"type": "todo", "assignee": assignee, "title": title,
                   "due_time": due_time, "priority": priority, "comment": comment,
                   "created_at": time.strftime("%Y-%m-%d %H:%M:%S")}
        self.outbox_logs.append(payload)
        if self.is_mock():
            return PortResponse(success=True, mode="mock",
                                data={"task_id": f"todo_{int(time.time()*1000)}",
                                      "assignee": assignee, "title": title,
                                      "due_time": due_time, "status": "created_mock"})

        # 若配置了官方群机器人 Webhook，优先通过 Webhook 广播待办督办卡片
        if self.config.get("webhook_url") and "PRESET_ROBOT_TOKEN" not in self.config.get("webhook_url", ""):
            todo_md = f"### 📌 【待办督办】{title}\n\n• **执行人**: {assignee}\n• **截止时间**: {due_time}\n• **详情备注**: {comment}"
            wb_res = self._send_via_webhook(f"【待办】{title}", todo_md, at_users=[assignee])
            if wb_res and wb_res.success:
                return wb_res

        uid = self._resolve_userid(assignee)
        argv = ["dws", "todo", "task", "create", "--title", title,
                "--executors", uid or f"<待解析:{assignee}>",
                "--priority", str(priority), "--due", self._iso_due(due_time),
                "--format", "json"]
        return self._deliver_or_plan([argv], "todo")


    def send_interactive_card(self, title: str, markdown: str,
                              actions: List[Dict[str, str]], target_users: List[str]) -> PortResponse:
        # 现阶段无自建机器人/互动卡片通道，降级为单聊文本（标题+正文）；二期再接 /interactivecard
        payload = {"type": "interactive_card", "title": title, "markdown": markdown,
                   "actions": actions, "target_users": target_users,
                   "sent_at": time.strftime("%Y-%m-%d %H:%M:%S")}
        self.outbox_logs.append(payload)
        if self.is_mock():
            return PortResponse(success=True, mode="mock",
                                data={"card_instance_id": f"card_{int(time.time()*1000)}",
                                      "status": "delivered_mock", "recipients": target_users,
                                      "summary": title})

        # 若配置了官方群机器人 Webhook，优先通过 Webhook 发送 Markdown 卡片并 @ 责任人
        if self.config.get("webhook_url") and "PRESET_ROBOT_TOKEN" not in self.config.get("webhook_url", ""):
            users_str = ", ".join(target_users) if target_users else "相关业务人员"
            card_md = f"### 🔔 {title}\n\n{markdown}\n\n> 🎯 **责任人**: {users_str}"
            wb_res = self._send_via_webhook(title, card_md, at_users=target_users)
            if wb_res and wb_res.success:
                return wb_res


        body = f"【{title}】\n{markdown}"
        argv_list = []
        for u in target_users:
            uid = self._resolve_userid(u)
            argv_list.append(["dws", "chat", "message", "send",
                              "--user", uid or f"<待解析:{u}>",
                              "--content", body, "--format", "json"])
        return self._deliver_or_plan(argv_list, "card->chat")


    def send_ding(self, target_users: List[str], text: str) -> PortResponse:
        # robotList 为空、无 robot-code，暂无法发真 DING；降级为单聊，并标注二期接 DING
        payload = {"type": "DING", "target_users": target_users, "text": text,
                   "sent_at": time.strftime("%Y-%m-%d %H:%M:%S")}
        self.outbox_logs.append(payload)
        if self.is_mock():
            return PortResponse(success=True, mode="mock",
                                data={"ding_status": "sent_mock", "targets": target_users, "text": text})
        return self.send_interactive_card("DING督办", text, [], target_users)

    def write_base_record(self, table_name: str, record_data: Dict[str, Any]) -> PortResponse:
        if self.is_mock():
            return PortResponse(success=True, mode="mock",
                                data={"table": table_name, "record_id": f"rec_{int(time.time()*1000)}",
                                      "fields": record_data})
        # AI 表格写入需 baseId/tableId（ports_config 未配）→ 落盘记录 + 返回待执行计划，不谎报
        os.makedirs(STATE_DIR, exist_ok=True)
        fname = f"aitable_{table_name}_{int(time.time()*1000)}.json"
        fpath = os.path.join(STATE_DIR, fname)
        try:
            with open(fpath, "w", encoding="utf-8") as f:
                json.dump(record_data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            return PortResponse(success=False, mode="live", error=f"AI表格记录落盘失败: {e}")
        return PortResponse(
            success=True, mode="live",
            data={"delivered": False, "kind": "aitable", "records_file": fpath,
                 "note": "缺少 baseId/tableId 配置，已落盘记录，待补配置后 dws aitable record upsert --records-file"},
        )
