# -*- coding: utf-8 -*-
"""
market_port.py — 市场行情数据端口适配器
对齐总体方案：市场行情平台已连接真实数据（期货日K、现货、开工率、龙虎榜）。
将 M7 底层能力作为 PORT-06 统一对外提供。
"""
import os
import sys
import time
from typing import Dict, Any, Optional
from ports.base import BaseConnector, PortResponse

# 引入 M7 core 模块
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
M7_CORE_DIR = os.path.join(ROOT_DIR, "M7-扩展能力", "Q3-每日AI研报")
if M7_CORE_DIR not in sys.path:
    sys.path.insert(0, M7_CORE_DIR)

class MarketConnector(BaseConnector):
    def __init__(self, config: Dict[str, Any]):
        super().__init__("市场行情数据中心", config)
        self.status = "已接通"
        self.mode = "live"

    def health_check(self) -> PortResponse:
        start_t = time.time()
        try:
            from core.database import MarketDatabase
            db = MarketDatabase()
            summary = db.get_db_summary()
            elapsed = (time.time() - start_t) * 1000
            return PortResponse(
                success=True,
                data={
                    "status": self.status,
                    "target": self.name,
                    "sources": self.config.get("sources", []),
                    "db_summary": summary,
                    "info": "期货公开盘口+本地现货SQLite数据链路通畅"
                },
                mode="live",
                latency_ms=elapsed
            )
        except Exception as e:
            return PortResponse(
                success=False,
                error=f"行情数据库连接异常: {str(e)}",
                mode="live",
                latency_ms=(time.time() - start_t) * 1000
            )

    def get_latest_market_snapshot(self) -> Dict[str, Any]:
        """
        获取最新期货盘口、交易所仓单与关键现货报价全量事实快照
        """
        import json
        from core.database import MarketDatabase
        db = MarketDatabase()
        summary = db.get_db_summary()
        latest_date = summary.get("latest_spot_date")
        latest_spots = db.get_spot_prices_by_date(latest_date, variety="工业硅") if latest_date else []

        facts = {}
        facts_path = os.path.join(M7_CORE_DIR, "data", "analysis_facts_latest.json")
        if os.path.exists(facts_path):
            try:
                with open(facts_path, "r", encoding="utf-8") as f:
                    facts = json.load(f)
            except Exception:
                pass

        return {
            "spot_records_count": len(latest_spots),
            "summary": summary,
            "sample_spot": latest_spots[0] if latest_spots else None,
            "facts": facts
        }
