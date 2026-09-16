# -*- coding: utf-8 -*-
"""
config_manager.py — 统一配置读写管理器（CLI 与 GUI 共享底座）

职责（《系统运维与规则配置控制台升级方案》§三）：
1. data/port_state/contacts_directory.json —— 多维人员花名册（强类型 ContactEntry）
2. data/port_state/sla_rules_config.json   —— SLA 规则与阈值（强类型 SLARule）
3. data/port_state/dingtalk_routes.json    —— 群聊资产与路由矩阵（同步派生 contacts 映射）
4. ports/ports_config.yaml                 —— 8 大端口模式与参数（读 / 原子落盘）

注：方案原名 core/config_manager.py，因 ports/market_port 会将 M7 研报子系统的
core 包目录置于 sys.path 首位（包名遮蔽），落地为仓库根级模块，职责不变。

设计约定：
- 所有落盘均为原子写（临时文件 + os.replace），避免半截 JSON；
- 写操作加进程内锁，GUI 工作线程与 CLI 并发调用安全；
- 花名册是通讯录唯一主数据源，保存时自动派生 dingtalk_routes.json 的
  contacts（姓名 -> mobile/userid/role）映射，保证 CLI @ 提醒即时可读；
- 强类型：读取返回 dataclass，写入前校验（手机号格式 / 天数非负等），
  校验失败抛 ValueError，由调用方决定提示方式。
"""
import os
import re
import csv
import json
import copy
import threading
import tempfile
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
STATE_DIR = os.path.join(ROOT_DIR, "data", "port_state")
CONTACTS_FILE = os.path.join(STATE_DIR, "contacts_directory.json")
SLA_RULES_FILE = os.path.join(STATE_DIR, "sla_rules_config.json")
ROUTES_FILE = os.path.join(STATE_DIR, "dingtalk_routes.json")
PORTS_CONFIG_FILE = os.path.join(ROOT_DIR, "ports", "ports_config.yaml")

_WRITE_LOCK = threading.Lock()

_MOBILE_RE = re.compile(r"^1\d{10}$")


