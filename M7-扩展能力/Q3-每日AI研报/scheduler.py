# -*- coding: utf-8 -*-
"""
scheduler.py — M7 智能研报子系统后台定时守护进程
功能：
1. 后台轻量轮询，工作日 07:45 自动触发流水线（P2-10 整改：周末不执行）
2. 失败当天重试（可配置次数与间隔），成功后当天不再重复执行
3. 结构化失败状态记录到 logs/scheduler_failures.jsonl
"""
import os
import sys
import time
import json
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

from main import run_subsystem_pipeline

LOG_DIR = os.path.join(BASE_DIR, 'logs')


def _log_failure(record):
    os.makedirs(LOG_DIR, exist_ok=True)
    record['logged_at'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    with open(os.path.join(LOG_DIR, 'scheduler_failures.jsonl'), 'a', encoding='utf-8') as f:
        f.write(json.dumps(record, ensure_ascii=False, default=str) + '\n')


def start_daemon_scheduler():
    config_path = os.path.join(BASE_DIR, 'config', 'app_config.json')
    schedule_time = "07:45"
    workday_only = True
    max_retries = 3
    retry_interval_minutes = 10
    if os.path.exists(config_path):
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                cfg = json.load(f)
                sys_cfg = cfg.get('system', {})
                schedule_time = sys_cfg.get('schedule_time', '07:45')
                workday_only = sys_cfg.get('workday_only', True)
                max_retries = int(sys_cfg.get('max_retries', 3))
                retry_interval_minutes = int(sys_cfg.get('retry_interval_minutes', 10))
        except Exception:
            pass

    print(f"\n=======================================================")
    print(f"⏰ M7 智能研报定时守护进程已启动")
    print(f"📅 触发时间: {schedule_time}" + ("（仅工作日）" if workday_only else "（每天，含周末）"))
    print(f"🔁 失败重试: 当天最多 {max_retries} 次，间隔 {retry_interval_minutes} 分钟")
    print(f"💡 按 Ctrl+C 可停止守护进程")
    print(f"=======================================================\n")

    last_run_date = ""
    retry_count = 0

    while True:
        now = datetime.now()
        current_hm = now.strftime('%H:%M')
        today_str = now.strftime('%Y-%m-%d')

        # ★ P2-10 整改：周末不执行（周一照常覆盖周末数据，由采集窗口保证）
        if workday_only and now.weekday() >= 5:
            time.sleep(60)
            continue

        # 触发条件：到达时刻或已过时刻且当天尚未成功执行（解决"65秒错过当天不再触发"问题）
        if current_hm >= schedule_time and last_run_date != today_str:
            print(f"[{now.strftime('%Y-%m-%d %H:%M:%S')}] 触发每日研报流水线（第 {retry_count + 1} 次尝试）...")
            try:
                run_subsystem_pipeline()
                last_run_date = today_str
                retry_count = 0
                print("✅ 当日执行成功。")
            except SystemExit as e:
                # 数据门槛/校验主动阻断：计入失败并重试
                retry_count += 1
                _log_failure({'date': today_str, 'stage': 'pipeline_exit', 'code': int(str(e)) if str(e).isdigit() else None, 'retry': retry_count})
                print(f"❌ 流水线主动阻断(exit={e})，重试 {retry_count}/{max_retries}")
                if retry_count >= max_retries:
                    _log_failure({'date': today_str, 'stage': 'give_up', 'retry': retry_count})
                    print("⛔ 当日重试次数用尽，放弃今日执行（明日再试）。")
                    last_run_date = today_str
                    retry_count = 0
                else:
                    time.sleep(retry_interval_minutes * 60)
            except Exception as e:
                retry_count += 1
                _log_failure({'date': today_str, 'stage': 'exception', 'error': type(e).__name__ + ': ' + str(e)[:300], 'retry': retry_count})
                print(f"❌ 自动执行异常: {type(e).__name__}: {e}（重试 {retry_count}/{max_retries}）")
                if retry_count >= max_retries:
                    _log_failure({'date': today_str, 'stage': 'give_up', 'retry': retry_count})
                    print("⛔ 当日重试次数用尽，放弃今日执行（明日再试）。")
                    last_run_date = today_str
                    retry_count = 0
                else:
                    time.sleep(retry_interval_minutes * 60)
            else:
                time.sleep(60)
        else:
            time.sleep(15)

if __name__ == '__main__':
    start_daemon_scheduler()
