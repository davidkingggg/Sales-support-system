# -*- coding: utf-8 -*-
"""
cli/commands/m7.py — M7 每日 AI 研报命令行桥接适配器
无缝连接并复用 M7-扩展能力/Q3-每日AI研报 原有核心引擎
"""
import os
import sys
from typing import Dict, Any

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
M7_DIR = os.path.join(ROOT_DIR, "M7-扩展能力", "Q3-每日AI研报")
if M7_DIR not in sys.path:
    sys.path.insert(0, M7_DIR)

from cli.ui import print_header, print_success, print_info, print_warning, print_json

def handle_m7_command(args):
    action = getattr(args, "m7_action", "run")

    if action == "run":
        target_date = getattr(args, "date", None)
        no_push = getattr(args, "no_push", False)
        force = getattr(args, "force", False)

        from main import run_subsystem_pipeline
        html_path = run_subsystem_pipeline(target_date=target_date, push_dingtalk=(not no_push), force=force)
        print_success(f"每日研报流水线执行完毕，报告位置: {html_path}")

    elif action == "status":
        from core.database import MarketDatabase
        db = MarketDatabase()
        stats = db.get_db_summary()

        if getattr(args, "json", False):
            print_json(stats)
            return

        print_header("每日研报 · 数据中心状态", f"数据库: {stats.get('db_file')}")
        print_info(f"现货报价库: {stats.get('spot_records_count')} 条 (最新日期: {stats.get('latest_spot_date')})")
        print_info(f"产业指标库: {stats.get('indicators_count')} 条 (覆盖品类: {stats.get('indicators_keys_count')} 种)")
        print_info(f"行业要闻库: {stats.get('news_count')} 条")

    elif action == "test-push":
        from main import main as m7_main
        sys.argv = ["main.py", "--test-push"]
        m7_main()

    elif action == "daemon":
        from scheduler import start_daemon_scheduler
        start_daemon_scheduler()