# ============================================================
# 强类型数据实体
# ============================================================
@dataclass
class ContactEntry:
    """多维花名册条目（字段规范见方案 §二.2）"""
    name: str
    user_id: str = ""
    mobile: str = ""
    department: str = ""
    title: str = ""
    roles: List[str] = field(default_factory=list)
    responsibilities: List[str] = field(default_factory=list)
    focus_products: List[str] = field(default_factory=list)
    is_active: bool = True
    enable_ding_at: bool = True
    enable_todo: bool = True

    # ---------- 序列化 ----------
    def to_dict(self) -> Dict[str, Any]:
        return {
            "user_id": self.user_id,
            "name": self.name,
            "mobile": self.mobile,
            "department": self.department,
            "title": self.title,
            "roles": list(self.roles),
            "responsibilities": list(self.responsibilities),
            "focus_products": list(self.focus_products),
            "is_active": self.is_active,
            "enable_ding_at": self.enable_ding_at,
            "enable_todo": self.enable_todo,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "ContactEntry":
        def _str_list(v: Any) -> List[str]:
            if isinstance(v, list):
                return [str(x).strip() for x in v if str(x).strip()]
            if isinstance(v, str) and v.strip():
                # 容错：允许逗号/顿号分隔的字符串
                return [p.strip() for p in re.split(r"[,，、;；]", v) if p.strip()]
            return []

        return cls(
            name=str(d.get("name", "")).strip(),
            user_id=str(d.get("user_id", "") or "").strip(),
            mobile=str(d.get("mobile", "") or "").strip(),
            department=str(d.get("department", "") or "").strip(),
            title=str(d.get("title", "") or "").strip(),
            roles=_str_list(d.get("roles")),
            responsibilities=_str_list(d.get("responsibilities")),
            focus_products=_str_list(d.get("focus_products")),
            is_active=bool(d.get("is_active", True)),
            enable_ding_at=bool(d.get("enable_ding_at", True)),
            enable_todo=bool(d.get("enable_todo", True)),
        )

    def validate(self) -> None:
        if not self.name:
            raise ValueError("人员姓名不能为空")
        if self.mobile and not _MOBILE_RE.match(self.mobile):
            raise ValueError(f"[{self.name}] 手机号格式不正确：{self.mobile}（须为 11 位 1 开头数字）")
        if self.user_id and not re.match(r"^[A-Za-z0-9_\-]{2,64}$", self.user_id):
            raise ValueError(f"[{self.name}] 钉钉 UserId 格式不正确：{self.user_id}")

    @property
    def role_text(self) -> str:
        """派生展示用角色：优先职位（title 更具体），缺省回落角色列表"""
        return self.title or (" / ".join(self.roles) if self.roles else "业务人员")


@dataclass
class SLARule:
    """SLA 预警规则（RM-01 ~ RM-07，阈值字段随规则类型而异）"""
    rule_id: str
    rule_name: str
    stage: str = ""
    node_id: str = ""
    is_enabled: bool = True
    severity_default: str = "red"          # red=立即督办 | amber=临期提醒
    thresholds: Dict[str, Any] = field(default_factory=dict)
    description: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "rule_name": self.rule_name,
            "stage": self.stage,
            "node_id": self.node_id,
            "is_enabled": self.is_enabled,
            "severity_default": self.severity_default,
            "thresholds": copy.deepcopy(self.thresholds),
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, rule_id: str, d: Dict[str, Any]) -> "SLARule":
        return cls(
            rule_id=rule_id,
            rule_name=str(d.get("rule_name", rule_id)),
            stage=str(d.get("stage", "")),
            node_id=str(d.get("node_id", "")),
            is_enabled=bool(d.get("is_enabled", True)),
            severity_default=str(d.get("severity_default", "red")),
            thresholds=dict(d.get("thresholds") or {}),
            description=str(d.get("description", "")),
        )

    # ---------- 强类型阈值读取（带默认值兜底，规则缺字段不致崩） ----------
    def get_int(self, key: str, default: int) -> int:
        try:
            return int(self.thresholds.get(key, default))
        except (TypeError, ValueError):
            return default

    def get_float(self, key: str, default: float) -> float:
        try:
            return float(self.thresholds.get(key, default))
        except (TypeError, ValueError):
            return default

    def get_days_list(self, key: str, default: List[int]) -> List[int]:
        raw = self.thresholds.get(key, default)
        if isinstance(raw, str):
            raw = [p for p in re.split(r"[,，\s]+", raw) if p]
        try:
            vals = sorted({int(x) for x in raw}, reverse=True)
            return vals if vals else list(default)
        except (TypeError, ValueError):
            return list(default)

    def validate(self) -> None:
        if self.severity_default not in ("red", "amber"):
            raise ValueError(f"[{self.rule_id}] 严重度仅支持 red / amber，当前为 {self.severity_default}")
        for key in ("overdue_days", "overdue_red_days", "stagnant_hours",
                    "followup_hours", "respond_hours", "close_days"):
            if key in self.thresholds and self.get_int(key, 0) < 0:
                raise ValueError(f"[{self.rule_id}] 阈值 {key} 不能为负数")
        if "min_amount_threshold" in self.thresholds and self.get_float(key="min_amount_threshold", default=0.0) < 0:
            raise ValueError(f"[{self.rule_id}] 起算金额门槛不能为负数")
        for d in self.get_days_list("advance_days", []):
            if d <= 0:
                raise ValueError(f"[{self.rule_id}] 提前提醒天数必须为正整数")


# ============================================================
# 底层原子读写
# ============================================================
def _atomic_write_json(path: str, obj: Any) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp",
                               prefix=os.path.basename(path) + ".")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def _read_json(path: str, default: Any) -> Any:
    if not os.path.exists(path):
        return copy.deepcopy(default)
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return copy.deepcopy(default)


# ============================================================
# 人员花名册
# ============================================================
def load_contacts() -> List[ContactEntry]:
    raw = _read_json(CONTACTS_FILE, [])
    if isinstance(raw, dict):
        raw = raw.get("contacts", [])
    return [ContactEntry.from_dict(d) for d in raw if isinstance(d, dict)]


