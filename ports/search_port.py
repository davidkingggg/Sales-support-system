# -*- coding: utf-8 -*-
"""
ports/search_port.py — 全网实时智能搜索端口 (PORT-09)
基于 Tavily Search API，为中台与大模型提供：
1. 全网实时行业资讯与新闻深度检索 (Web Search RAG)
2. 搜索结果网页内容自动清洗与摘要提炼
3. 专为大模型打造的实时事实上下文 Prompt 注入
"""
import os
import time
import json
import logging
from typing import Dict, Any, List, Optional
import requests

from ports.base import BaseConnector, PortResponse

logger = logging.getLogger("SearchPort")


class SearchConnector(BaseConnector):
    def __init__(self, config: Dict[str, Any]):
        super().__init__("Tavily 全网智能搜索", config)
        self.api_url = config.get("base_url", "https://api.tavily.com/search")
        self.api_key = config.get("auth_token", "")
        self.timeout = config.get("timeout_seconds", 10)
        self.default_max_results = config.get("max_results", 5)

        # 优先读取 .env / 环境变量
        env_key = os.environ.get("TAVILY_API_KEY") or os.environ.get("SEARCH_API_KEY")
        if not env_key:
            env_file = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
            if os.path.exists(env_file):
                try:
                    with open(env_file, "r", encoding="utf-8") as f:
                        for line in f:
                            line = line.strip()
                            if line and not line.startswith("#") and "=" in line:
                                k, v = line.split("=", 1)
                                k, v = k.strip(), v.strip().strip("'").strip('"')
                                if k in ("TAVILY_API_KEY", "SEARCH_API_KEY") and v:
                                    env_key = v
                                    break
                except Exception:
                    pass

        if env_key and env_key != "YOUR_TAVILY_API_KEY":
            self.api_key = env_key
            self.mode = "live"

    def is_available(self) -> bool:
        """检查 API Key 是否已配置"""
        return bool(self.api_key and self.api_key.startswith("tvly-"))

    def health_check(self) -> PortResponse:
        """健康检查：验证 Tavily API 连通性与 Key 有效性"""
        start_t = time.time()
        if not self.is_available():
            elapsed = (time.time() - start_t) * 1000
            return PortResponse(
                success=True,
                data={
                    "status": "待配置",
                    "target": self.name,
                    "info": "Tavily API Key 尚未在 .env 中配置 (格式如 tvly-xxxx)。可访问 https://app.tavily.com 免费获取。"
                },
                mode="mock",
                latency_ms=elapsed
            )

        try:
            payload = {
                "api_key": self.api_key,
                "query": "ping",
                "max_results": 1
            }
            resp = requests.post(self.api_url, json=payload, timeout=5)
            elapsed = (time.time() - start_t) * 1000
            if resp.status_code == 200:
                return PortResponse(
                    success=True,
                    data={
                        "status": "在线",
                        "target": self.name,
                        "endpoint": self.api_url,
                        "info": "Tavily 全网智能搜索服务在线连接正常"
                    },
                    mode="live",
                    latency_ms=elapsed
                )
            else:
                return PortResponse(
                    success=False,
                    error=f"Tavily 校验失败 HTTP {resp.status_code}: {resp.text[:150]}",
                    mode="live",
                    latency_ms=elapsed
                )
        except Exception as e:
            elapsed = (time.time() - start_t) * 1000
            return PortResponse(
                success=False,
                error=f"网络请求异常: {str(e)}",
                mode="live",
                latency_ms=elapsed
            )

    def search(
        self,
        query: str,
        max_results: Optional[int] = None,
        search_depth: str = "basic",
        include_answer: bool = True
    ) -> Dict[str, Any]:
        """
        执行 Tavily 全网智能检索。
        :param query: 搜索关键词或问题
        :param max_results: 返回结果数量 (默认 5)
        :param search_depth: 'basic' (快速，适合即时应答) 或 'advanced' (深度挖掘)
        :param include_answer: 是否让 Tavily 返回 AI 提炼的直接答案
        :return: 结构化搜索结果字典
        """
        if not self.is_available():
            logger.warning("Tavily API Key 未配置，返回仿真检索提示")
            return {
                "query": query,
                "answer": "未配置 TAVILY_API_KEY，无法连接外网搜索。请在 .env 中设置 TAVILY_API_KEY=tvly-xxxx",
                "results": [],
                "is_mock": True
            }

        payload = {
            "api_key": self.api_key,
            "query": query,
            "search_depth": search_depth,
            "include_answer": include_answer,
            "max_results": max_results or self.default_max_results
        }

        try:
            start_t = time.time()
            resp = requests.post(self.api_url, json=payload, timeout=self.timeout)
            elapsed = time.time() - start_t
            logger.info(f"🌐 Tavily 搜索完成: '{query}', 耗时: {elapsed:.2f}s, 状态码: {resp.status_code}")

            if resp.status_code == 200:
                data = resp.json()
                data["is_mock"] = False
                data["latency_s"] = round(elapsed, 2)
                return data
            else:
                logger.error(f"Tavily 接口报错: {resp.status_code}, {resp.text[:200]}")
                return {
                    "query": query,
                    "error": f"HTTP {resp.status_code}: {resp.text[:200]}",
                    "results": [],
                    "is_mock": False
                }
        except Exception as e:
            logger.error(f"Tavily 搜索网络异常: {e}")
            return {
                "query": query,
                "error": str(e),
                "results": [],
                "is_mock": False
            }

    def format_search_context_for_llm(self, search_res: Dict[str, Any]) -> str:
        """
        将 Tavily 搜索结果格式化为供大模型阅读的高价值事实上下文
        """
        if not search_res or not search_res.get("results"):
            if search_res.get("answer"):
                return f"【互联网快速解答摘要】：\n{search_res['answer']}"
            return ""

        lines = ["【通过 Tavily 实时联网检索到的权威互联网事实】："]
        if search_res.get("answer"):
            lines.append(f"💡 核心综合摘要: {search_res['answer']}\n")

        lines.append("📰 权威网页报道详情：")
        for i, item in enumerate(search_res.get("results", [])[:5], start=1):
            title = item.get("title", "未命名网页")
            url = item.get("url", "")
            content = item.get("content", "").strip()
            if len(content) > 300:
                content = content[:300] + "..."
            lines.append(f"[{i}] 《{title}》\n    - 来源链接: {url}\n    - 网页事实: {content}")

        return "\n".join(lines)
