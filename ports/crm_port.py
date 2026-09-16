# -*- coding: utf-8 -*-
"""
crm_port.py — 企业 CRM 端口适配器
对齐总体方案：CRM 是客户、合同、订单、应收的主数据源。
本端口统一向各业务子系统暴露数据访问与反向回填审计接口。
"""
import os
import time
from typing import Dict, Any, List, Optional
from ports.base import BaseConnector, PortResponse

MOCK_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "mock", "crm_data.json")

class CRMConnector(BaseConnector):
    def __init__(self, config: Dict[str, Any]):
        super().__init__("企业 CRM", config)

    def health_check(self) -> PortResponse:
        start_t = time.time()
        if self.is_mock():
            mock_data = self._load_mock_json(MOCK_FILE)
            cust_count = len(mock_data.get("customers", []))
            contract_count = len(mock_data.get("contracts", []))
            elapsed = (time.time() - start_t) * 1000
            return PortResponse(
                success=True,
                data={
                    "status": self.status,
                    "target": self.name,
                    "records_loaded": f"客户: {cust_count} 家 | 合同: {contract_count} 份 | 状态: 预设(Mock活跃)",
                    "endpoints": self.endpoints
                },
                mode="mock",
                latency_ms=elapsed
            )
        else:
            return PortResponse(
                success=False,
                error=f"CRM 远程网关 {self.base_url} 待企业 SSO 授权",
                mode="live",
                latency_ms=(time.time() - start_t) * 1000
            )

    def list_customers(self, tier: Optional[str] = None, owner: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        [标准节点映射: PRE-01 线索 / PRE-02 首次联系 / POST-03 复购维护]
        查询企业客户主数据清单及最新跟进状态
        """
        if self.is_mock():
            data = self._load_mock_json(MOCK_FILE).get("customers", [])
            if tier:
                data = [c for c in data if c.get("tier") == tier]
            if owner:
                data = [c for c in data if c.get("owner") == owner]
            return data
        # Live HTTP 调用预留
        return []

    def get_customer(self, customer_id: str) -> Optional[Dict[str, Any]]:
        """[标准节点映射: 基础档案支撑]"""
        customers = self.list_customers()
        for c in customers:
            if c.get("customer_id") == customer_id or c.get("short_name") == customer_id or c.get("name") == customer_id:
                return c
        return None

    def list_contracts(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        [标准节点映射: PRE-06 合同签订]
        端点: /api/crm/contracts，监控合同签订时间、盖章与扫描件回传
        """
        if self.is_mock():
            data = self._load_mock_json(MOCK_FILE).get("contracts", [])
            if status:
                data = [c for c in data if c.get("status") == status]
            return data
        return []

    def list_orders(self, node_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        [标准节点映射: SAL-01 订单下达]
        端点: /api/crm/orders，作为售中排产与交付 SLA 计时起算锚点
        """
        if self.is_mock():
            data = self._load_mock_json(MOCK_FILE).get("orders", [])
            if node_id:
                data = [o for o in data if o.get("node_id") == node_id]
            return data
        return []

    def list_receivables(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        [标准节点映射: POST-01 回款倒计时]
        端点: /api/crm/receivables，回款到期日与客户付款承诺监控
        """
        if self.is_mock():
            data = self._load_mock_json(MOCK_FILE).get("receivables", [])
            if status:
                data = [r for r in data if status in r.get("status", "")]
            return data
        return []

    def sync_back(self, entity_type: str, entity_id: str, field: str, value: Any, audit_user: str = "AI-System") -> PortResponse:
        """
        [跨节点通用反向回填]
        向 CRM 回填抽取要素（带审计轨迹），支持 M1 自动写入与人工确认入账
        """
        audit_record = {
            "entity_type": entity_type,
            "entity_id": entity_id,
            "field": field,
            "value": value,
            "audit_user": audit_user,
            "synced_at": time.strftime("%Y-%m-%d %H:%M:%S")
        }
        if self.is_mock():
            # Mock 模式下记录日志并返回成功
            return PortResponse(
                success=True,
                data={
                    "action": "mock_crm_sync",
                    "result": "回填成功（已记录审计流水）",
                    "record": audit_record
                },
                mode="mock"
            )
        else:
            return PortResponse(success=False, error="CRM 真实接口未接通", mode="live")
