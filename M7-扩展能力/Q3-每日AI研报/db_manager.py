# -*- coding: utf-8 -*-
"""
db_manager.py — M7 硅产业链本地非标现货与指标数据库管理 CLI 工具
用法：
  python db_manager.py --init     # 初始化本地现货/指标数据库并导入基线报价
  python db_manager.py --status   # 查看当前本地现货/指标数据库统计
  python db_manager.py --dump     # 打印今日已入库的非标现货与资讯明细
"""
import sys
import argparse
import json
from datetime import datetime

if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

from core.database import MarketDatabase

def main():
    parser = argparse.ArgumentParser(description="M7 硅产业链本地非标现货与指标数据库管理工具")
    parser.add_argument('--init', action='store_true', help='初始化本地 SQLite 数据库并导入现货与产业指标')
    parser.add_argument('--status', action='store_true', help='查看当前本地数据库健康度与统计信息')
    parser.add_argument('--dump', action='store_true', help='查看今日入库数据明细')
    parser.add_argument('--date', type=str, default=datetime.now().strftime('%Y-%m-%d'), help='指定日期 (YYYY-MM-DD)')

    args = parser.parse_args()
    db = MarketDatabase()

    if args.init:
        print("▶ 正在初始化本地非标现货与产业指标数据库...")
        inserted = db.bootstrap_spot_and_indicators()
        print(f"✓ 初始化完成！已成功灌入 {inserted} 条非标现货、上游成本与开工率记录。")
        stats = db.get_db_summary()
        print(json.dumps(stats, ensure_ascii=False, indent=2))
        return

    if args.status or (not args.init and not args.dump):
        print("\n=======================================================")
        print("📊 M7 硅产业链本地非标现货与指标数据库概览")
        print("（注：期货标准场内数据由公开 API 实时拉取，无需本地存库）")
        print("=======================================================")
        stats = db.get_db_summary()
        print(f"• 数据库文件: {stats['db_file']}")
        print(f"• 非标现货报价: {stats['spot_records_count']} 条 ({stats['spot_varieties_count']} 个品类，最新日期: {stats['latest_spot_date']})")
        print(f"• 行业与成本指标: {stats['indicators_count']} 条 ({stats['indicators_keys_count']} 类指标)")
        print(f"• 行业要闻资讯: {stats['news_count']} 条")
        print("=======================================================\n")
        return

    if args.dump:
        target_d = args.date
        print(f"\n▶ 打印 {target_d} 本地数据库非标现货与指标明细:")
        spots = db.get_spot_prices_by_date(target_d)
        print(f"  • 当日现货报价明细 ({len(spots)} 条):")
        for s in spots[:6]:
            print(f"    - {s['variety']} {s['spec']} ({s['region']}): 均价 {s['avg_price']} (来源: {s['source']})")
        
        si_op = db.get_indicator('si_op_rate', target_d)
        sf_op = db.get_indicator('sf_util_rate', target_d)
        lantan = db.get_indicator('lantan_shenmu', target_d, region='神木')
        print(f"  • 关键产业指标:")
        print(f"    - 工业硅开工率: {si_op['value']}% ({si_op['source']})" if si_op else "    - 工业硅开工率: 待更新")
        print(f"    - 硅铁产能利用率: {sf_op['value']}% ({sf_op['source']})" if sf_op else "    - 硅铁产能利用率: 待更新")
        print(f"    - 兰炭神木小料: {lantan['value']} 元/吨 ({lantan['source']})" if lantan else "    - 兰炭神木小料: 待更新")

        news = db.get_recent_news(limit=3)
        print(f"  • 最新资讯 ({len(news)} 条):")
        for n in news:
            print(f"    - [{n['source']} {n['published_date']}] {n['title']}")
        print()

if __name__ == '__main__':
    main()
