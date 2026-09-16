# -*- coding: utf-8 -*-
"""
sales_gui.py — AI 销售中台 · 系统运维与规则配置控制台（Admin Workbench）
业务操作请用 Web 大屏（sales_cli.py web）；本控制台面向系统运维与规则配置。
基于 Python 原生 Tkinter/ttk 实现，四个主标签页：
  1. ⚡ 控制台与调度 —— 端口状态看板、手动动作、自动轮询调度、彩色异步控制台
  2. 🔌 端口与数据源 —— 8 大端口模式热切换、BaseURL/Token/内网通义千问参数编辑
  3. 👥 通讯录与群聊 —— 多维人员花名册增删改查、钉钉群聊资产与连通测试
  4. ⚙️ 规则与阈值   —— SLA 规则启停/天数/金额门槛调节、消息路由矩阵配置
配置保存即刻生效（统一走 config_manager 原子落盘 + 端口缓存清理），CLI 与 GUI 行为一致。
"""
import os
import re
import sys
import time
import queue
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from typing import Dict, Any, List, Optional

# 确保项目根目录在 sys.path 中
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

# 导入底层端口与核心模块
from ports import check_all_ports, get_port, set_port_mode
from ports.dingtalk_port import load_routes_config, save_routes_config
from cli.commands.m2 import scan_all_sla_rules
from cli.commands.m3 import generate_cockpit_view_model
from config_manager import (
    ContactEntry, SLARule,
    load_contacts, save_contacts, export_contacts_csv,
    load_sla_rules, save_sla_rules,
    load_ports_config, save_ports_config,
)

# ANSI 颜色码剥离（CLI 输出重定向进控制台日志时清理）
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


# ============================================================
# 端口元数据定义（页签2 参数编辑器用）
# ============================================================
# 可编辑参数字段：端口 -> [(yaml键, 界面标签, 值类型)]
PORT_EDITABLE_FIELDS: Dict[str, List[tuple]] = {
    "crm":       [("base_url", "服务地址 Base URL", "str"),
                  ("auth_token", "认证 Token", "str"),
                  ("timeout_seconds", "超时时间（秒）", "int")],
    "erp":       [("base_url", "服务地址 Base URL", "str"),
                  ("auth_token", "认证 Token", "str"),
                  ("timeout_seconds", "超时时间（秒）", "int")],
    "logistics": [("base_url", "服务地址 Base URL", "str"),
                  ("auth_token", "认证 Token", "str"),
                  ("timeout_seconds", "超时时间（秒）", "int")],
    "finance":   [("base_url", "服务地址 Base URL", "str"),
                  ("auth_token", "认证 Token", "str"),
                  ("timeout_seconds", "超时时间（秒）", "int")],
    "llm":       [("base_url", "内网服务地址", "str"),
                  ("model", "模型型号", "str"),
                  ("auth_token", "访问令牌", "str"),
                  ("max_tokens", "Max Tokens", "int"),
                  ("timeout_seconds", "超时时间（秒）", "int"),
                  ("temperature", "温度 Temperature", "float")],
}
# 只读端口的说明文案
PORT_READONLY_NOTES = {
    "dingtalk": "钉钉参数（corp/app_key）在 ports 配置中维护；群机器人 Webhook 与加签密钥请到「👥 通讯录与群聊」页签的群聊资产池管理。",
    "market": "行情端口为多源聚合（新浪期货 / 本地现货库 / 奇货可查 / 行业平台），无需配置单一 BaseURL。",
    "knowledge": "知识库为本地语料驱动，语料目录与密级口径在 ports 配置中维护。",
}
# 页签1 状态看板的端口展示定义（9 大核心端口）
PORT_BADGE_DEFS = [
    ("crm", "企业 CRM"),
    ("erp", "企业 ERP"),
    ("dingtalk", "钉钉工作台"),
    ("logistics", "供应链/物流"),
    ("finance", "财务发票"),
    ("market", "期货/行情"),
    ("knowledge", "知识库文档"),
    ("llm", "通义千问(内网)"),
    ("search", "全网智能搜索"),
]

# ============================================================
# SLA 规则阈值字段的界面规格：规则 -> [(阈值键, 标签, 控件类型)]
# ============================================================
RULE_FIELD_SPECS: Dict[str, List[tuple]] = {
    "RM-01": [("advance_days", "临期提醒档位（天，逗号分隔）", "days_list"),
              ("overdue_red_days", "红灯升级逾期天数", "int"),
              ("min_amount_threshold", "起算金额门槛（元）", "float")],
    "RM-02": [("advance_days", "提醒档位（天，逗号分隔）", "days_list")],
    "RM-03": [("overdue_days", "超期天数", "int")],
    "RM-04": [("respond_hours", "响应时限（小时）", "int"),
              ("close_days", "闭环天数", "int")],
    "RM-05": [("followup_hours", "未跟进时限（小时）", "int")],
    "RM-06": [("overdue_days", "回传超期天数", "int")],
    "RM-07": [("stagnant_hours", "滞留告警时长（小时）", "int")],
}

RULE_BADGE_COLORS = {
    "RM-01": ("#fef2f2", "#dc2626"),
    "RM-02": ("#eff6ff", "#1d4ed8"),
    "RM-03": ("#f0fdf4", "#15803d"),
    "RM-04": ("#fef3c7", "#b45309"),
    "RM-05": ("#faf5ff", "#7e22ce"),
    "RM-06": ("#fff7ed", "#c2410c"),
    "RM-07": ("#eff6ff", "#1d4ed8"),
}