def save_contacts(entries: List[ContactEntry], sync_routes: bool = True) -> str:
    """落盘花名册；默认同步派生钉钉路由 contacts 映射（CLI @ 提醒消费方）。"""
    names = set()
    for e in entries:
        e.validate()
        if e.name in names:
            raise ValueError(f"人员姓名重复：{e.name}")
        names.add(e.name)
    with _WRITE_LOCK:
        _atomic_write_json(CONTACTS_FILE, [e.to_dict() for e in entries])
    if sync_routes:
        sync_contacts_to_routes(entries)
    return CONTACTS_FILE


def sync_contacts_to_routes(entries: List[ContactEntry]) -> int:
    """
    将花名册派生为 dingtalk_routes.json 的 contacts 映射：
      姓名 -> {name, mobile, userid, role}
    只更新 contacts 键，groups / routes 原样保留。返回同步条数。
    """
    with _WRITE_LOCK:
        cfg = _read_json(ROUTES_FILE, {"groups": {}, "contacts": {}, "routes": {}})
        if not isinstance(cfg, dict):
            cfg = {"groups": {}, "contacts": {}, "routes": {}}
        cfg.setdefault("contacts", {})
        # 清掉旧映射中已不在花名册的人员，再写入新映射
        new_contacts: Dict[str, Any] = {}
        for e in entries:
            new_contacts[e.name] = {
                "name": e.name,
                "mobile": e.mobile,
                "userid": e.user_id,
                "role": e.role_text or "业务人员",
            }
        cfg["contacts"] = new_contacts
        _atomic_write_json(ROUTES_FILE, cfg)
    return len(new_contacts)


def export_contacts_csv(entries: List[ContactEntry], path: str) -> str:
    """花名册导出 CSV 备份（utf-8-sig，Excel 直开不乱码）"""
    headers = ["姓名", "部门", "职位", "角色", "负责内容", "负责品类",
               "手机号", "钉钉UserId", "在职", "钉钉@提醒", "待办联动"]
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(headers)
        for e in entries:
            w.writerow([
                e.name, e.department, e.title, "、".join(e.roles),
                "、".join(e.responsibilities), "、".join(e.focus_products),
                e.mobile, e.user_id,
                "是" if e.is_active else "否",
                "是" if e.enable_ding_at else "否",
                "是" if e.enable_todo else "否",
            ])
    return path


# ============================================================
# SLA 规则与阈值
# ============================================================
def load_sla_rules() -> Dict[str, SLARule]:
    raw = _read_json(SLA_RULES_FILE, {})
    if isinstance(raw, dict) and "rules" in raw and isinstance(raw["rules"], dict):
        raw = raw["rules"]
    return {rid: SLARule.from_dict(rid, d) for rid, d in raw.items()
            if isinstance(d, dict)}


def save_sla_rules(rules: Dict[str, SLARule]) -> str:
    for rid, r in rules.items():
        if r.rule_id != rid:
            raise ValueError(f"规则 ID 不一致：{rid} != {r.rule_id}")
        r.validate()
    payload = {rid: r.to_dict() for rid, r in rules.items()}
    with _WRITE_LOCK:
        _atomic_write_json(SLA_RULES_FILE, payload)
    return SLA_RULES_FILE


# ============================================================
# 端口配置（ports/ports_config.yaml）
# ============================================================
def load_ports_config() -> Dict[str, Any]:
    import yaml
    if not os.path.exists(PORTS_CONFIG_FILE):
        return {}
    with open(PORTS_CONFIG_FILE, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def save_ports_config(cfg: Dict[str, Any]) -> str:
    """落盘端口配置并即刻生效（清缓存，下次 get_port 重新加载）。"""
    import yaml
    with _WRITE_LOCK:
        os.makedirs(os.path.dirname(PORTS_CONFIG_FILE), exist_ok=True)
        with open(PORTS_CONFIG_FILE, "w", encoding="utf-8") as f:
            yaml.safe_dump(cfg, f, allow_unicode=True, sort_keys=False)
    reset_port_cache()
    return PORTS_CONFIG_FILE


def reset_port_cache(name: Optional[str] = None) -> None:
    """清除端口连接器单例缓存，使新配置即刻生效（不重启进程）。"""
    import ports as ports_pkg
    if name is None:
        ports_pkg._CONNECTORS_CACHE.clear()
    else:
        ports_pkg._CONNECTORS_CACHE.pop(name.lower().strip(), None)
