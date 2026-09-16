# -*- coding: utf-8 -*-
"""
ports/__init__.py — 外部集成端口工厂与注册中心
统领 PORT-01 ~ PORT-07 的生命周期、配置加载、健康检查与模式切换。
千问办公或其它上层系统均可通过统一的 get_port("crm" / "dingtalk" / ...) 进行安全调用。
"""
import os
import yaml
from typing import Dict, Any, List

from ports.base import BaseConnector, PortResponse
from ports.crm_port import CRMConnector
from ports.dingtalk_port import DingTalkConnector
from ports.supply_chain_port import SupplyChainConnector
from ports.market_port import MarketConnector
from ports.knowledge_port import KnowledgeConnector
from ports.llm_port import LLMConnector
from ports.search_port import SearchConnector

CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ports_config.yaml")

_CONNECTORS_CACHE: Dict[str, BaseConnector] = {}

def load_ports_config() -> Dict[str, Any]:
    if not os.path.exists(CONFIG_FILE):
        return {}
    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}

def get_port(name: str) -> BaseConnector:
    """
    根据端口名获取对应的适配器实例 (单例缓存)
    name 选项: crm | dingtalk | erp | logistics | finance | market | knowledge | llm | search
    """
    global _CONNECTORS_CACHE
    name_clean = name.lower().strip()
    if name_clean in _CONNECTORS_CACHE:
        return _CONNECTORS_CACHE[name_clean]

    full_cfg = load_ports_config()
    ports_cfg = full_cfg.get("ports", {})
    cfg = ports_cfg.get(name_clean, {})

    if name_clean == "crm":
        conn = CRMConnector(cfg)
    elif name_clean == "dingtalk":
        conn = DingTalkConnector(cfg)
    elif name_clean in ["erp", "logistics", "finance"]:
        conn = SupplyChainConnector(name_clean, cfg)
    elif name_clean == "market":
        conn = MarketConnector(cfg)
    elif name_clean == "knowledge":
        conn = KnowledgeConnector(cfg)
    elif name_clean in ["llm", "ai", "qwen"]:
        conn = LLMConnector(cfg)
    elif name_clean in ["search", "tavily", "web"]:
        conn = SearchConnector(cfg)
    else:
        conn = BaseConnector(name, cfg)

    _CONNECTORS_CACHE[name_clean] = conn
    return conn

def list_all_ports() -> List[Dict[str, Any]]:
    full_cfg = load_ports_config()
    ports_cfg = full_cfg.get("ports", {})
    result = []
    for k, v in ports_cfg.items():
        result.append({
            "key": k,
            "name": v.get("name", k),
            "status": v.get("status", "预设"),
            "mode": v.get("mode", "mock"),
            "endpoint": v.get("base_url") or v.get("mcp_endpoint") or "本地服务/公开API"
        })
    return result

def check_all_ports() -> Dict[str, Dict[str, Any]]:
    full_cfg = load_ports_config()
    ports_cfg = full_cfg.get("ports", {})
    results = {}
    for k in ports_cfg.keys():
        try:
            port = get_port(k)
            res = port.health_check()
            results[k] = res.to_dict()
        except Exception as e:
            results[k] = {
                "success": False,
                "error": f"端口初始化异常: {str(e)}",
                "mode": "unknown"
            }
    return results

def set_port_mode(name: str, mode: str) -> bool:
    """
    切换指定端口的运行模式 (mock <-> live)
    """
    if mode not in ["mock", "live"]:
        return False
    full_cfg = load_ports_config()
    if "ports" in full_cfg and name in full_cfg["ports"]:
        full_cfg["ports"][name]["mode"] = mode
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            yaml.safe_dump(full_cfg, f, allow_unicode=True, sort_keys=False)
        # 清除缓存
        if name in _CONNECTORS_CACHE:
            _CONNECTORS_CACHE[name].set_mode(mode)
        return True
    return False
