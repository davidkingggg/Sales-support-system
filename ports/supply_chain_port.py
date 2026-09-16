# -*- coding: utf-8 -*-
"""
supply_chain_port.py — 供应链端口适配器（ERP排产 / 物流在途 / 财务开票）
对齐总体方案 15 标准节点中的售中段数据来源：
- SAL-02 工厂排产 (ERP)
- SAL-04 在途跟踪 / SAL-05 到货签收 (物流)
- SAL-06 财务开票 (财务系统)
"""
import os
import time
from typing import Dict, Any, List, Optional
from ports.base import BaseConnector, PortResponse

MOCK_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "mock", "supply_chain_data.json")

class SupplyChainConnector(BaseConnector):
    def __init__(self, system_type: str, config: Dict[str, Any]):
        super().__init__(f"供应链-{system_type.upper()}", config)
        self.system_type = system_type.lower()

    def health_check(self) -> PortResponse:
        start_t = time.time()
        if self.is_mock():
            data = self._load_mock_json(MOCK_FILE)
            records = 0
            if self.system_type == "erp":
                records = len(data.get("production_orders", []))
            elif self.system_type == "logistics":
                records = len(data.get("logistics_trackings", []))
            elif self.system_type == "finance":
                records = len(data.get("invoices", []))

            return PortResponse(
                success=True,
                data={
                    "status": self.status,
                    "target": self.name,
                    "records_loaded": f"有效模拟单据: {records} 笔",
                    "mode": "mock"
                },
                mode="mock",
                latency_ms=(time.time() - start_t) * 1000
            )
        else:
            return PortResponse(
                success=False,
                error=f"{self.name} 真实网关 {self.base_url} 待接入",
                mode="live",
                latency_ms=(time.time() - start_t) * 1000
            )

    # 1. ERP 接口
    def list_production_orders(self, sales_order_no: Optional[str] = None) -> List[Dict[str, Any]]:
        data = self._load_mock_json(MOCK_FILE).get("production_orders", [])
        if sales_order_no:
            return [p for p in data if p.get("sales_order_no") == sales_order_no]
        return data

    # 2. 物流接口
    def list_logistics_trackings(self, only_exceptions: bool = False) -> List[Dict[str, Any]]:
        data = self._load_mock_json(MOCK_FILE).get("logistics_trackings", [])
        if only_exceptions:
            return [l for l in data if l.get("has_exception") is True]
        return data

    def get_waybill(self, waybill_no: str) -> Optional[Dict[str, Any]]:
        data = self.list_logistics_trackings()
        for w in data:
            if w.get("waybill_no") == waybill_no:
                return w
        return None

    # 3. 财务接口
    def list_invoices(self, contract_no: Optional[str] = None) -> List[Dict[str, Any]]:
        data = self._load_mock_json(MOCK_FILE).get("invoices", [])
        if contract_no:
            return [i for i in data if i.get("contract_no") == contract_no]
        return data
