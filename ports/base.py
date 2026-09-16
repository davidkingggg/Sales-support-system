# -*- coding: utf-8 -*-
"""
base.py — 外部集成端口抽象基类与连接协议
定义所有端口（CRM / 钉钉 / ERP / 物流 / 财务 / 行情）必须满足的统一行为：
1. 健康检查 (health_check)
2. 运行模式管理 (mock / live)
3. 统一结构化审计响应 (PortResponse)
"""
import os
import json
import time
from typing import Dict, Any, Optional

class PortResponse:
    def __init__(self, success: bool, data: Any = None, error: Optional[str] = None, mode: str = "mock", latency_ms: float = 0.0):
        self.success = success
        self.data = data
        self.error = error
        self.mode = mode
        self.latency_ms = latency_ms
        self.timestamp = time.strftime("%Y-%m-%d %H:%M:%S")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "mode": self.mode,
            "latency_ms": round(self.latency_ms, 2),
            "timestamp": self.timestamp,
            "data": self.data,
            "error": self.error
        }

class BaseConnector:
    def __init__(self, name: str, config: Dict[str, Any]):
        self.name = name
        self.config = config
        self.status = config.get("status", "预设")
        self.mode = config.get("mode", "mock")
        self.base_url = config.get("base_url", "")
        self.auth_token = config.get("auth_token", "")
        self.endpoints = config.get("endpoints", {})

    def is_mock(self) -> bool:
        return self.mode.lower() == "mock"

    def set_mode(self, mode: str):
        if mode in ["mock", "live"]:
            self.mode = mode

    def health_check(self) -> PortResponse:
        start_t = time.time()
        if self.is_mock():
            elapsed = (time.time() - start_t) * 1000 + 1.2
            return PortResponse(
                success=True,
                data={
                    "status": self.status,
                    "target": self.name,
                    "info": "Mock 本地仿真通道运行正常（预留端点随时可切换）"
                },
                mode="mock",
                latency_ms=elapsed
            )
        else:
            # 真实通道探测 (预留)
            return PortResponse(
                success=False,
                error=f"{self.name} 真实网关 {self.base_url} 尚未接通凭证授权",
                mode="live",
                latency_ms=(time.time() - start_t) * 1000
            )

    def _load_mock_json(self, file_path: str) -> Dict[str, Any]:
        if not os.path.exists(file_path):
            return {}
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            return {"error": f"加载 Mock 数据失败: {str(e)}"}