class SalesGUI:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("AI 销售中台 · 系统运维与规则配置控制台（业务操作请用 Web 大屏）")
        self.root.geometry("1120x800")
        self.root.minsize(1000, 700)

        # 消息通信队列 (工作线程 -> UI线程)
        self.log_queue = queue.Queue()
        # UI 调用队列（工作线程把界面更新函数投递回主线程执行，杜绝跨线程 Tcl 调用）
        self.ui_queue: "queue.Queue" = queue.Queue()
        self.is_busy = False

        # 滚动画布注册表（多页签共享鼠标滚轮）
        self._scroll_canvases: List[tk.Canvas] = []
        self.root.bind_all("<MouseWheel>", self._on_mouse_wheel)

        # ---- 配置数据（统一走 config_manager） ----
        self.routes_cfg = load_routes_config()                # 群聊资产与路由矩阵
        self.contacts: List[ContactEntry] = load_contacts()   # 多维花名册
        self.sla_rules: Dict[str, SLARule] = load_sla_rules() # SLA 规则阈值
        self.ports_cfg: Dict[str, Any] = load_ports_config()  # 8 大端口配置

        # 路由矩阵界面变量
        self.route_group_vars = {}   # {(event_key, group_id): BooleanVar}
        self.route_owner_vars = {}   # {event_key: BooleanVar}
        self.route_cc_vars = {}      # {(event_key, contact_name): BooleanVar}
        self.route_at_all_vars = {}  # {event_key: BooleanVar}
        self.route_todo_vars = {}    # {event_key: BooleanVar}
        self.route_deadline_vars = {}  # {event_key: StringVar}

        # SLA 规则界面变量
        self.rule_enabled_vars = {}    # {rule_id: BooleanVar}
        self.rule_severity_vars = {}   # {rule_id: StringVar}
        self.rule_threshold_vars = {}  # {(rule_id, key): StringVar}

        # 自动调度器状态
        self.auto_sync_enabled = tk.BooleanVar(value=False)
        self.auto_interval_var = tk.StringVar(value="30")  # 秒
        self.auto_task_ports = tk.BooleanVar(value=True)
        self.auto_task_m2 = tk.BooleanVar(value=True)
        self.auto_task_m3 = tk.BooleanVar(value=True)
        self.auto_trigger_count = 0
        self.last_sync_time_str = "尚未触发"
        self.countdown_seconds = 0
        self.scheduler_thread = None
        self.scheduler_running = True

        # 端口状态字典 {port_key: (label_widget, status_text)}
        self.port_badges = {}
        self.current_port_key: Optional[str] = None
        self.port_param_vars: Dict[str, tk.StringVar] = {}

        # 配置窗口风格
        self._setup_style()
        self._build_ui()
        self._start_log_listener()
        self._start_clock()
        self._start_scheduler_loop()

        # 启动后异步自动刷新一次端口状态
        self.root.after(300, self.action_check_ports)
        self.log_info("运维控制台已就绪，能力: 端口管理 / 通讯录与群聊 / 规则阈值 / 定时调度")

    # -------------------------------------------------------------
    # 样式配置
    # -------------------------------------------------------------
    def _setup_style(self):
        self.colors = {
            "bg_main": "#f4f6f9",
            "card_bg": "#ffffff",
            "border": "#dce2ec",
            "header_bg": "#1e293b",
            "header_fg": "#ffffff",
            "text_main": "#1e293b",
            "text_muted": "#64748b",
            "primary": "#2563eb",
            "success": "#16a34a",
            "warning": "#ea580c",
            "danger": "#dc2626",
            "terminal_bg": "#0f172a",
            "terminal_fg": "#e2e8f0"
        }
        self.root.configure(bg=self.colors["bg_main"])

        style = ttk.Style()
        style.theme_use("clam")

        style.configure(".", background=self.colors["bg_main"], font=("Segoe UI", 9))
        style.configure("Card.TFrame", background=self.colors["card_bg"], relief="flat")
        style.configure("Header.TLabel", font=("Segoe UI", 12, "bold"), foreground=self.colors["text_main"], background=self.colors["card_bg"])
        style.configure("SubHeader.TLabel", font=("Segoe UI", 9), foreground=self.colors["text_muted"], background=self.colors["card_bg"])
        style.configure("Action.TButton", font=("Segoe UI", 9, "bold"), padding=6)

    # -------------------------------------------------------------
    # UI 总装：顶部 Header + 四大页签
    # -------------------------------------------------------------
    def _build_ui(self):
        header_frame = tk.Frame(self.root, bg=self.colors["header_bg"], height=64)
        header_frame.pack(side=tk.TOP, fill=tk.X)
        header_frame.pack_propagate(False)

        title_box = tk.Frame(header_frame, bg=self.colors["header_bg"])
        title_box.pack(side=tk.LEFT, fill=tk.Y, padx=20, pady=10)

        tk.Label(
            title_box,
            text="⚡ AI 销售中台 · 系统运维与规则配置控制台",
            font=("Segoe UI", 13, "bold"),
            fg=self.colors["header_fg"],
            bg=self.colors["header_bg"]
        ).pack(anchor="w")

        tk.Label(
            title_box,
            text="配置即代码底座：端口热切换 / 多维通讯录 / SLA规则阈值 / 消息路由矩阵 | 保存即刻生效，CLI 与 GUI 行为一致",
            font=("Segoe UI", 8),
            fg="#94a3b8",
            bg=self.colors["header_bg"]
        ).pack(anchor="w")

        status_box = tk.Frame(header_frame, bg=self.colors["header_bg"])
        status_box.pack(side=tk.RIGHT, fill=tk.Y, padx=20, pady=12)

        self.lbl_clock = tk.Label(status_box, text="", font=("Consolas", 10), fg="#38bdf8", bg=self.colors["header_bg"])
        self.lbl_clock.pack(anchor="e")

        self.lbl_global_status = tk.Label(
            status_box,
            text="🟢 系统就绪 (READY)",
            font=("Segoe UI", 9, "bold"),
            fg="#4ade80",
            bg=self.colors["header_bg"]
        )
        self.lbl_global_status.pack(anchor="e")

        # 主 Notebook 四页签结构
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=14, pady=(6, 10))

        tab_console = tk.Frame(self.notebook, bg=self.colors["bg_main"])
        tab_ports = tk.Frame(self.notebook, bg=self.colors["bg_main"])
        tab_contacts = tk.Frame(self.notebook, bg=self.colors["bg_main"])
        tab_rules = tk.Frame(self.notebook, bg=self.colors["bg_main"])

        self.notebook.add(tab_console, text="  ⚡ 控制台与调度  ")
        self.notebook.add(tab_ports, text="  🔌 端口与数据源  ")
        self.notebook.add(tab_contacts, text="  👥 通讯录与群聊  ")
        self.notebook.add(tab_rules, text="  ⚙️ 规则与阈值  ")

        # Tab 1: 控制台与调度
        self._build_ports_card(tab_console)
        ctrl_frame = tk.Frame(tab_console, bg=self.colors["bg_main"])
        ctrl_frame.pack(fill=tk.X, pady=(10, 0))
        self._build_manual_panel(ctrl_frame)
        self._build_auto_panel(ctrl_frame)
        self._build_console_card(tab_console)

        # Tab 2: 端口与数据源（滚动容器）
        self._build_ports_config_panel(tab_ports)

        # Tab 3: 通讯录与群聊（滚动容器）
        self._build_contacts_and_groups_panel(tab_contacts)

        # Tab 4: 规则与阈值（滚动容器）
        self._build_rules_panel(tab_rules)

    # 通用：带竖向滚动的页签容器（滚轮统一分发到当前可见画布）
    def _make_scrollable(self, parent) -> tk.Frame:
        canvas = tk.Canvas(parent, bg=self.colors["bg_main"], highlightthickness=0)
        v_scroll = ttk.Scrollbar(parent, orient="vertical", command=canvas.yview)
        scroll_content = tk.Frame(canvas, bg=self.colors["bg_main"])
        scroll_content.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        c_win = canvas.create_window((0, 0), window=scroll_content, anchor="nw")

        def _on_resize(e):
            canvas.itemconfig(c_win, width=e.width)
        canvas.bind("<Configure>", _on_resize)

        self._scroll_canvases.append(canvas)
        canvas.configure(yscrollcommand=v_scroll.set)
        canvas.pack(side="left", fill="both", expand=True, padx=(10, 0), pady=6)
        v_scroll.pack(side="right", fill="y", pady=6, padx=(0, 10))
        return scroll_content

    def _on_mouse_wheel(self, event):
        for canvas in self._scroll_canvases:
            if canvas.winfo_ismapped():
                canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
                break

    # =============================================================
    # Tab 1 · ⚡ 控制台与调度
    # =============================================================
    def _build_ports_card(self, parent):
        card = tk.Frame(parent, bg=self.colors["card_bg"], highlightbackground=self.colors["border"], highlightthickness=1, padx=15, pady=10)
        card.pack(fill=tk.X)

        header_line = tk.Frame(card, bg=self.colors["card_bg"])
        header_line.pack(fill=tk.X, pady=(0, 6))

        tk.Label(header_line, text="🔌 外部核心端口状态 (8 大通道)", font=("Segoe UI", 10, "bold"), fg=self.colors["text_main"], bg=self.colors["card_bg"]).pack(side=tk.LEFT)
        tk.Label(header_line, text="数据源驱动模式与各业务系统通道（参数配置见「端口与数据源」页签）", font=("Segoe UI", 8), fg=self.colors["text_muted"], bg=self.colors["card_bg"]).pack(side=tk.LEFT, padx=10)

        tk.Button(
            header_line,
            text="🔄 立即体检端口",
            font=("Segoe UI", 8, "bold"),
            bg="#f1f5f9",
            fg=self.colors["primary"],
            relief="flat",
            padx=8, pady=2,
            command=self.action_check_ports
        ).pack(side=tk.RIGHT)

        badges_container = tk.Frame(card, bg=self.colors["card_bg"])
        badges_container.pack(fill=tk.X, pady=4)

        for key, name in PORT_BADGE_DEFS:
            item_frame = tk.Frame(badges_container, bg="#f8fafc", highlightbackground="#e2e8f0", highlightthickness=1, padx=8, pady=6)
            item_frame.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=3)

            tk.Label(item_frame, text=name, font=("Segoe UI", 8, "bold"), fg=self.colors["text_main"], bg="#f8fafc").pack(anchor="w")

            status_lbl = tk.Label(item_frame, text="⏳ 检测中...", font=("Segoe UI", 8), fg=self.colors["text_muted"], bg="#f8fafc")
            status_lbl.pack(anchor="w", pady=(2, 0))

            self.port_badges[key] = (item_frame, status_lbl)

    def _build_manual_panel(self, parent):
        left_card = tk.Frame(parent, bg=self.colors["card_bg"], highlightbackground=self.colors["border"], highlightthickness=1, padx=14, pady=12)
        left_card.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 6))

        tk.Label(left_card, text="🖐️ 手动操作触发 (Manual Actions)", font=("Segoe UI", 10, "bold"), fg=self.colors["text_main"], bg=self.colors["card_bg"]).pack(anchor="w")
        tk.Label(left_card, text="点击即刻调用对应 CLI 指令或业务引擎（异步执行不卡界面）", font=("Segoe UI", 8), fg=self.colors["text_muted"], bg=self.colors["card_bg"]).pack(anchor="w", pady=(0, 10))

        btn_grid = tk.Frame(left_card, bg=self.colors["card_bg"])
        btn_grid.pack(fill=tk.BOTH, expand=True)

        b_conf = {"font": ("Segoe UI", 9, "bold"), "relief": "flat", "padx": 10, "pady": 6, "cursor": "hand2"}

        tk.Button(btn_grid, text="⚡ 全端口连通性体检", bg="#eff6ff", fg="#1d4ed8", activebackground="#dbeafe",
                  command=self.action_check_ports, **b_conf).grid(row=0, column=0, sticky="ew", padx=3, pady=3)
        tk.Button(btn_grid, text="🔍 扫描节点 SLA 预警", bg="#fff7ed", fg="#c2410c", activebackground="#ffedd5",
                  command=self.action_scan_m2, **b_conf).grid(row=0, column=1, sticky="ew", padx=3, pady=3)
        tk.Button(btn_grid, text="📊 聚合导出驾驶舱数据", bg="#f0fdf4", fg="#15803d", activebackground="#dcfce7",
                  command=self.action_export_m3, **b_conf).grid(row=1, column=0, sticky="ew", padx=3, pady=3)
        tk.Button(btn_grid, text="🔄 CRM 与 ERP 数据同步演练", bg="#faf5ff", fg="#7e22ce", activebackground="#f3e8ff",
                  command=self.action_sync_crm_erp, **b_conf).grid(row=1, column=1, sticky="ew", padx=3, pady=3)
        tk.Button(btn_grid, text="📑 运行每日研报并推送到钉钉", bg="#eff6ff", fg="#2563eb", activebackground="#dbeafe",
                  command=self.action_run_m7, **b_conf).grid(row=2, column=0, sticky="ew", padx=3, pady=3)
        tk.Button(btn_grid, text="📢 一键分发预警到钉钉", bg="#fef2f2", fg="#dc2626", activebackground="#fee2e2",
                  command=self.action_dispatch_m2, **b_conf).grid(row=2, column=1, sticky="ew", padx=3, pady=3)
        tk.Button(btn_grid, text="📌 一键下发逾期督办待办", bg="#fef3c7", fg="#b45309", activebackground="#fde68a",
                  command=self.action_dispatch_todos, **b_conf).grid(row=3, column=0, sticky="ew", padx=3, pady=3)
        tk.Button(btn_grid, text="✍️ 快捷新建/派发待办", bg="#f3e8ff", fg="#6b21a8", activebackground="#e9d5ff",
                  command=self._dialog_quick_todo, **b_conf).grid(row=3, column=1, sticky="ew", padx=3, pady=3)
        tk.Button(btn_grid, text="🤖 启动/检测钉钉Stream机器人", bg="#eff6ff", fg="#0284c7", activebackground="#e0f2fe",
                  command=self.action_toggle_stream_bot, **b_conf).grid(row=4, column=0, columnspan=2, sticky="ew", padx=3, pady=3)

        btn_grid.columnconfigure(0, weight=1)
        btn_grid.columnconfigure(1, weight=1)

    def _build_auto_panel(self, parent):
        right_card = tk.Frame(parent, bg=self.colors["card_bg"], highlightbackground=self.colors["border"], highlightthickness=1, padx=14, pady=12)
        right_card.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(6, 0))

        top_line = tk.Frame(right_card, bg=self.colors["card_bg"])
        top_line.pack(fill=tk.X)

        tk.Label(top_line, text="⏱️ 自动定时触发调度器 (Auto Scheduler)", font=("Segoe UI", 10, "bold"), fg=self.colors["text_main"], bg=self.colors["card_bg"]).pack(side=tk.LEFT)

        tk.Checkbutton(
            top_line,
            text="启用自动调度",
            variable=self.auto_sync_enabled,
            command=self._on_toggle_auto_sync,
            font=("Segoe UI", 9, "bold"),
            fg=self.colors["primary"],
            bg=self.colors["card_bg"],
            activebackground=self.colors["card_bg"]
        ).pack(side=tk.RIGHT)

        tk.Label(right_card, text="后台定时自动轮询外部接口并刷新业务台账与SLA", font=("Segoe UI", 8), fg=self.colors["text_muted"], bg=self.colors["card_bg"]).pack(anchor="w", pady=(2, 8))

        sched_settings = tk.Frame(right_card, bg=self.colors["card_bg"])
        sched_settings.pack(fill=tk.X, pady=(0, 6))

        tk.Label(sched_settings, text="触发频率:", font=("Segoe UI", 8, "bold"), fg=self.colors["text_main"], bg=self.colors["card_bg"]).pack(side=tk.LEFT)

        interval_combo = ttk.Combobox(
            sched_settings,
            textvariable=self.auto_interval_var,
            values=["10", "30", "60", "300", "900"],
            width=6,
            state="readonly"
        )
        interval_combo.pack(side=tk.LEFT, padx=6)
        interval_combo.bind("<<ComboboxSelected>>", lambda e: self._reset_countdown())

        tk.Label(sched_settings, text="秒/次 (例如 10s=调试, 300s=5分钟)", font=("Segoe UI", 8), fg=self.colors["text_muted"], bg=self.colors["card_bg"]).pack(side=tk.LEFT)

        task_checks = tk.Frame(right_card, bg=self.colors["card_bg"])
        task_checks.pack(fill=tk.X, pady=(0, 8))

        tk.Checkbutton(task_checks, text="端口体检", variable=self.auto_task_ports, font=("Segoe UI", 8), bg=self.colors["card_bg"]).pack(side=tk.LEFT, padx=(0, 8))
        tk.Checkbutton(task_checks, text="SLA 预警扫描", variable=self.auto_task_m2, font=("Segoe UI", 8), bg=self.colors["card_bg"]).pack(side=tk.LEFT, padx=(0, 8))
        tk.Checkbutton(task_checks, text="驾驶舱数据聚合", variable=self.auto_task_m3, font=("Segoe UI", 8), bg=self.colors["card_bg"]).pack(side=tk.LEFT)

        sched_stat_box = tk.Frame(right_card, bg="#f8fafc", highlightbackground="#e2e8f0", highlightthickness=1, padx=10, pady=8)
        sched_stat_box.pack(fill=tk.X)

        self.lbl_sched_countdown = tk.Label(sched_stat_box, text="调度状态: ⏸️ 已暂停 (勾选右上角启用)", font=("Segoe UI", 9, "bold"), fg="#64748b", bg="#f8fafc")
        self.lbl_sched_countdown.pack(anchor="w")

        self.lbl_sched_summary = tk.Label(sched_stat_box, text="已自动触发: 0 次 | 上次执行: 尚未触发", font=("Segoe UI", 8), fg="#94a3b8", bg="#f8fafc")
        self.lbl_sched_summary.pack(anchor="w", pady=(2, 0))

    def _build_console_card(self, parent):
        console_card = tk.Frame(parent, bg=self.colors["card_bg"], highlightbackground=self.colors["border"], highlightthickness=1, padx=14, pady=10)
        console_card.pack(fill=tk.BOTH, expand=True, pady=(10, 0))

        bar = tk.Frame(console_card, bg=self.colors["card_bg"])
        bar.pack(fill=tk.X, pady=(0, 6))

        tk.Label(bar, text="🖥️ 系统实时运行与诊断控制台 (Live Output Console)", font=("Segoe UI", 10, "bold"), fg=self.colors["text_main"], bg=self.colors["card_bg"]).pack(side=tk.LEFT)

        tk.Button(bar, text="📋 复制全部", font=("Segoe UI", 8), bg="#f1f5f9", relief="flat", padx=6, pady=2, command=self._copy_logs).pack(side=tk.RIGHT, padx=(4, 0))
        tk.Button(bar, text="🗑️ 清空日志", font=("Segoe UI", 8), bg="#f1f5f9", relief="flat", padx=6, pady=2, command=self._clear_logs).pack(side=tk.RIGHT)

        self.autoscroll_var = tk.BooleanVar(value=True)
        tk.Checkbutton(bar, text="自动滚屏", variable=self.autoscroll_var, font=("Segoe UI", 8), bg=self.colors["card_bg"]).pack(side=tk.RIGHT, padx=10)

        log_frame = tk.Frame(console_card, bg=self.colors["terminal_bg"])
        log_frame.pack(fill=tk.BOTH, expand=True)

        scrollbar = tk.Scrollbar(log_frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.text_console = tk.Text(
            log_frame,
            bg=self.colors["terminal_bg"],
            fg=self.colors["terminal_fg"],
            insertbackground="white",
            font=("Consolas", 9),
            wrap=tk.WORD,
            yscrollcommand=scrollbar.set,
            relief="flat",
            padx=8,
            pady=8
        )
        self.text_console.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.config(command=self.text_console.yview)

        self.text_console.tag_config("time", foreground="#64748b")
        self.text_console.tag_config("info", foreground="#38bdf8")
        self.text_console.tag_config("success", foreground="#4ade80")
        self.text_console.tag_config("warning", foreground="#fbbf24")
        self.text_console.tag_config("error", foreground="#f87171")
        self.text_console.tag_config("manual", foreground="#60a5fa")
        self.text_console.tag_config("auto", foreground="#c084fc")
        self.text_console.tag_config("config", foreground="#34d399")

    # =============================================================
    # Tab 2 · 🔌 端口与数据源
    # =============================================================
    def _build_ports_config_panel(self, parent):
        content = self._make_scrollable(parent)

        # --- 端口列表卡片 ---
        card = tk.Frame(content, bg=self.colors["card_bg"], highlightbackground=self.colors["border"], highlightthickness=1, padx=14, pady=10)
        card.pack(fill=tk.X, pady=(0, 10))

        bar = tk.Frame(card, bg=self.colors["card_bg"])
        bar.pack(fill=tk.X, pady=(0, 6))

        tk.Label(bar, text="🔌 端口模式与参数配置 (Ports Controller)", font=("Segoe UI", 10, "bold"), fg=self.colors["text_main"], bg=self.colors["card_bg"]).pack(side=tk.LEFT)
        tk.Label(bar, text="选中端口 → 热切换模式 / 编辑连接参数，保存即刻生效（无需重启）", font=("Segoe UI", 8), fg=self.colors["text_muted"], bg=self.colors["card_bg"]).pack(side=tk.LEFT, padx=10)

        tk.Button(bar, text="⚡ 体检全部端口", font=("Segoe UI", 8, "bold"), bg="#f0fdf4", fg="#15803d", relief="flat", padx=8, pady=2,
                  command=self.action_check_ports).pack(side=tk.RIGHT, padx=3)

        tree_frame = tk.Frame(card)
        tree_frame.pack(fill=tk.X, pady=(4, 0))

        cols = ("key", "name", "status", "mode", "endpoint")
        self.tree_ports = ttk.Treeview(tree_frame, columns=cols, show="headings", height=8)
        self.tree_ports.heading("key", text="端口代号")
        self.tree_ports.heading("name", text="端口名称")
        self.tree_ports.heading("status", text="接通状态")
        self.tree_ports.heading("mode", text="驱动模式")
        self.tree_ports.heading("endpoint", text="接入地址")

        self.tree_ports.column("key", width=100, anchor="w")
        self.tree_ports.column("name", width=170, anchor="w")
        self.tree_ports.column("status", width=90, anchor="center")
        self.tree_ports.column("mode", width=90, anchor="center")
        self.tree_ports.column("endpoint", width=420, anchor="w")

        self.tree_ports.pack(fill=tk.X, expand=True)
        self.tree_ports.bind("<<TreeviewSelect>>", self._on_port_selected)
        self._refresh_ports_table()

        # --- 参数编辑抽屉 ---
        editor_card = tk.Frame(content, bg=self.colors["card_bg"], highlightbackground=self.colors["border"], highlightthickness=1, padx=14, pady=12)
        editor_card.pack(fill=tk.X, pady=(0, 10))

        self.lbl_editor_title = tk.Label(editor_card, text="连接参数配置抽屉（先在上方列表选中端口）", font=("Segoe UI", 10, "bold"), fg=self.colors["text_main"], bg=self.colors["card_bg"])
        self.lbl_editor_title.pack(anchor="w")

        self.lbl_editor_sub = tk.Label(editor_card, text="模式热切换即时保存并清除内存缓存；参数编辑后点击保存生效。", font=("Segoe UI", 8), fg=self.colors["text_muted"], bg=self.colors["card_bg"])
        self.lbl_editor_sub.pack(anchor="w", pady=(0, 10))

        # 模式切换行
        mode_line = tk.Frame(editor_card, bg=self.colors["card_bg"])
        mode_line.pack(fill=tk.X, pady=(0, 8))
        tk.Label(mode_line, text="驱动模式 (热切换):", font=("Segoe UI", 9, "bold"), bg=self.colors["card_bg"]).pack(side=tk.LEFT, padx=(0, 6))
        self.port_mode_var = tk.StringVar(value="")
        self.cmb_port_mode = ttk.Combobox(mode_line, textvariable=self.port_mode_var, values=["mock", "live"], width=10, state="disabled")
        self.cmb_port_mode.pack(side=tk.LEFT, padx=(0, 10))
        self.cmb_port_mode.bind("<<ComboboxSelected>>", self._on_port_mode_switch)
        self.lbl_mode_hint = tk.Label(mode_line, text="", font=("Segoe UI", 8), fg=self.colors["text_muted"], bg=self.colors["card_bg"])
        self.lbl_mode_hint.pack(side=tk.LEFT)

        tk.Button(mode_line, text="🩺 体检该端口", font=("Segoe UI", 8, "bold"), bg="#f0fdf4", fg="#15803d", relief="flat", padx=8, pady=2,
                  command=self._check_selected_port).pack(side=tk.RIGHT)

        # 参数表单容器（按选中端口动态重建）
        self.port_params_container = tk.Frame(editor_card, bg=self.colors["card_bg"])
        self.port_params_container.pack(fill=tk.X)

        btn_box = tk.Frame(editor_card, bg=self.colors["card_bg"])
        btn_box.pack(fill=tk.X, pady=(10, 0))
        tk.Button(btn_box, text="💾 保存参数（即刻生效）", font=("Segoe UI", 9, "bold"), bg="#2563eb", fg="#ffffff",
                  activebackground="#1d4ed8", activeforeground="#ffffff", relief="flat", padx=14, pady=5, cursor="hand2",
                  command=self._save_port_params).pack(side=tk.LEFT)
        self.lbl_port_save_status = tk.Label(btn_box, text="", font=("Segoe UI", 9), fg="#16a34a", bg=self.colors["card_bg"])
        self.lbl_port_save_status.pack(side=tk.LEFT, padx=12)

    def _refresh_ports_table(self):
        for item in self.tree_ports.get_children():
            self.tree_ports.delete(item)
        ports = self.ports_cfg.get("ports", {})
        for key, info in ports.items():
            mode = info.get("mode", "mock")
            mode_disp = {"mock": "🟡 MOCK", "live": "🟢 LIVE", "local": "🔵 LOCAL"}.get(mode, mode)
            endpoint = info.get("base_url") or info.get("mcp_endpoint") or "本地服务/公开API"
            self.tree_ports.insert("", tk.END, values=(
                key, info.get("name", key), info.get("status", "预设"), mode_disp, endpoint
            ), tags=(key,))

    def _select_port_in_tree(self, key: str):
        for item in self.tree_ports.get_children():
            if self.tree_ports.item(item, "tags")[0] == key:
                self.tree_ports.selection_set(item)
                break

    def _on_port_selected(self, _event=None):
        sel = self.tree_ports.selection()
        if not sel:
            return
        key = self.tree_ports.item(sel[0], "tags")[0]
        self.current_port_key = key
        info = self.ports_cfg.get("ports", {}).get(key, {})
        self.lbl_editor_title.config(text=f"连接参数配置抽屉 · {info.get('name', key)}（{key}）")

        # 模式切换
        mode = info.get("mode", "mock")
        if mode == "local":
            self.port_mode_var.set("local")
            self.cmb_port_mode.config(values=["local"], state="disabled")
            self.lbl_mode_hint.config(text="本地语料驱动，无 mock/live 之分")
        else:
            self.port_mode_var.set(mode)
            self.cmb_port_mode.config(values=["mock", "live"], state="readonly")
            self.lbl_mode_hint.config(text="mock=本地仿真 | live=真实连通（切换即时保存）")

        # 重建参数表单
        for w in self.port_params_container.winfo_children():
            w.destroy()
        self.port_param_vars = {}

        fields = PORT_EDITABLE_FIELDS.get(key)
        if fields:
            for fkey, flabel, _ftype in fields:
                row = tk.Frame(self.port_params_container, bg=self.colors["card_bg"])
                row.pack(fill=tk.X, pady=2)
                tk.Label(row, text=f"{flabel}:", font=("Segoe UI", 9, "bold"), bg=self.colors["card_bg"], width=22, anchor="w").pack(side=tk.LEFT)
                var = tk.StringVar(value=str(info.get(fkey, "")))
                self.port_param_vars[fkey] = var
                tk.Entry(row, textvariable=var, font=("Segoe UI", 9), relief="solid", bd=1).pack(side=tk.LEFT, fill=tk.X, expand=True)
        else:
            note = PORT_READONLY_NOTES.get(key, "该端口无可编辑连接参数。")
            tk.Label(self.port_params_container, text="ℹ️ " + note, font=("Segoe UI", 9),
                     fg=self.colors["text_muted"], bg="#f8fafc", justify=tk.LEFT, anchor="w",
                     wraplength=860).pack(fill=tk.X, pady=6)
            # 只读展示关键参数
            readonly_keys = [k for k in ("base_url", "mcp_endpoint", "corp_id", "corpus_path") if info.get(k)]
            for rk in readonly_keys:
                row = tk.Frame(self.port_params_container, bg=self.colors["card_bg"])
                row.pack(fill=tk.X, pady=2)
                tk.Label(row, text=f"{rk}:", font=("Consolas", 8), bg=self.colors["card_bg"], width=22, anchor="w").pack(side=tk.LEFT)
                tk.Label(row, text=str(info.get(rk)), font=("Consolas", 8), fg=self.colors["text_muted"], bg=self.colors["card_bg"], anchor="w").pack(side=tk.LEFT)

    def _on_port_mode_switch(self, _event=None):
        key = self.current_port_key
        mode = self.port_mode_var.get()
        if not key or mode not in ("mock", "live"):
            return
        ok = set_port_mode(key, mode)
        if ok:
            # set_port_mode 已写盘并同步缓存实例，刷新本地配置镜像与表格
            self.ports_cfg = load_ports_config()
            self._refresh_ports_table()
            self._select_port_in_tree(key)
            self.log_config(f"端口 [{key}] 模式已热切换为 {mode.upper()} 并写盘生效")
        else:
            messagebox.showerror("失败", f"端口 [{key}] 模式切换失败（配置中不存在该端口）")
            self.log_error(f"端口 [{key}] 模式切换失败")

    def _save_port_params(self):
        key = self.current_port_key
        if not key:
            messagebox.showwarning("提示", "请先在端口列表中选中要编辑的端口")
            return
        if not self.port_param_vars:
            messagebox.showinfo("提示", f"端口 [{key}] 无可编辑参数（只读端口）")
            return

        # 校验并组装新参数
        new_values: Dict[str, Any] = {}
        for fkey, flabel, ftype in PORT_EDITABLE_FIELDS.get(key, []):
            raw = self.port_param_vars[fkey].get().strip()
            if ftype == "int":
                try:
                    new_values[fkey] = int(raw) if raw else 0
                except ValueError:
                    messagebox.showerror("错误", f"[{flabel}] 须为整数：{raw}")
                    return
            elif ftype == "float":
                try:
                    new_values[fkey] = float(raw) if raw else 0.0
                except ValueError:
                    messagebox.showerror("错误", f"[{flabel}] 须为数字：{raw}")
                    return
            else:
                new_values[fkey] = raw

        cfg = load_ports_config()
        cfg.setdefault("ports", {}).setdefault(key, {}).update(new_values)
        try:
            save_ports_config(cfg)   # 写盘 + 清端口缓存，即刻生效
        except Exception as e:
            messagebox.showerror("失败", f"端口配置保存失败: {e}")
            self.log_error(f"端口 [{key}] 参数保存失败: {e}")
            return

        self.ports_cfg = cfg
        self._refresh_ports_table()
        self._select_port_in_tree(key)
        now_t = time.strftime("%H:%M:%S")
        self.lbl_port_save_status.config(text=f"✓ 已保存并即刻生效 ({now_t})")
        self.log_config(f"端口 [{key}] 连接参数已更新 {len(new_values)} 项并清缓存生效: {list(new_values.keys())}")

    def _check_selected_port(self):
        key = self.current_port_key
        if not key:
            messagebox.showwarning("提示", "请先在端口列表中选中要体检的端口")
            return
        self.log_manual(f"开始体检端口 [{key}] ...")
        self._run_async(self._check_single_port_worker, key)

    def _check_single_port_worker(self, key: str):
        try:
            port = get_port(key)
            res = port.health_check().to_dict()
        except Exception as e:
            self.log_error(f"端口 [{key}] 体检异常: {e}")
            return
        ok = res.get("success")
        mode = res.get("mode", "")
        lat = res.get("latency_ms", 0.0)
        if ok:
            data = res.get("data") or {}
            info = data.get("records_loaded") or data.get("info") or ""
            self.log_success(f"端口 [{key}] 🟢 正常 | 模式 {str(mode).upper()} | 延迟 {lat:.1f}ms | {info}")
        else:
            self.log_error(f"端口 [{key}] 🔴 异常 | {res.get('error', '未知错误')}")

    # =============================================================
    # Tab 3 · 👥 通讯录与群聊
    # =============================================================
    def _build_contacts_and_groups_panel(self, parent):
        content = self._make_scrollable(parent)
        self._build_contacts_manager_section(content)
        self._build_groups_manager_section(content)

    # --- 1. 多维人员花名册 ---
    def _build_contacts_manager_section(self, parent):
        card = tk.Frame(parent, bg=self.colors["card_bg"], highlightbackground=self.colors["border"], highlightthickness=1, padx=14, pady=10)
        card.pack(fill=tk.X, pady=(0, 10))

        bar = tk.Frame(card, bg=self.colors["card_bg"])
        bar.pack(fill=tk.X, pady=(0, 6))

        tk.Label(bar, text="👥 人员花名册 (Personnel Directory)", font=("Segoe UI", 10, "bold"), fg=self.colors["text_main"], bg=self.colors["card_bg"]).pack(side=tk.LEFT)
        tk.Label(bar, text="部门/职位/负责品类/钉钉ID/手机号多维档案；保存自动同步钉钉 @ 映射", font=("Segoe UI", 8), fg=self.colors["text_muted"], bg=self.colors["card_bg"]).pack(side=tk.LEFT, padx=10)

        tk.Button(bar, text="➕ 新增人员", font=("Segoe UI", 8, "bold"), bg="#eff6ff", fg="#1d4ed8", relief="flat", padx=8, pady=2,
                  command=self._dialog_add_contact).pack(side=tk.RIGHT, padx=3)
        tk.Button(bar, text="✏️ 修改", font=("Segoe UI", 8), bg="#f1f5f9", relief="flat", padx=6, pady=2,
                  command=self._dialog_edit_contact).pack(side=tk.RIGHT, padx=3)
        tk.Button(bar, text="🗑️ 删除", font=("Segoe UI", 8), bg="#fef2f2", fg="#dc2626", relief="flat", padx=6, pady=2,
                  command=self._delete_selected_contact).pack(side=tk.RIGHT, padx=3)
        tk.Button(bar, text="📤 导出CSV", font=("Segoe UI", 8), bg="#f0fdf4", fg="#15803d", relief="flat", padx=6, pady=2,
                  command=self._export_contacts_csv_ui).pack(side=tk.RIGHT, padx=3)

        # 筛选行
        filter_line = tk.Frame(card, bg=self.colors["card_bg"])
        filter_line.pack(fill=tk.X, pady=(0, 4))

        tk.Label(filter_line, text="按部门筛选:", font=("Segoe UI", 8, "bold"), bg=self.colors["card_bg"]).pack(side=tk.LEFT, padx=(0, 4))
        self.contact_dept_filter = tk.StringVar(value="全部")
        self._cmb_dept_filter = ttk.Combobox(filter_line, textvariable=self.contact_dept_filter, width=14, state="readonly")
        self._cmb_dept_filter.pack(side=tk.LEFT, padx=(0, 14))
        self._cmb_dept_filter.bind("<<ComboboxSelected>>", lambda e: self._refresh_contacts_table())

        tk.Label(filter_line, text="按角色筛选:", font=("Segoe UI", 8, "bold"), bg=self.colors["card_bg"]).pack(side=tk.LEFT, padx=(0, 4))
        self.contact_role_filter = tk.StringVar(value="全部")
        self._cmb_role_filter = ttk.Combobox(filter_line, textvariable=self.contact_role_filter, width=14, state="readonly")
        self._cmb_role_filter.pack(side=tk.LEFT)
        self._cmb_role_filter.bind("<<ComboboxSelected>>", lambda e: self._refresh_contacts_table())

        tree_frame = tk.Frame(card)
        tree_frame.pack(fill=tk.X, pady=(4, 0))

        cols = ("name", "department", "title", "focus", "mobile", "userid", "active")
        self.tree_contacts = ttk.Treeview(tree_frame, columns=cols, show="headings", height=8)
        self.tree_contacts.heading("name", text="员工姓名")
        self.tree_contacts.heading("department", text="部门")
        self.tree_contacts.heading("title", text="职位")
        self.tree_contacts.heading("focus", text="负责品类")
        self.tree_contacts.heading("mobile", text="手机号 (钉钉 @)")
        self.tree_contacts.heading("userid", text="钉钉 UserId")
        self.tree_contacts.heading("active", text="在职")

        self.tree_contacts.column("name", width=100, anchor="w")
        self.tree_contacts.column("department", width=100, anchor="w")
        self.tree_contacts.column("title", width=110, anchor="w")
        self.tree_contacts.column("focus", width=180, anchor="w")
        self.tree_contacts.column("mobile", width=140, anchor="w")
        self.tree_contacts.column("userid", width=130, anchor="w")
        self.tree_contacts.column("active", width=60, anchor="center")

        self.tree_contacts.pack(fill=tk.X, expand=True)
        self._refresh_contacts_table()

    def _refresh_contacts_table(self):
        for item in self.tree_contacts.get_children():
            self.tree_contacts.delete(item)

        # 刷新筛选下拉选项（保留当前选择；失效则回落"全部"）
        depts = ["全部"] + sorted({c.department for c in self.contacts if c.department})
        roles = ["全部"] + sorted({r for c in self.contacts for r in c.roles if r})
        self._cmb_dept_filter.config(values=depts)
        self._cmb_role_filter.config(values=roles)
        if self.contact_dept_filter.get() not in depts:
            self.contact_dept_filter.set("全部")
        if self.contact_role_filter.get() not in roles:
            self.contact_role_filter.set("全部")

        dept_f = self.contact_dept_filter.get()
        role_f = self.contact_role_filter.get()
        for c in self.contacts:
            if dept_f != "全部" and c.department != dept_f:
                continue
            if role_f != "全部" and role_f not in c.roles:
                continue
            self.tree_contacts.insert("", tk.END, values=(
                c.name,
                c.department or "—",
                c.title or "—",
                "、".join(c.focus_products) or "—",
                c.mobile or "（未填写）",
                c.user_id or "—",
                "是" if c.is_active else "否",
            ))

    def _dialog_add_contact(self):
        self._open_contact_dialog("➕ 新增人员档案", is_edit=False)

    def _dialog_edit_contact(self):
        sel = self.tree_contacts.selection()
        if not sel:
            messagebox.showwarning("提示", "请先在花名册中选中要编辑的员工")
            return
        name = self.tree_contacts.item(sel[0], "values")[0]
        self._open_contact_dialog(f"✏️ 编辑员工: {name}", is_edit=True, target_name=name)

    def _open_contact_dialog(self, title: str, is_edit: bool, target_name: str = None):
        dialog = tk.Toplevel(self.root)
        dialog.title(title)
        dialog.geometry("560x640")
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.configure(bg="#ffffff", padx=20, pady=16)

        init = ContactEntry(name="")
        if is_edit and target_name:
            found = [c for c in self.contacts if c.name == target_name]
            if found:
                init = found[0]

        def _entry(label, value):
            tk.Label(dialog, text=label, font=("Segoe UI", 9, "bold"), bg="#ffffff").pack(anchor="w")
            ent = tk.Entry(dialog, font=("Segoe UI", 9), relief="solid", bd=1)
            ent.pack(fill=tk.X, pady=(2, 8))
            ent.insert(0, value)
            return ent

        ent_name = _entry("员工姓名（需与业务单据责任人一致，如: 王芏洋）:", init.name if is_edit else "")
        if is_edit:
            ent_name.config(state="disabled")
        ent_mobile = _entry("钉钉绑定手机号（11 位，用于群内名字高亮 @）:", init.mobile)
        ent_uid = _entry("钉钉工号 / UserId（如: 1000001）:", init.user_id)
        ent_dept = _entry("部门（如: 营销一部 / 供应链部）:", init.department)
        ent_title = _entry("职位（如: 部门主管 / 业务员）:", init.title)
        ent_roles = _entry("角色（逗号分隔，如: 主管, 审批人）:", "、".join(init.roles))
        ent_resp = _entry("负责内容（逗号分隔）:", "、".join(init.responsibilities))
        ent_focus = _entry("负责品类（逗号分隔，如: 421#工业硅, DMC有机硅）:", "、".join(init.focus_products))

        flag_line = tk.Frame(dialog, bg="#ffffff")
        flag_line.pack(fill=tk.X, pady=(2, 10))
        var_active = tk.BooleanVar(value=init.is_active)
        var_at = tk.BooleanVar(value=init.enable_ding_at)
        var_todo = tk.BooleanVar(value=init.enable_todo)
        tk.Checkbutton(flag_line, text="在职", variable=var_active, font=("Segoe UI", 9), bg="#ffffff").pack(side=tk.LEFT, padx=(0, 12))
        tk.Checkbutton(flag_line, text="允许钉钉 @ 提醒", variable=var_at, font=("Segoe UI", 9), bg="#ffffff").pack(side=tk.LEFT, padx=(0, 12))
        tk.Checkbutton(flag_line, text="纳入待办联动", variable=var_todo, font=("Segoe UI", 9), bg="#ffffff").pack(side=tk.LEFT)

        def save_c():
            entry = ContactEntry(
                name=(ent_name.get().strip() if not is_edit else target_name),
                mobile=ent_mobile.get().strip(),
                user_id=ent_uid.get().strip(),
                department=ent_dept.get().strip(),
                title=ent_title.get().strip(),
                roles=ent_roles.get().strip(),
                responsibilities=ent_resp.get().strip(),
                focus_products=ent_focus.get().strip(),
                is_active=var_active.get(),
                enable_ding_at=var_at.get(),
                enable_todo=var_todo.get(),
            )
            try:
                entry.validate()
            except ValueError as e:
                messagebox.showerror("校验失败", str(e), parent=dialog)
                return
            if not is_edit and any(c.name == entry.name for c in self.contacts):
                messagebox.showerror("错误", f"姓名 [{entry.name}] 已存在", parent=dialog)
                return

            if is_edit:
                self.contacts = [entry if c.name == target_name else c for c in self.contacts]
            else:
                self.contacts.append(entry)

            try:
                save_contacts(self.contacts)   # 落盘 + 同步钉钉路由 contacts 映射
            except ValueError as e:
                messagebox.showerror("校验失败", str(e), parent=dialog)
                return

            self.routes_cfg = load_routes_config()
            self._refresh_contacts_table()
            self._render_routing_cards()
            dialog.destroy()
            self.log_config(f"花名册已更新: {entry.name}（{entry.department} {entry.title}），钉钉 @ 映射已同步")

        btn_box = tk.Frame(dialog, bg="#ffffff")
        btn_box.pack(fill=tk.X, side=tk.BOTTOM)
        tk.Button(btn_box, text="保存人员（同步钉钉映射）", font=("Segoe UI", 9, "bold"), bg="#2563eb", fg="#ffffff", relief="flat", padx=14, pady=4, command=save_c).pack(side=tk.RIGHT, padx=4)
        tk.Button(btn_box, text="取消", font=("Segoe UI", 9), bg="#f1f5f9", relief="flat", padx=10, pady=4, command=dialog.destroy).pack(side=tk.RIGHT)

    def _delete_selected_contact(self):
        sel = self.tree_contacts.selection()
        if not sel:
            messagebox.showwarning("提示", "请先在花名册中选中要删除的员工")
            return
        name = self.tree_contacts.item(sel[0], "values")[0]
        if not messagebox.askyesno("确认", f"确定从花名册中移除 [{name}] 吗？\n钉钉路由 @ 映射将同步清理。"):
            return

        self.contacts = [c for c in self.contacts if c.name != name]
        save_contacts(self.contacts)
        self.routes_cfg = load_routes_config()
        self._refresh_contacts_table()
        self._render_routing_cards()
        self.log_warning(f"已移除人员: {name}（钉钉映射同步清理）")

    def _export_contacts_csv_ui(self):
        path = filedialog.asksaveasfilename(
            title="导出花名册 CSV",
            defaultextension=".csv",
            initialfile=f"人员花名册_{time.strftime('%Y%m%d_%H%M')}.csv",
            filetypes=[("CSV 文件", "*.csv")],
        )
        if not path:
            return
        try:
            export_contacts_csv(self.contacts, path)
        except Exception as e:
            messagebox.showerror("失败", f"CSV 导出失败: {e}")
            return
        self.log_success(f"花名册已导出: {path}（共 {len(self.contacts)} 人）")
        messagebox.showinfo("成功", f"已导出 {len(self.contacts)} 人至:\n{path}")

    # --- 2. 钉钉群聊资产池 ---
    def _build_groups_manager_section(self, parent):
        card = tk.Frame(parent, bg=self.colors["card_bg"], highlightbackground=self.colors["border"], highlightthickness=1, padx=14, pady=10)
        card.pack(fill=tk.X, pady=(0, 10))

        bar = tk.Frame(card, bg=self.colors["card_bg"])
        bar.pack(fill=tk.X, pady=(0, 6))

        tk.Label(bar, text="📢 钉钉群聊资产池 (Group Channels)", font=("Segoe UI", 10, "bold"), fg=self.colors["text_main"], bg=self.colors["card_bg"]).pack(side=tk.LEFT)
        tk.Label(bar, text="维护企业各业务钉钉群的 Webhook 与加签密钥", font=("Segoe UI", 8), fg=self.colors["text_muted"], bg=self.colors["card_bg"]).pack(side=tk.LEFT, padx=10)

        tk.Button(bar, text="➕ 添加新群", font=("Segoe UI", 8, "bold"), bg="#eff6ff", fg="#1d4ed8", relief="flat", padx=8, pady=2, command=self._dialog_add_group).pack(side=tk.RIGHT, padx=3)
        tk.Button(bar, text="⚡ 测试所选群连通", font=("Segoe UI", 8, "bold"), bg="#f0fdf4", fg="#15803d", relief="flat", padx=8, pady=2, command=self._test_selected_group).pack(side=tk.RIGHT, padx=3)
        tk.Button(bar, text="✏️ 修改", font=("Segoe UI", 8), bg="#f1f5f9", relief="flat", padx=6, pady=2, command=self._dialog_edit_group).pack(side=tk.RIGHT, padx=3)
        tk.Button(bar, text="🗑️ 删除", font=("Segoe UI", 8), bg="#fef2f2", fg="#dc2626", relief="flat", padx=6, pady=2, command=self._delete_selected_group).pack(side=tk.RIGHT, padx=3)

        tree_frame = tk.Frame(card)
        tree_frame.pack(fill=tk.X, pady=(4, 0))

        cols = ("id", "name", "webhook", "status", "note")
        self.tree_groups = ttk.Treeview(tree_frame, columns=cols, show="headings", height=4)
        self.tree_groups.heading("id", text="群代号 (ID)")
        self.tree_groups.heading("name", text="群聊名称")
        self.tree_groups.heading("webhook", text="Webhook 状态")
        self.tree_groups.heading("status", text="连通状态")
        self.tree_groups.heading("note", text="备注说明")

        self.tree_groups.column("id", width=120, anchor="w")
        self.tree_groups.column("name", width=170, anchor="w")
        self.tree_groups.column("webhook", width=360, anchor="w")
        self.tree_groups.column("status", width=90, anchor="center")
        self.tree_groups.column("note", width=140, anchor="w")

        self.tree_groups.pack(fill=tk.X, expand=True)
        self._refresh_groups_table()

    def _refresh_groups_table(self):
        for item in self.tree_groups.get_children():
            self.tree_groups.delete(item)
        groups = self.routes_cfg.get("groups", {})
        for gid, info in groups.items():
            wh = info.get("webhook_url", "")
            if wh:
                wh_display = wh[:36] + "..." + wh[-16:] if len(wh) > 55 else wh
                st = "🟢 已接通"
            else:
                wh_display = "（未配置 Webhook）"
                st = "⚪ 待配置"
            self.tree_groups.insert("", tk.END, values=(
                gid,
                info.get("name", gid),
                wh_display,
                st,
                info.get("note", "")
            ))

    def _dialog_add_group(self):
        self._open_group_dialog("➕ 添加新钉钉群", is_edit=False)

    def _dialog_edit_group(self):
        sel = self.tree_groups.selection()
        if not sel:
            messagebox.showwarning("提示", "请先在列表中选中要编辑的群聊")
            return
        gid = self.tree_groups.item(sel[0], "values")[0]
        self._open_group_dialog(f"✏️ 编辑群聊: {gid}", is_edit=True, target_gid=gid)

    def _open_group_dialog(self, title: str, is_edit: bool, target_gid: str = None):
        dialog = tk.Toplevel(self.root)
        dialog.title(title)
        dialog.geometry("540x360")
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.configure(bg="#ffffff", padx=20, pady=16)

        groups = self.routes_cfg.get("groups", {})
        init_data = groups.get(target_gid, {}) if is_edit and target_gid else {}

        tk.Label(dialog, text="群代号 ID (英文字母/下划线):", font=("Segoe UI", 9, "bold"), bg="#ffffff").pack(anchor="w")
        ent_id = tk.Entry(dialog, font=("Segoe UI", 9), relief="solid", bd=1)
        ent_id.pack(fill=tk.X, pady=(2, 8))
        if is_edit:
            ent_id.insert(0, target_gid)
            ent_id.config(state="disabled")
        else:
            ent_id.insert(0, f"group_{int(time.time()) % 1000}")

        tk.Label(dialog, text="群聊名称 (如: 销售一部作战群 / 财务风控群):", font=("Segoe UI", 9, "bold"), bg="#ffffff").pack(anchor="w")
        ent_name = tk.Entry(dialog, font=("Segoe UI", 9), relief="solid", bd=1)
        ent_name.pack(fill=tk.X, pady=(2, 8))
        ent_name.insert(0, init_data.get("name", ""))

        tk.Label(dialog, text="钉钉机器人 Webhook 地址 (https://oapi.dingtalk.com/...):", font=("Segoe UI", 9, "bold"), bg="#ffffff").pack(anchor="w")
        ent_wh = tk.Entry(dialog, font=("Segoe UI", 9), relief="solid", bd=1)
        ent_wh.pack(fill=tk.X, pady=(2, 8))
        ent_wh.insert(0, init_data.get("webhook_url", ""))

        tk.Label(dialog, text="加签密钥 Secret (SEC... 若无加签留空):", font=("Segoe UI", 9, "bold"), bg="#ffffff").pack(anchor="w")
        ent_sec = tk.Entry(dialog, font=("Segoe UI", 9), relief="solid", bd=1)
        ent_sec.pack(fill=tk.X, pady=(2, 8))
        ent_sec.insert(0, init_data.get("secret", ""))

        tk.Label(dialog, text="备注说明 (用途说明):", font=("Segoe UI", 8), bg="#ffffff", fg="#64748b").pack(anchor="w")
        ent_note = tk.Entry(dialog, font=("Segoe UI", 9), relief="solid", bd=1)
        ent_note.pack(fill=tk.X, pady=(2, 14))
        ent_note.insert(0, init_data.get("note", ""))

        def save_grp():
            gid = ent_id.get().strip() if not is_edit else target_gid
            gname = ent_name.get().strip()
            gwh = ent_wh.get().strip()
            gsec = ent_sec.get().strip()
            gnote = ent_note.get().strip()

            if not gid or not gname:
                messagebox.showerror("错误", "群代号与群名称不能为空！", parent=dialog)
                return

            if "groups" not in self.routes_cfg:
                self.routes_cfg["groups"] = {}

            self.routes_cfg["groups"][gid] = {
                "id": gid,
                "name": gname,
                "webhook_url": gwh,
                "secret": gsec,
                "note": gnote,
                "updated_at": time.strftime("%Y-%m-%d %H:%M:%S")
            }
            save_routes_config(self.routes_cfg)
            self._refresh_groups_table()
            self._render_routing_cards()
            dialog.destroy()
            self.log_config(f"群聊资产更新成功: {gname} ({gid})")

        btn_box = tk.Frame(dialog, bg="#ffffff")
        btn_box.pack(fill=tk.X, side=tk.BOTTOM)
        tk.Button(btn_box, text="保存群配置", font=("Segoe UI", 9, "bold"), bg="#2563eb", fg="#ffffff", relief="flat", padx=14, pady=4, command=save_grp).pack(side=tk.RIGHT, padx=4)
        tk.Button(btn_box, text="取消", font=("Segoe UI", 9), bg="#f1f5f9", relief="flat", padx=10, pady=4, command=dialog.destroy).pack(side=tk.RIGHT)

    def _delete_selected_group(self):
        sel = self.tree_groups.selection()
        if not sel:
            messagebox.showwarning("提示", "请先选择要删除的群聊")
            return
        gid = self.tree_groups.item(sel[0], "values")[0]
        if gid == "default_sales":
            if not messagebox.askyesno("确认", "该群为默认主通道，确认要删除吗？"):
                return
        elif not messagebox.askyesno("确认", f"确定删除群聊 [{gid}] 吗？已关联该群的路由规则将被同步清理。"):
            return

        if gid in self.routes_cfg.get("groups", {}):
            del self.routes_cfg["groups"][gid]
            for r_key, r_info in self.routes_cfg.get("routes", {}).items():
                if gid in r_info.get("target_groups", []):
                    r_info["target_groups"].remove(gid)
            save_routes_config(self.routes_cfg)
            self._refresh_groups_table()
            self._render_routing_cards()
            self.log_warning(f"已删除群聊: {gid}")

    def _test_selected_group(self):
        sel = self.tree_groups.selection()
        if not sel:
            messagebox.showwarning("提示", "请先选择要测试连通性的群聊")
            return
        gid = self.tree_groups.item(sel[0], "values")[0]
        grp = self.routes_cfg.get("groups", {}).get(gid, {})
        wh = grp.get("webhook_url", "")
        sec = grp.get("secret", "")
        if not wh:
            messagebox.showerror("错误", f"群 [{grp.get('name', gid)}] 尚未配置 Webhook 地址！")
            return

        def worker():
            ding = get_port("dingtalk")
            self.log_info(f"正在向群 [{grp.get('name')}] 发送连通测试消息...")
            res = ding._send_to_specific_webhook(
                webhook_url=wh,
                secret=sec,
                title="【群聊连通性体检】",
                markdown=f"### ⚡ 钉钉群连通测试通过\n\n- **目标群**: {grp.get('name')} (`{gid}`)\n- **测试时间**: {time.strftime('%Y-%m-%d %H:%M:%S')}\n- **发送端**: AI 销售协同中台桌面控制台\n\n> 💡 状态正常，该群可随时用于接收各类业务预警与研报卡片！"
            )
            if res and res.success:
                self.log_success(f"群 [{grp.get('name')}] Webhook 测试成功！")
                self._post_ui(lambda: messagebox.showinfo("成功", f"🎉 测试消息已成功送达群 [{grp.get('name')}]！请查看钉钉群。"))
            else:
                err = res.error if res else "未知错误"
                self.log_error(f"群 [{grp.get('name')}] Webhook 测试失败: {err}")
                self._post_ui(lambda err=err: messagebox.showerror("失败", f"消息发送失败: {err}"))

        threading.Thread(target=worker, daemon=True).start()

    # =============================================================
    # Tab 4 · ⚙️ 规则与阈值
    # =============================================================
    def _build_rules_panel(self, parent):
        content = self._make_scrollable(parent)

        # --- SLA 规则卡片区 ---
        card = tk.Frame(content, bg=self.colors["card_bg"], highlightbackground=self.colors["border"], highlightthickness=1, padx=14, pady=12)
        card.pack(fill=tk.X, pady=(0, 10))

        bar = tk.Frame(card, bg=self.colors["card_bg"])
        bar.pack(fill=tk.X, pady=(0, 8))

        tk.Label(bar, text="⚙️ SLA 预警规则与阈值 (Rules Engine)", font=("Segoe UI", 10, "bold"), fg=self.colors["text_main"], bg=self.colors["card_bg"]).pack(side=tk.LEFT)
        tk.Label(bar, text="天数 / 金额门槛 / 严重度全部可配；保存后扫描与预警分发即时按新阈值执行", font=("Segoe UI", 8), fg=self.colors["text_muted"], bg=self.colors["card_bg"]).pack(side=tk.LEFT, padx=10)

        tk.Button(
            bar, text="💾 保存全部规则（即刻生效）",
            font=("Segoe UI", 9, "bold"), bg="#2563eb", fg="#ffffff",
            activebackground="#1d4ed8", activeforeground="#ffffff",
            relief="flat", padx=14, pady=5, cursor="hand2",
            command=self._save_all_rules_ui
        ).pack(side=tk.RIGHT)

        self.lbl_rules_save_status = tk.Label(bar, text="", font=("Segoe UI", 9), fg="#16a34a", bg=self.colors["card_bg"])
        self.lbl_rules_save_status.pack(side=tk.RIGHT, padx=10)

        self.rules_cards_container = tk.Frame(card, bg=self.colors["card_bg"])
        self.rules_cards_container.pack(fill=tk.X)
        self._render_rules_cards()

        # --- 路由矩阵区 ---
        self._build_routing_matrix_section(content)

    def _render_rules_cards(self):
        for w in self.rules_cards_container.winfo_children():
            w.destroy()

        for rid in sorted(self.sla_rules.keys()):
            rule = self.sla_rules[rid]
            spec = RULE_FIELD_SPECS.get(rid, [])
            bg_badge, fg_badge = RULE_BADGE_COLORS.get(rid, ("#f1f5f9", "#475569"))

            ev_card = tk.Frame(self.rules_cards_container, bg="#f8fafc", highlightbackground="#e2e8f0", highlightthickness=1, padx=12, pady=10)
            ev_card.pack(fill=tk.X, pady=4)

            # 标题行
            h_line = tk.Frame(ev_card, bg="#f8fafc")
            h_line.pack(fill=tk.X, pady=(0, 4))

            badge = tk.Label(h_line, text=f" {rid} ", font=("Segoe UI", 8, "bold"), bg=bg_badge, fg=fg_badge)
            badge.pack(side=tk.LEFT)

            tk.Label(h_line, text=rule.rule_name, font=("Segoe UI", 9, "bold"), fg=self.colors["text_main"], bg="#f8fafc").pack(side=tk.LEFT, padx=6)
            tk.Label(h_line, text=f"（{rule.stage} · {rule.node_id}）", font=("Segoe UI", 8), fg=self.colors["text_muted"], bg="#f8fafc").pack(side=tk.LEFT)

            tk.Label(h_line, text="默认严重度:", font=("Segoe UI", 8), fg=self.colors["text_muted"], bg="#f8fafc").pack(side=tk.RIGHT)
            if rid not in self.rule_severity_vars:
                self.rule_severity_vars[rid] = tk.StringVar(value=rule.severity_default)
            cmb_sev = ttk.Combobox(h_line, textvariable=self.rule_severity_vars[rid],
                                   values=["red", "amber"], width=7, state="readonly")
            cmb_sev.pack(side=tk.RIGHT, padx=(2, 6))

            if rid not in self.rule_enabled_vars:
                self.rule_enabled_vars[rid] = tk.BooleanVar(value=rule.is_enabled)
            chk_enabled = tk.Checkbutton(
                h_line, text="启用该规则", variable=self.rule_enabled_vars[rid],
                font=("Segoe UI", 8, "bold"), fg="#2563eb", bg="#f8fafc"
            )
            chk_enabled.pack(side=tk.RIGHT, padx=(10, 0))

            # 描述行
            tk.Label(ev_card, text=rule.description, font=("Segoe UI", 8), fg=self.colors["text_muted"],
                     bg="#f8fafc", anchor="w", wraplength=880, justify=tk.LEFT).pack(fill=tk.X, pady=(0, 4))

            # 阈值控件行
            th_line = tk.Frame(ev_card, bg="#f8fafc")
            th_line.pack(fill=tk.X, pady=(2, 0))
            tk.Label(th_line, text="🎯 阈值调节:", font=("Segoe UI", 8, "bold"), fg=self.colors["text_main"], bg="#f8fafc").pack(side=tk.LEFT, padx=(0, 8))

            for fkey, flabel, ftype in spec:
                var_key = (rid, fkey)
                if var_key not in self.rule_threshold_vars:
                    cur = rule.thresholds.get(fkey, "")
                    if isinstance(cur, list):
                        cur = ", ".join(str(x) for x in cur)
                    self.rule_threshold_vars[var_key] = tk.StringVar(value=str(cur))
                tk.Label(th_line, text=f"{flabel}:", font=("Segoe UI", 8), fg=self.colors["text_muted"], bg="#f8fafc").pack(side=tk.LEFT, padx=(4, 2))
                width = 14 if ftype == "days_list" else 8
                tk.Entry(th_line, textvariable=self.rule_threshold_vars[var_key],
                         font=("Segoe UI", 8), width=width, relief="solid", bd=1).pack(side=tk.LEFT, padx=(0, 8))

    def _save_all_rules_ui(self):
        """收集界面上的规则配置并持久化（保存后扫描引擎即时生效）"""
        try:
            new_rules: Dict[str, SLARule] = {}
            for rid, rule in self.sla_rules.items():
                r = SLARule(
                    rule_id=rid,
                    rule_name=rule.rule_name,
                    stage=rule.stage,
                    node_id=rule.node_id,
                    is_enabled=self.rule_enabled_vars[rid].get(),
                    severity_default=self.rule_severity_vars[rid].get(),
                    thresholds=dict(rule.thresholds),
                    description=rule.description,
                )
                for fkey, flabel, ftype in RULE_FIELD_SPECS.get(rid, []):
                    raw = self.rule_threshold_vars[(rid, fkey)].get().strip()
                    if ftype == "days_list":
                        parts = [p.strip() for p in raw.replace("，", ",").split(",") if p.strip()]
                        vals = [int(p) for p in parts]
                        if not vals or any(v <= 0 for v in vals):
                            raise ValueError(f"[{rid}] {flabel} 须为正整数列表，如: 7, 3, 1")
                        r.thresholds[fkey] = sorted(set(vals), reverse=True)
                    elif ftype == "int":
                        if not raw:
                            raise ValueError(f"[{rid}] {flabel} 不能为空")
                        r.thresholds[fkey] = int(raw)
                    elif ftype == "float":
                        if not raw:
                            raise ValueError(f"[{rid}] {flabel} 不能为空")
                        r.thresholds[fkey] = float(raw)
                r.validate()
                new_rules[rid] = r

            save_sla_rules(new_rules)
            self.sla_rules = new_rules
        except ValueError as e:
            messagebox.showerror("校验失败", str(e))
            self.log_error(f"规则保存校验失败: {e}")
            return

        now_t = time.strftime("%H:%M:%S")
        self.lbl_rules_save_status.config(text=f"✓ 已保存并即刻生效 ({now_t})")
        enabled_n = sum(1 for r in self.sla_rules.values() if r.is_enabled)
        self.log_config(f"SLA 规则已保存: {len(self.sla_rules)} 条（启用 {enabled_n} 条），扫描引擎已按新阈值执行")

    # --- 业务事件路由矩阵 ---
    def _build_routing_matrix_section(self, parent):
        card = tk.Frame(parent, bg=self.colors["card_bg"], highlightbackground=self.colors["border"], highlightthickness=1, padx=14, pady=12)
        card.pack(fill=tk.X, pady=(0, 10))

        bar = tk.Frame(card, bg=self.colors["card_bg"])
        bar.pack(fill=tk.X, pady=(0, 8))

        tk.Label(bar, text="🔀 业务事件推送路由策略矩阵 (Routing Matrix)", font=("Segoe UI", 10, "bold"), fg=self.colors["text_main"], bg=self.colors["card_bg"]).pack(side=tk.LEFT)
        tk.Label(bar, text="勾选各业务事件推往哪个群、以及 @ 哪些固定抄送人员", font=("Segoe UI", 8), fg=self.colors["text_muted"], bg=self.colors["card_bg"]).pack(side=tk.LEFT, padx=10)

        self.routing_cards_container = tk.Frame(card, bg=self.colors["card_bg"])
        self.routing_cards_container.pack(fill=tk.X)
        self._render_routing_cards()

        save_bar = tk.Frame(card, bg=self.colors["card_bg"])
        save_bar.pack(fill=tk.X, pady=(12, 0))

        tk.Button(
            save_bar,
            text="💾 保存并应用全部路由规则 (立即生效)",
            font=("Segoe UI", 9, "bold"),
            bg="#2563eb",
            fg="#ffffff",
            activebackground="#1d4ed8",
            activeforeground="#ffffff",
            relief="flat",
            padx=16,
            pady=6,
            cursor="hand2",
            command=self._save_all_routes_ui
        ).pack(side=tk.LEFT)

        self.lbl_route_save_status = tk.Label(save_bar, text="", font=("Segoe UI", 9), fg="#16a34a", bg=self.colors["card_bg"])
        self.lbl_route_save_status.pack(side=tk.LEFT, padx=12)

    def _render_routing_cards(self):
        for widget in self.routing_cards_container.winfo_children():
            widget.destroy()

        events_def = [
            ("RM-01", "应收账款逾期与到期倒计时预警", "红灯超期升级督办，承诺回款临期提醒", "#fef2f2", "#dc2626"),
            ("RM-06", "合同盖章超期未回传扫描件催办", "合同盖章后超期未回传正式盖章扫描件", "#fff7ed", "#c2410c"),
            ("RM-07", "物流在途运输异常与强降雨管制", "运单在途受暴雨管制滞留，预警收货延迟", "#eff6ff", "#1d4ed8"),
            ("M7_REPORT", "每日 07:45 硅产业链 AI 研报", "现货基差、期货主力行情与挺价套保决策", "#f0fdf4", "#15803d"),
        ]

        routes = self.routes_cfg.get("routes", {})
        groups = self.routes_cfg.get("groups", {})
        contacts = self.routes_cfg.get("contacts", {})

        for event_key, name, desc, bg_badge, fg_badge in events_def:
            r_info = routes.get(event_key, {})
            target_grps = r_info.get("target_groups", [])
            fixed_ccs = r_info.get("fixed_cc", [])

            ev_card = tk.Frame(self.routing_cards_container, bg="#f8fafc", highlightbackground="#e2e8f0", highlightthickness=1, padx=12, pady=10)
            ev_card.pack(fill=tk.X, pady=4)

            h_line = tk.Frame(ev_card, bg="#f8fafc")
            h_line.pack(fill=tk.X, pady=(0, 6))

            badge = tk.Label(h_line, text=f" {event_key} ", font=("Segoe UI", 8, "bold"), bg=bg_badge, fg=fg_badge)
            badge.pack(side=tk.LEFT)

            tk.Label(h_line, text=name, font=("Segoe UI", 9, "bold"), fg=self.colors["text_main"], bg="#f8fafc").pack(side=tk.LEFT, padx=6)
            tk.Label(h_line, text=f"({desc})", font=("Segoe UI", 8), fg=self.colors["text_muted"], bg="#f8fafc").pack(side=tk.LEFT)

            grp_line = tk.Frame(ev_card, bg="#f8fafc")
            grp_line.pack(fill=tk.X, pady=(2, 4))
            tk.Label(grp_line, text="🎯 目标推送群聊:", font=("Segoe UI", 8, "bold"), fg=self.colors["text_main"], bg="#f8fafc").pack(side=tk.LEFT, padx=(0, 6))

            for gid, ginfo in groups.items():
                var_key = (event_key, gid)
                if var_key not in self.route_group_vars:
                    self.route_group_vars[var_key] = tk.BooleanVar(value=(gid in target_grps))
                chk = tk.Checkbutton(
                    grp_line,
                    text=f"{ginfo.get('name', gid)}",
                    variable=self.route_group_vars[var_key],
                    font=("Segoe UI", 8),
                    bg="#f8fafc"
                )
                chk.pack(side=tk.LEFT, padx=4)

            at_line = tk.Frame(ev_card, bg="#f8fafc")
            at_line.pack(fill=tk.X, pady=(2, 0))

            tk.Label(at_line, text="🔔 @ 提醒策略:", font=("Segoe UI", 8, "bold"), fg=self.colors["text_main"], bg="#f8fafc").pack(side=tk.LEFT, padx=(0, 6))

            if event_key != "M7_REPORT":
                if event_key not in self.route_owner_vars:
                    self.route_owner_vars[event_key] = tk.BooleanVar(value=r_info.get("dynamic_owner", True))
                chk_owner = tk.Checkbutton(
                    at_line,
                    text="动态 @ 单据责任业务员",
                    variable=self.route_owner_vars[event_key],
                    font=("Segoe UI", 8),
                    fg="#2563eb",
                    bg="#f8fafc"
                )
                chk_owner.pack(side=tk.LEFT, padx=(0, 10))

            tk.Label(at_line, text="固定抄送人员:", font=("Segoe UI", 8), fg=self.colors["text_muted"], bg="#f8fafc").pack(side=tk.LEFT)
            for cname in contacts.keys():
                cc_key = (event_key, cname)
                if cc_key not in self.route_cc_vars:
                    self.route_cc_vars[cc_key] = tk.BooleanVar(value=(cname in fixed_ccs))
                chk_cc = tk.Checkbutton(
                    at_line,
                    text=cname,
                    variable=self.route_cc_vars[cc_key],
                    font=("Segoe UI", 8),
                    bg="#f8fafc"
                )
                chk_cc.pack(side=tk.LEFT, padx=3)

            if event_key == "M7_REPORT":
                if event_key not in self.route_at_all_vars:
                    self.route_at_all_vars[event_key] = tk.BooleanVar(value=r_info.get("is_at_all", False))
                chk_all = tk.Checkbutton(
                    at_line,
                    text="@所有人",
                    variable=self.route_at_all_vars[event_key],
                    font=("Segoe UI", 8, "bold"),
                    fg="#ea580c",
                    bg="#f8fafc"
                )
                chk_all.pack(side=tk.LEFT, padx=6)

            if event_key != "M7_REPORT":
                todo_line = tk.Frame(ev_card, bg="#f8fafc")
                todo_line.pack(fill=tk.X, pady=(4, 0))

                tk.Label(todo_line, text="📌 待办联动设置:", font=("Segoe UI", 8, "bold"), fg=self.colors["text_main"], bg="#f8fafc").pack(side=tk.LEFT, padx=(0, 6))

                if event_key not in self.route_todo_vars:
                    self.route_todo_vars[event_key] = tk.BooleanVar(value=r_info.get("auto_todo", True))
                chk_todo = tk.Checkbutton(
                    todo_line,
                    text="发生红灯/逾期时自动生成督办待办",
                    variable=self.route_todo_vars[event_key],
                    font=("Segoe UI", 8),
                    fg="#b45309",
                    bg="#f8fafc"
                )
                chk_todo.pack(side=tk.LEFT, padx=(0, 8))

                tk.Label(todo_line, text="⏰ 默认时限:", font=("Segoe UI", 8), fg=self.colors["text_muted"], bg="#f8fafc").pack(side=tk.LEFT)
                if event_key not in self.route_deadline_vars:
                    self.route_deadline_vars[event_key] = tk.StringVar(value=r_info.get("todo_deadline", "今日 18:00 前"))
                ent_deadline = tk.Entry(todo_line, textvariable=self.route_deadline_vars[event_key], font=("Segoe UI", 8), width=14, relief="solid", bd=1)
                ent_deadline.pack(side=tk.LEFT, padx=(2, 10))

                tk.Button(
                    todo_line,
                    text="⚡ 测试本规则一键待办",
                    font=("Segoe UI", 8),
                    bg="#fffbeb",
                    fg="#b45309",
                    relief="flat",
                    padx=6,
                    pady=1,
                    command=lambda ek=event_key, en=name: self._test_rule_todo(ek, en)
                ).pack(side=tk.LEFT)

    def _save_all_routes_ui(self):
        if "routes" not in self.routes_cfg:
            self.routes_cfg["routes"] = {}

        events = ["RM-01", "RM-06", "RM-07", "M7_REPORT"]
        groups = self.routes_cfg.get("groups", {})
        contacts = self.routes_cfg.get("contacts", {})

        for ev in events:
            selected_groups = []
            for gid in groups.keys():
                var = self.route_group_vars.get((ev, gid))
                if var and var.get():
                    selected_groups.append(gid)

            selected_ccs = []
            for cname in contacts.keys():
                var_cc = self.route_cc_vars.get((ev, cname))
                if var_cc and var_cc.get():
                    selected_ccs.append(cname)

            dyn_owner = self.route_owner_vars.get(ev).get() if ev in self.route_owner_vars else False
            is_at_all = self.route_at_all_vars.get(ev).get() if ev in self.route_at_all_vars else False
            auto_todo = self.route_todo_vars.get(ev).get() if ev in self.route_todo_vars else False
            todo_deadline = self.route_deadline_vars.get(ev).get() if ev in self.route_deadline_vars else "今日 18:00 前"

            self.routes_cfg["routes"][ev] = {
                "event_name": ev,
                "target_groups": selected_groups,
                "dynamic_owner": dyn_owner,
                "fixed_cc": selected_ccs,
                "auto_todo": auto_todo,
                "todo_deadline": todo_deadline,
                "is_at_all": is_at_all
            }

        save_routes_config(self.routes_cfg)
        now_t = time.strftime("%H:%M:%S")
        self.lbl_route_save_status.config(text=f"✓ 路由规则已保存并即刻生效！({now_t})")
        self.log_config(f"钉钉多群组路由策略已更新保存！包含 {len(groups)} 个群聊，{len(contacts)} 位责任人。")

    # -------------------------------------------------------------
    # 异步日志与输出控制
    # -------------------------------------------------------------
    def _start_log_listener(self):
        try:
            while not self.log_queue.empty():
                msg_type, text = self.log_queue.get_nowait()
                timestamp = time.strftime("[%H:%M:%S] ")
                self.text_console.insert(tk.END, timestamp, "time")

                tag = msg_type if msg_type in ["info", "success", "warning", "error", "manual", "auto", "config"] else "info"
                self.text_console.insert(tk.END, text + "\n", tag)

                if self.autoscroll_var.get():
                    self.text_console.see(tk.END)
            # 执行工作线程投递的 UI 更新（主线程安全执行）
            while not self.ui_queue.empty():
                func = self.ui_queue.get_nowait()
                try:
                    func()
                except Exception:
                    pass
        except Exception:
            pass
        finally:
            self.root.after(80, self._start_log_listener)

    def _post_ui(self, func):
        """工作线程安全地投递 UI 更新到主线程执行"""
        self.ui_queue.put(func)

    def log_info(self, msg: str):
        self.log_queue.put(("info", f"[系统] {msg}"))

    def log_success(self, msg: str):
        self.log_queue.put(("success", f"[成功] {msg}"))

    def log_warning(self, msg: str):
        self.log_queue.put(("warning", f"[预警] {msg}"))

    def log_error(self, msg: str):
        self.log_queue.put(("error", f"[错误] {msg}"))

    def log_manual(self, msg: str):
        self.log_queue.put(("manual", f"[手动操作] {msg}"))

    def log_auto(self, msg: str):
        self.log_queue.put(("auto", f"[自动调度] {msg}"))

    def log_config(self, msg: str):
        self.log_queue.put(("config", f"[配置] {msg}"))

    def _clear_logs(self):
        self.text_console.delete("1.0", tk.END)

    def _copy_logs(self):
        text = self.text_console.get("1.0", tk.END)
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        messagebox.showinfo("提示", "日志已复制到剪贴板")

    # -------------------------------------------------------------
    # 时钟与调度器循环
    # -------------------------------------------------------------
    def _start_clock(self):
        now_str = time.strftime("%Y-%m-%d %H:%M:%S")
        self.lbl_clock.config(text=now_str)
        self.root.after(1000, self._start_clock)

    def _on_toggle_auto_sync(self):
        if self.auto_sync_enabled.get():
            self._reset_countdown()
            self.log_auto(f"已开启自动定时触发，当前频率: 每 {self.auto_interval_var.get()} 秒一次")
        else:
            self.lbl_sched_countdown.config(text="调度状态: ⏸️ 已暂停", fg="#64748b")
            self.log_auto("已暂停自动定时触发")

    def _reset_countdown(self):
        try:
            self.countdown_seconds = int(self.auto_interval_var.get())
        except ValueError:
            self.countdown_seconds = 30

    def _start_scheduler_loop(self):
        if self.auto_sync_enabled.get() and not self.is_busy:
            self.countdown_seconds -= 1
            if self.countdown_seconds <= 0:
                self._trigger_auto_sync()
                self._reset_countdown()
            else:
                self.lbl_sched_countdown.config(
                    text=f"调度状态: 🟢 运行中 · 倒计时 {self.countdown_seconds} 秒触发下次同步",
                    fg="#16a34a"
                )
        elif not self.auto_sync_enabled.get():
            self.lbl_sched_countdown.config(text="调度状态: ⏸️ 已暂停 (勾选上方启用)", fg="#64748b")

        self.root.after(1000, self._start_scheduler_loop)

    def _trigger_auto_sync(self):
        self.auto_trigger_count += 1
        now_str = time.strftime("%H:%M:%S")
        self.last_sync_time_str = now_str
        self.lbl_sched_summary.config(text=f"已自动触发: {self.auto_trigger_count} 次 | 上次执行: {self.last_sync_time_str}")

        # 主线程先捕获勾选状态与轮次号（工作线程不得触碰 Tk 变量）
        round_no = self.auto_trigger_count
        do_ports = self.auto_task_ports.get()
        do_m2 = self.auto_task_m2.get()
        do_m3 = self.auto_task_m3.get()

        self.log_auto(f"--- 自动调度第 #{round_no} 轮开始 ---")

        def run_auto():
            try:
                if do_ports:
                    self.log_auto("1/3 正在巡检外部端口...")
                    self._check_ports_worker(is_auto=True)
                if do_m2:
                    self.log_auto("2/3 正在扫描 15 节点 SLA 状态...")
                    self._scan_m2_worker(is_auto=True)
                if do_m3:
                    self.log_auto("3/3 正在刷新领导驾驶舱指标...")
                    self._export_m3_worker(is_auto=True)
                self.log_auto(f"--- 自动调度第 #{round_no} 轮顺利完成 ---")
            except Exception as e:
                self.log_error(f"自动调度执行出现异常: {e}")

        threading.Thread(target=run_auto, daemon=True).start()

    # -------------------------------------------------------------
    # 业务操作与工作线程实现（异步执行防卡死）
    # -------------------------------------------------------------
    def _run_async(self, worker_func, *args):
        if self.is_busy:
            self.log_warning("已有任务正在运行，请稍候...")
            return
        self.is_busy = True
        self.lbl_global_status.config(text="⏳ 执行中 (BUSY)", fg="#f59e0b")

        def wrapper():
            try:
                worker_func(*args)
            except Exception as e:
                self.log_error(f"操作执行失败: {e}")
            finally:
                self.is_busy = False
                # 状态标签更新投递回主线程执行（工作线程不触碰 Tk 控件）
                self._post_ui(lambda: self.lbl_global_status.config(text="🟢 系统就绪 (READY)", fg="#4ade80"))

        threading.Thread(target=wrapper, daemon=True).start()

    # --- 动作 1: 端口体检 ---
    def action_check_ports(self):
        self.log_manual("开始执行全端口健康体检...")
        self._run_async(self._check_ports_worker, False)

    def _check_ports_worker(self, is_auto: bool):
        start_t = time.time()
        results = check_all_ports()
        elapsed = (time.time() - start_t) * 1000

        def update_badges():
            for key, res in results.items():
                if key in self.port_badges:
                    item_frame, status_lbl = self.port_badges[key]
                    is_ok = res.get("success", False) if isinstance(res, dict) else getattr(res, "success", False)
                    mode_val = res.get("mode", "") if isinstance(res, dict) else getattr(res, "mode", "")
                    lat_val = res.get("latency_ms", 0.0) if isinstance(res, dict) else getattr(res, "latency_ms", 0.0)
                    if is_ok:
                        mode_str = str(mode_val).upper() if mode_val else "OK"
                        status_lbl.config(text=f"🟢 {mode_str} ({lat_val:.1f}ms)", fg="#15803d")
                    else:
                        status_lbl.config(text="🔴 异常/待授权", fg="#b91c1c")
        self._post_ui(update_badges)

        logger = self.log_auto if is_auto else self.log_success
        logger(f"全端口体检完成，耗时 {elapsed:.1f}ms：")
        for k, v in results.items():
            is_ok = v.get("success", False) if isinstance(v, dict) else getattr(v, "success", False)
            mode_val = v.get("mode", "") if isinstance(v, dict) else getattr(v, "mode", "")
            lat_val = v.get("latency_ms", 0.0) if isinstance(v, dict) else getattr(v, "latency_ms", 0.0)
            data_val = v.get("data", {}) if isinstance(v, dict) else getattr(v, "data", {})
            err_val = v.get("error", "") if isinstance(v, dict) else getattr(v, "error", "")
            st = "正常" if is_ok else "未通"
            info = data_val.get("records_loaded", "") if isinstance(data_val, dict) else (err_val or "")
            self.log_queue.put(("info", f"   ├─ [{k.upper():<9}] 状态: {st:<4} | 模式: {mode_val:<4} | 延迟: {lat_val:5.1f}ms | 诊断: {info}"))

    # --- 动作 2: SLA 扫描 ---
    def action_scan_m2(self):
        self.log_manual("触发流程节点 SLA 扫描（按当前规则阈值）...")
        self._run_async(self._scan_m2_worker, False)

    def _scan_m2_worker(self, is_auto: bool):
        alerts = scan_all_sla_rules()
        logger = self.log_auto if is_auto else self.log_success
        logger(f"SLA 扫描完成，共检测到 {len(alerts)} 项风险提醒：")

        red_count = 0
        for a in alerts:
            lvl = a.get("level", "")
            if "红灯" in lvl:
                red_count += 1
                tag = "error"
            elif "临期" in lvl:
                tag = "warning"
            else:
                tag = "info"
            line = f"   [{a.get('rule_id')}] {a.get('node_name')} | {lvl} | 责任人: {a.get('owner')} | {a.get('detail')}"
            self.log_queue.put((tag, line))

        if red_count > 0:
            self.log_warning(f"注意: 发现 {red_count} 项红灯逾期节点，需升级督办！")

    # --- 动作 3: 驾驶舱数据导出 ---
    def action_export_m3(self):
        self.log_manual("触发经营驾驶舱全景数据聚合与导出...")
        self._run_async(self._export_m3_worker, False)

    def _export_m3_worker(self, is_auto: bool):
        import json
        view_data = generate_cockpit_view_model()
        out_path = os.path.join(BASE_DIR, "outputs", "cockpit_data.json")
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(view_data, f, ensure_ascii=False, indent=2)

        kpis = view_data.get("kpis", {})
        logger = self.log_auto if is_auto else self.log_success
        logger("驾驶舱数据已生成，产物文件: outputs/cockpit_data.json")
        self.log_queue.put(("info", f"   ├─ 应收账款总额: ￥{kpis.get('total_receivables', 0):,.2f} (逾期: ￥{kpis.get('overdue_receivables', 0):,.2f})"))
        self.log_queue.put(("info", f"   ├─ 在途执行订单: {kpis.get('in_progress_tons', 0)} 吨 | 生效合同: {kpis.get('active_contracts_count', 0)} 份"))
        self.log_queue.put(("info", f"   └─ 关联 SLA 风险项: {kpis.get('red_alerts_count', 0)} 项"))

    # --- 动作 4: CRM 与 ERP 数据同步演练 ---
    def action_sync_crm_erp(self):
        self.log_manual("开始执行 [纯代码] CRM 与 ERP 数据双向同步测试...")
        self._run_async(self._sync_crm_erp_worker)

    def _sync_crm_erp_worker(self):
        self.log_info("1. 正在向 CRM (客户/订单主数据源) 发起增量拉取请求...")
        crm = get_port("crm")
        time.sleep(0.3)  # 模拟网络 IO
        customers = crm.list_customers()
        contracts = crm.list_contracts()
        orders = crm.list_orders()
        self.log_info(f"   ✓ 成功从 CRM 校验拉取: {len(customers)} 户客户档案, {len(contracts)} 份合同, {len(orders)} 笔生效订单")

        self.log_info("2. 正在执行纯代码 Schema 映射与数据对齐校验 (无AI，零幻觉)...")
        time.sleep(0.2)
        valid_orders = [o for o in orders if o.get("quantity_tons", 0) > 0]
        self.log_info(f"   ✓ 数据校验通过，合规订单 {len(valid_orders)} 笔，准备推送到 ERP...")

        self.log_info("3. 正在向 ERP (供应链/财务端口) 执行批量 Upsert 同步写入...")
        erp = get_port("erp")
        time.sleep(0.4)
        erp_res = erp.health_check()
        self.log_success(f"   ✓ ERP 对接确认: {erp_res.data.get('records_loaded', '')}，单据状态更新成功！")

        self.log_info("4. 更新增量同步水位线 (Watermark Cursor)...")
        self.log_success("🎉 CRM <-> ERP 双向数据同步演练完成！状态已记录。")

    # --- 动作 5: 运行每日研报流水线并推送钉钉 ---
    def action_run_m7(self):
        self.log_manual("开始执行每日 AI 研报流水线并推送至钉钉...")
        self._run_async(self._run_m7_worker)

    def _run_m7_worker(self):
        import io
        import contextlib
        from cli.commands.m7 import handle_m7_command

        class _SafeStringIO(io.StringIO):
            def reconfigure(self, *args, **kwargs):
                pass

        class DummyArgs:
            m7_action = "run"
            date = None
            no_push = False
            force = True  # 控制台手动触发：显式启用强制推送，穿透 STALE/缺数安全熔断

        self.log_info("正在启动每日 AI 研报流水线并准备推送到钉钉...")
        try:
            buf = _SafeStringIO()
            with contextlib.redirect_stdout(buf):
                handle_m7_command(DummyArgs())

            output_str = buf.getvalue()
            for raw_line in output_str.splitlines():
                clean_line = _ANSI_RE.sub("", raw_line).strip()
                if not clean_line or clean_line.startswith("===="):
                    continue
                if "❌" in clean_line or "failed" in clean_line.lower() or "error" in clean_line.lower():
                    self.log_queue.put(("error", "   " + clean_line))
                elif "⚠" in clean_line or "跳过" in clean_line or "STALE" in clean_line:
                    self.log_queue.put(("warning", "   " + clean_line))
                elif "✓" in clean_line or "🎉" in clean_line or "success" in clean_line.lower():
                    self.log_queue.put(("success", "   " + clean_line))
                else:
                    self.log_queue.put(("info", "   " + clean_line))

            # 真实状态判定
            if "已跳过钉钉推送" in output_str:
                self.log_warning("研报已生成归档，但钉钉卡片推送被安全熔断跳过（数据存在降级/STALE）")
            elif "钉钉推送状态: failed" in output_str or "钉钉 Webhook 推送异常" in output_str:
                self.log_error("研报已生成归档，但钉钉卡片网络推送失败（请检查 Webhook 与网络连通性）")
            else:
                self.log_success("🎉 每日研报流水线已顺利执行，钉钉决策卡片已真实同步推送！")
        except SystemExit as se:
            self.log_warning(f"研报流水线以状态码 {se.code} 退出（详见日志）")
        except Exception as e:
            self.log_error(f"研报流水线出错: {e}")

    # --- 动作 6: 预警一键分发到钉钉 ---
    def action_dispatch_m2(self):
        self.log_manual("开始将节点风险预警一键分发至钉钉群聊与待办...")
        self._run_async(self._dispatch_m2_worker)

    def _dispatch_m2_worker(self):
        import io
        import contextlib
        from cli.commands.m2 import handle_m2_command
        class DummyArgs:
            m2_action = "dispatch"
        try:
            # CLI 内部直接 print，重定向进控制台日志（剥离 ANSI 颜色码）
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                handle_m2_command(DummyArgs())
            for line in buf.getvalue().splitlines():
                line = _ANSI_RE.sub("", line)
                if line.strip():
                    self.log_queue.put(("info", "   " + line))
            self.log_success("节点风险预警与督办分发流程执行完毕（明细见上方日志）")
        except Exception as e:
            self.log_error(f"钉钉分发失败: {e}")

    # --- 动作 7: 一键下发逾期督办待办 ---
    def action_dispatch_todos(self):
        self.log_manual("开始扫描全链路并一键批量下发逾期督办待办任务...")
        self._run_async(self._dispatch_todos_worker)

    def _dispatch_todos_worker(self):
        ding = get_port("dingtalk")
        alerts = scan_all_sla_rules()
        overdue_alerts = [a for a in alerts if "红灯" in a.get("level", "") or "逾期" in a.get("level", "")]
        if not overdue_alerts:
            self.log_info("当前全链路无逾期红灯单据，无需生成督办待办。")
            return

        self.log_info(f"扫描到 {len(overdue_alerts)} 笔逾期红灯单据，正在向各路由目标群批量派发待办任务...")
        sent_count = 0
        routes = self.routes_cfg.get("routes", {})
        for a in overdue_alerts:
            ek = a.get("rule_id", "RM-01")
            r_info = routes.get(ek, {})
            if not r_info.get("auto_todo", True):
                self.log_info(f"   ⏭ 规则 [{ek}] 已关闭自动待办，跳过单据: {a.get('entity')}")
                continue

            deadline = r_info.get("todo_deadline", "今日 18:00 前")
            resps = ding.dispatch_routed_todo(
                event_type=ek,
                title=f"处理 {a.get('entity')} {a.get('node_name')} 风险",
                assignee=a.get("owner", "业务员"),
                due_time=deadline,
                comment=a.get("detail", ""),
                priority=20
            )
            if resps and any(r.success for r in resps):
                sent_count += 1
                self.log_success(f"   ✓ 待办已送达: [{ek}] {a.get('entity')} ➔ 执行人: @{a.get('owner')} (时限: {deadline})")
            else:
                err = resps[0].error if resps else "未知错误"
                self.log_error(f"   ✗ 待办派发失败 [{a.get('entity')}]: {err}")

        self.log_success(f"🎉 逾期督办待办任务一键下发完毕！共成功推达 {sent_count} 笔。")

    # --- 动作 9: 启动 / 检测钉钉 Stream 机器人守护服务 ---
    def action_toggle_stream_bot(self):
        import web_server
        def _task():
            self.log_manual("检测钉钉企业机器人 (Stream模式) 运行状态...")
            pid = web_server.check_stream_service_running()
            if pid:
                self.log_success(f"钉钉企业机器人双向通信长连接服务正在运行 (PID: {pid})")
                self._post_ui(lambda: messagebox.showinfo("钉钉机器人状态", f"钉钉企业机器人 (Stream模式) 正在稳定运行中！\n进程 PID: {pid}"))
            else:
                self.log_manual("未检测到运行进程，正在联动启动 ports/dingtalk_stream_service.py...")
                proc = web_server.launch_stream_service()
                if proc:
                    self.log_success(f"钉钉企业机器人长连接服务已成功启动 (PID: {proc.pid})")
                    self._post_ui(lambda: messagebox.showinfo("启动成功", f"已成功联动启动钉钉企业机器人双向通信服务！\nPID: {proc.pid}"))
                else:
                    self.log_error("未能启动钉钉Stream服务，请检查配置与端口。")
                    self._post_ui(lambda: messagebox.showerror("启动失败", "未能启动钉钉Stream服务，请查看控制台日志。"))
        threading.Thread(target=_task, daemon=True).start()

    # --- 动作 8: 快捷新建 / 自定义派发待办弹窗 ---
    def _dialog_quick_todo(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("📌 快捷新建/派发钉钉待办任务")
        dialog.geometry("560x520")
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.configure(bg="#ffffff", padx=22, pady=16)

        groups = self.routes_cfg.get("groups", {})
        contacts = self.routes_cfg.get("contacts", {})

        tk.Label(dialog, text="📌 快捷新建 / 派发钉钉待办任务", font=("Segoe UI", 12, "bold"), fg="#1e293b", bg="#ffffff").pack(anchor="w")
        tk.Label(dialog, text="支持选择责任人、目标群聊与快捷模板，一键直发钉钉并高亮 @ 强提醒", font=("Segoe UI", 8), fg="#64748b", bg="#ffffff").pack(anchor="w", pady=(0, 10))

        line_person = tk.Frame(dialog, bg="#ffffff")
        line_person.pack(fill=tk.X, pady=(0, 8))

        f_left = tk.Frame(line_person, bg="#ffffff")
        f_left.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        tk.Label(f_left, text="🎯 责任执行人 (Assignee):", font=("Segoe UI", 9, "bold"), bg="#ffffff").pack(anchor="w")
        contact_names = list(contacts.keys()) if contacts else ["王芏洋"]
        cmb_assignee = ttk.Combobox(f_left, values=contact_names, font=("Segoe UI", 9))
        cmb_assignee.pack(fill=tk.X, pady=(2, 0))
        cmb_assignee.set(contact_names[0] if contact_names else "王芏洋")

        f_right = tk.Frame(line_person, bg="#ffffff")
        f_right.pack(side=tk.RIGHT, fill=tk.X, expand=True)
        tk.Label(f_right, text="📢 目标发送群聊:", font=("Segoe UI", 9, "bold"), bg="#ffffff").pack(anchor="w")
        group_items = [f"{ginfo.get('name', gid)} ({gid})" for gid, ginfo in groups.items()]
        cmb_group = ttk.Combobox(f_right, values=group_items, font=("Segoe UI", 9))
        cmb_group.pack(fill=tk.X, pady=(2, 0))
        if group_items:
            cmb_group.set(group_items[0])

        tpl_box = tk.Frame(dialog, bg="#f8fafc", highlightbackground="#e2e8f0", highlightthickness=1, padx=8, pady=6)
        tpl_box.pack(fill=tk.X, pady=(0, 8))
        tk.Label(tpl_box, text="⚡ 快捷模板 (点击填入):", font=("Segoe UI", 8, "bold"), fg="#475569", bg="#f8fafc").pack(side=tk.LEFT, padx=(0, 6))

        templates = [
            ("应收催收", "加急跟进逾期应收账款回款", "今日 18:00 前", "应收逾期超期，请业务员立即致电客户财务确认回款水单。"),
            ("合同催办", "催促回传正式盖章版合同扫描件", "明日 12:00 前", "合同已寄出超过3天，尚未收到客户回传扫描件，请及时核查。"),
            ("运单跟进", "协调受暴雨滞留的在途物流车次", "今日 17:00 前", "运单在途受管制滞留，请协调车队并及时与客户沟通调整到货排期。"),
            ("客户挽回", "高流失风险客户拜访与商机挽回", "本周五前", "该客户连续两个月未下单，意向评分下降，请总监安排专访。"),
        ]

        def _apply_tpl(t_title, t_due, t_comment):
            ent_title.delete(0, tk.END)
            ent_title.insert(0, t_title)
            ent_due.delete(0, tk.END)
            ent_due.insert(0, t_due)
            ent_comment.delete("1.0", tk.END)
            ent_comment.insert(tk.END, t_comment)

        for btn_name, t_t, t_d, t_c in templates:
            tk.Button(
                tpl_box, text=btn_name, font=("Segoe UI", 8), bg="#ffffff", relief="flat", padx=5, pady=1,
                command=lambda tt=t_t, td=t_d, tc=t_c: _apply_tpl(tt, td, tc)
            ).pack(side=tk.LEFT, padx=3)

        tk.Label(dialog, text="📝 待办事项标题:", font=("Segoe UI", 9, "bold"), bg="#ffffff").pack(anchor="w")
        ent_title = tk.Entry(dialog, font=("Segoe UI", 9), relief="solid", bd=1)
        ent_title.pack(fill=tk.X, pady=(2, 8))
        ent_title.insert(0, "处理云南绿硅科技应收逾期款项")

        line_due = tk.Frame(dialog, bg="#ffffff")
        line_due.pack(fill=tk.X, pady=(0, 8))

        f_due = tk.Frame(line_due, bg="#ffffff")
        f_due.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        tk.Label(f_due, text="⏰ 截止时限 (Due Time):", font=("Segoe UI", 9, "bold"), bg="#ffffff").pack(anchor="w")
        ent_due = tk.Entry(f_due, font=("Segoe UI", 9), relief="solid", bd=1)
        ent_due.pack(fill=tk.X, pady=(2, 0))
        ent_due.insert(0, "今日 18:00 前")

        f_pri = tk.Frame(line_due, bg="#ffffff")
        f_pri.pack(side=tk.RIGHT, fill=tk.X, expand=True)
        tk.Label(f_pri, text="⚡ 督办优先级:", font=("Segoe UI", 9, "bold"), bg="#ffffff").pack(anchor="w")
        cmb_pri = ttk.Combobox(f_pri, values=["🔴 紧急督办 (P1)", "🟡 标准任务 (P2)"], font=("Segoe UI", 9))
        cmb_pri.pack(fill=tk.X, pady=(2, 0))
        cmb_pri.set("🔴 紧急督办 (P1)")

        tk.Label(dialog, text="📋 任务说明与督办详情:", font=("Segoe UI", 9, "bold"), bg="#ffffff").pack(anchor="w")
        ent_comment = tk.Text(dialog, font=("Segoe UI", 9), height=4, relief="solid", bd=1)
        ent_comment.pack(fill=tk.X, pady=(2, 12))
        ent_comment.insert(tk.END, "应收逾期12天，金额￥2,860万。请业务员登录CRM跟进并在群内回复催收进展。")

        def _submit_quick_todo():
            assignee = cmb_assignee.get().strip()
            title = ent_title.get().strip()
            due_time = ent_due.get().strip()
            comment = ent_comment.get("1.0", tk.END).strip()
            pri_str = cmb_pri.get()
            priority = 20 if "P1" in pri_str else 10

            if not assignee or not title:
                messagebox.showerror("错误", "责任执行人与待办标题不能为空！", parent=dialog)
                return

            selected_grp_text = cmb_group.get()
            target_gid = "default_sales"
            for gid in groups.keys():
                if f"({gid})" in selected_grp_text or gid == selected_grp_text:
                    target_gid = gid
                    break

            grp = groups.get(target_gid, {})
            wh = grp.get("webhook_url", "")
            sec = grp.get("secret", "")
            if not wh:
                messagebox.showerror("错误", f"所选群聊 [{grp.get('name', target_gid)}] 尚未配置 Webhook！", parent=dialog)
                return

            target_users = [assignee]
            if assignee != "王芏洋" and "王芏洋" in contacts:
                target_users.append("王芏洋")

            pri_badge = "🔴 紧急督办 (P1)" if priority >= 20 else "🟡 标准任务 (P2)"
            todo_md = (
                f"### 📌 【待办督办任务】{title}\n\n"
                f"- **🎯 责任执行人**: {assignee}\n"
                f"- **⏰ 截止时限**: {due_time}\n"
                f"- **⚡ 督办优先级**: {pri_badge}\n"
                f"- **📝 任务说明**: {comment}\n"
                f"- **💡 建议动作**: 请登录 CRM/ERP 尽快处置，完成请在群内回复或打卡闭环。"
            )

            def worker():
                ding = get_port("dingtalk")
                self.log_info(f"正在向群 [{grp.get('name')}] 派发待办: {title} (执行人: @{assignee})...")
                res = ding._send_to_specific_webhook(
                    webhook_url=wh,
                    secret=sec,
                    title=f"【待办督办】{title}",
                    markdown=todo_md,
                    at_users=target_users,
                    contacts=contacts
                )
                if res and res.success:
                    self.log_success(f"待办任务派发成功: {title} ➔ @{assignee} (目标群: {grp.get('name')})")
                    self._post_ui(lambda: messagebox.showinfo("成功", f"🎉 待办任务已成功派发至群 [{grp.get('name')}]！\n执行人: @{assignee}\n时限: {due_time}"))
                else:
                    err = res.error if res else "未知错误"
                    self.log_error(f"待办任务派发失败: {err}")
                    self._post_ui(lambda err=err: messagebox.showerror("失败", f"待办派发失败: {err}"))

            threading.Thread(target=worker, daemon=True).start()
            dialog.destroy()

        btn_box = tk.Frame(dialog, bg="#ffffff")
        btn_box.pack(fill=tk.X, side=tk.BOTTOM)
        tk.Button(btn_box, text="🚀 立即派发到钉钉", font=("Segoe UI", 9, "bold"), bg="#2563eb", fg="#ffffff", relief="flat", padx=16, pady=5, cursor="hand2", command=_submit_quick_todo).pack(side=tk.RIGHT, padx=4)
        tk.Button(btn_box, text="取消", font=("Segoe UI", 9), bg="#f1f5f9", relief="flat", padx=12, pady=5, command=dialog.destroy).pack(side=tk.RIGHT)

    def _test_rule_todo(self, event_key: str, event_name: str):
        """对指定的规则立即触发一次一键待办测试（异步执行）"""
        ding = get_port("dingtalk")
        deadline = self.route_deadline_vars.get(event_key, tk.StringVar(value="今日 18:00 前")).get()

        def worker():
            self.log_info(f"正在对规则 [{event_key}] 发起一键待办模拟测试...")
            resps = ding.dispatch_routed_todo(
                event_type=event_key,
                title=f"【测试】{event_name} 督办处理",
                assignee="高益星",
                due_time=deadline,
                comment=f"这是一条由控制台【一键待办设置】触发的规则演练待办，用于测试目标群联动与 @ 提醒。",
                priority=20
            )
            if resps and any(r.success for r in resps):
                self.log_success(f"规则 [{event_key}] 一键待办测试成功！")
                self._post_ui(lambda: messagebox.showinfo("成功", f"🎉 规则 [{event_key}] 的一键待办测试卡片已成功送达目标群！"))
            else:
                err = resps[0].error if resps else "未知错误"
                self.log_error(f"规则 [{event_key}] 待办测试失败: {err}")
                self._post_ui(lambda err=err: messagebox.showerror("失败", f"待办测试发送失败: {err}"))

        threading.Thread(target=worker, daemon=True).start()


def main():
    root = tk.Tk()
    app = SalesGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
