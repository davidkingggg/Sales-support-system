# -*- coding: utf-8 -*-
"""
ports/llm_port.py — 企业私有化部署通义千问大模型端口适配器 (PORT-08)
连接内网 vLLM 服务 (Qwen3.8-27B-FP8)，为系统提供：
1. 会议纪要/群聊智能要素抽取 (M1)
2. 市场行情智能决策与套保建议 (M7)
3. 销售业务技术指标 Q&A 与溯源 (M6)
4. 客户 360° 流失归因与画像建议 (M4)
"""
import os
import json
import time
import re
import urllib.request
import urllib.error
from typing import Dict, Any, List, Optional
from ports.base import BaseConnector, PortResponse


class LLMConnector(BaseConnector):
    def __init__(self, config: Dict[str, Any]):
        super().__init__("企业私有化通义千问", config)
        self.model = config.get("model", "Qwen3.8-27B-FP8")
        self.base_url = config.get("base_url", "http://127.0.0.1:8888/v1").rstrip("/")
        self.auth_token = config.get("auth_token", "YOUR_LLM_AUTH_TOKEN")
        self.timeout = config.get("timeout_seconds", 15)
        self.default_temperature = config.get("temperature", 0.3)
        self.default_max_tokens = config.get("max_tokens", 4096)

        # 优先读取 .env / 环境变量覆盖 (支持 Qwen, DeepSeek, OpenAI, Ollama 等)
        env_token = os.environ.get("LLM_API_KEY") or os.environ.get("OPENAI_API_KEY")
        env_url = os.environ.get("LLM_BASE_URL") or os.environ.get("OPENAI_BASE_URL")
        env_model = os.environ.get("LLM_MODEL") or os.environ.get("OPENAI_MODEL")

        env_file = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
        if os.path.exists(env_file):
            try:
                with open(env_file, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line and not line.startswith("#") and "=" in line:
                            k, v = line.split("=", 1)
                            k, v = k.strip(), v.strip().strip("'").strip('"')
                            if k in ("LLM_API_KEY", "OPENAI_API_KEY") and not env_token:
                                env_token = v
                            elif k in ("LLM_BASE_URL", "OPENAI_BASE_URL") and not env_url:
                                env_url = v
                            elif k in ("LLM_MODEL", "OPENAI_MODEL") and not env_model:
                                env_model = v
            except Exception:
                pass

        if env_token and env_token != "YOUR_LLM_AUTH_TOKEN":
            self.auth_token = env_token
            self.mode = "live"
        if env_url:
            self.base_url = env_url.rstrip("/")
            if "localhost" in self.base_url or "127.0.0.1" in self.base_url:
                self.mode = "live"
        if env_model:
            self.model = env_model

    def is_available(self) -> bool:
        """极速探针：探测大模型端点是否在线存活（带短时缓存，绝不卡死）"""
        if self.is_mock():
            return False
        now = time.time()
        if hasattr(self, "_last_check_t") and hasattr(self, "_last_available"):
            if now - self._last_check_t < 15:
                return self._last_available

        try:
            req = urllib.request.Request(
                f"{self.base_url}/models",
                headers={"Authorization": f"Bearer {self.auth_token}"}
            )
            with urllib.request.urlopen(req, timeout=1.5) as resp:
                ok = resp.status in (200, 204)
                self._last_check_t = now
                self._last_available = ok
                return ok
        except Exception:
            self._last_check_t = now
            self._last_available = False
            return False

    def health_check(self) -> PortResponse:
        """探针健康检查：探测内网 vLLM /v1/models 或轻量推理"""
        start_t = time.time()
        if self.is_mock():
            elapsed = (time.time() - start_t) * 1000 + 1.5
            return PortResponse(
                success=True,
                data={
                    "status": self.status,
                    "target": self.name,
                    "model": self.model,
                    "info": "Mock 本地仿真 LLM 通道运行正常"
                },
                mode="mock",
                latency_ms=elapsed
            )

        # Live 探测
        models_url = f"{self.base_url}/models"
        headers = {
            "Authorization": f"Bearer {self.auth_token}"
        }
        try:
            req = urllib.request.Request(models_url, headers=headers)
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                models = [m.get("id") for m in data.get("data", [])]
                elapsed = (time.time() - start_t) * 1000
                return PortResponse(
                    success=True,
                    data={
                        "status": "已接通 (在线)",
                        "target": self.name,
                        "model": self.model,
                        "available_models": models,
                        "context_window": "262,144 tokens (256K)",
                        "engine": "vLLM",
                        "endpoint": self.base_url
                    },
                    mode="live",
                    latency_ms=elapsed
                )
        except Exception as e:
            elapsed = (time.time() - start_t) * 1000
            return PortResponse(
                success=False,
                error=f"内网 Qwen 服务探测失败 ({self.base_url}): {str(e)}",
                mode="live",
                latency_ms=elapsed
            )

    def chat(self, prompt: str, system_prompt: Optional[str] = None, 
             temperature: Optional[float] = None, max_tokens: Optional[int] = None,
             bypass_thinking: bool = True) -> str:
        """
        单轮对话文本生成接口。
        针对本地部署的 Qwen 深度推理模型（QwQ/Qwen3.8 等），默认开启 bypass_thinking：
        通过 /v1/completions 预置 `<think>\n</think>\n`，规避冗余思考耗时，
        实现 1~3 秒级业务极速响应；若异常则回退标准 /v1/chat/completions 接口。
        """
        if self.is_mock():
            return f"[Mock LLM 回复] 针对您的问题：'{prompt[:30]}...'，本地通义千问模拟已完成推理分析。"

        # 快速检查端点是否可达，避免无效等待超时
        if not self.is_available():
            return ""
        if bypass_thinking:
            try:
                cmpl_url = f"{self.base_url}/completions"
                chatml_parts = []
                if system_prompt:
                    chatml_parts.append(f"<|im_start|>system\n{system_prompt}<|im_end|>")
                chatml_parts.append(f"<|im_start|>user\n{prompt}<|im_end|>")
                chatml_parts.append("<|im_start|>assistant\n<think>\n</think>\n")
                raw_prompt = "\n".join(chatml_parts)
                
                payload = {
                    "model": self.model,
                    "prompt": raw_prompt,
                    "temperature": temperature if temperature is not None else self.default_temperature,
                    "max_tokens": max_tokens if max_tokens is not None else min(self.default_max_tokens, 1000),
                    "stop": ["<|im_end|>", "<|endoftext|>"]
                }
                headers = {
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self.auth_token}"
                }
                req = urllib.request.Request(cmpl_url, data=json.dumps(payload).encode("utf-8"), headers=headers)
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    text = data["choices"][0].get("text", "")
                    if text and text.strip():
                        return text.strip()
            except Exception:
                # 出现网络或参数不兼容时平滑回退
                pass

        # 2. 回退标准 OpenAI /v1/chat/completions 接口
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.auth_token}"
        }
        
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature if temperature is not None else self.default_temperature,
            "max_tokens": max_tokens if max_tokens is not None else self.default_max_tokens
        }

        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers)
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            msg = data["choices"][0]["message"]
            content = msg.get("content")
            if content is None:
                # 兼容思考模式在极端截断下的输出
                content = msg.get("reasoning") or ""
            return content.strip()

    def chat_json(self, prompt: str, system_prompt: Optional[str] = None, max_tokens: Optional[int] = None) -> Any:
        """
        强制要求并解析 JSON 输出。针对 Qwen 推理模型预置 ```json 引导，实现秒级高精度结构化生成。
        """
        if self.is_mock():
            return []

        # 1. 优先尝试 /v1/completions + ChatML 闭合思考并预置 ```json
        try:
            cmpl_url = f"{self.base_url}/completions"
            sys_p = (system_prompt or "") + "\n【重要指令】必须严格输出合法 JSON 格式，禁止包含多余废话解释。"
            chatml_parts = []
            if sys_p:
                chatml_parts.append(f"<|im_start|>system\n{sys_p}<|im_end|>")
            chatml_parts.append(f"<|im_start|>user\n{prompt}<|im_end|>")
            chatml_parts.append("<|im_start|>assistant\n<think>\n</think>\n```json\n")
            raw_prompt = "\n".join(chatml_parts)
            
            payload = {
                "model": self.model,
                "prompt": raw_prompt,
                "temperature": 0.1,
                "max_tokens": max_tokens if max_tokens is not None else 1800,
                "stop": ["```", "<|im_end|>", "<|endoftext|>"]
            }
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.auth_token}"
            }
            req = urllib.request.Request(cmpl_url, data=json.dumps(payload).encode("utf-8"), headers=headers)
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                text = data["choices"][0].get("text", "").strip()
                if text:
                    for cand in (text, text + "}", text + "\n}", text + "]}", text + "\n]"):
                        try:
                            return json.loads(cand)
                        except Exception:
                            pass
                    match = re.search(r"(\[.*\]|\{.*\})", text, re.DOTALL)
                    if match:
                        try:
                            return json.loads(match.group(1))
                        except Exception:
                            pass
        except Exception:
            pass

        # 2. 回退通用 chat 流程与正则解析
        sys_p = (system_prompt or "") + "\n【重要指令】必须严格输出合法 JSON 格式，禁止包含任何 Markdown 代码块标签或多余解释。"
        raw = self.chat(prompt, system_prompt=sys_p, temperature=0.1, max_tokens=max_tokens if max_tokens is not None else 1800, bypass_thinking=True)
        
        # 清理 Markdown 代码块包裹
        cleaned = re.sub(r"^```(?:json)?\s*", "", raw.strip(), flags=re.MULTILINE)
        cleaned = re.sub(r"```$", "", cleaned.strip(), flags=re.MULTILINE).strip()
        
        try:
            return json.loads(cleaned)
        except Exception:
            match = re.search(r"(\[.*\]|\{.*\})", raw, re.DOTALL)
            if match:
                return json.loads(match.group(1))
            raise ValueError(f"大模型返回无法解析为 JSON: {raw[:200]}")

    def extract_tasks_from_memo(self, memo_text: str) -> List[Dict[str, Any]]:
        """
        专为 M1 会议纪要与群聊打造的智能要素抽取器
        深度对齐合盛硅业 15 标准业务阶段节点体系
        """
        system_prompt = """你是一个专业的合盛硅业销售台账信息抽取AI专家。
请从业务早会纪要、聊天记录或录音文本中，精准抽取出每一条待办工作任务。
必须将任务精准归类到合盛硅业全流程 15 个标准节点：
- 售前: PRE-01(潜客线索), PRE-02(首次建档), PRE-03(需求匹配), PRE-04(报价谈判), PRE-05(授信审批), PRE-06(合同签订)
- 售中: SAL-01(排产录入), SAL-02(预付款认领), SAL-03(质检出厂), SAL-04(在途发货交付), SAL-05(签收对账), SAL-06(尾款催收)
- 售后: POST-01(回款跟进), POST-02(客诉异常), POST-03(复购盘点)

返回格式必须为 JSON 列表，每个元素包含：
- owner: 责任人姓名（2-4个汉字）
- customer: 涉及客户/合作方名称（如无法识别填'内部业务'）
- task: 事项具体描述
- node_id: 节点代码（如 SAL-04）
- node_name: 节点名称（如 在途发货交付）
- urgency: 优先级（普通 / 中 / 高 / 紧急红灯）
- confidence: 置信度（0.80~0.99 浮点数）
"""
        return self.chat_json(prompt=memo_text, system_prompt=system_prompt)

    def generate_rag_qa(self, query: str, context_snippets: List[Dict[str, Any]]) -> str:
        """
        专为 M6 销售知识库打造的 RAG 智能问答提炼
        基于检索到的多篇权威片段，为业务人员生成专业干练、可直接用于客户商务/技术沟通的答复。
        """
        if self.is_mock():
            return f"[Mock RAG 回复] 根据知识库资料，针对“{query}”：牌号指标与商务技术参数均严格按 GB/T 2881 与企业标准执行。"

        context_text = ""
        for i, h in enumerate(context_snippets, 1):
            src = h.get("source_file", "未知文件")
            snippet = h.get("snippet", "")
            context_text += f"\n【资料片段 {i}】出处: {src}\n{snippet}\n"

        system_prompt = """你是一个合盛硅业销售技术与商务专家。
基于下方提供的公司权威资料片段，回答业务人员或客户的技术/商务咨询。
要求：
1. 条理分明，语言专业洗练，可直接作为标准话术发送给客户或新人学习；
2. 严禁臆造未经证实的参数或指标，所有关键指标必须与出处严格吻合；
3. 在回答末尾附上【💡 业务建议】或【📌 沟通要点】；
4. 严格遵守保密原则，绝不推算任何底线成本与敏感数据。"""

        user_prompt = f"咨询问题：{query}\n\n权威参考依据：\n{context_text}\n\n请针对该问题给出专业回答与沟通要点："
        return self.chat(prompt=user_prompt, system_prompt=system_prompt, temperature=0.2)

    def generate_m7_analysis(self, prompt_template: str, knowledge_base: str, facts_json_str: str) -> Dict[str, Any]:
        """
        专为 M7 每日 AI 研报打造的深度产业分析生成器
        按照《分析提示词 V2》+《硅产业术语与决策知识库》，基于当日 Facts 事实包生成结构化分析。
        """
        if self.is_mock():
            return {
                "version": "v2.0",
                "report_date": time.strftime("%Y-%m-%d"),
                "quick_read": {
                    "basis": "期现价差处于合理区间，现货保持升水结构。",
                    "ma": "均线稳固，多头排列。",
                    "price_lock_window": "锁价窗口开启，有利于锁定现货优惠。",
                    "collection_window": "常规账期监控中。"
                },
                "si_pattern": "工业硅供需处于阶段性平衡，现货维稳。",
                "si_strategy": "建议业务员保持挺价策略，按需锁价。",
                "sf_pattern": "硅铁供需平稳，成本端支撑坚挺。",
                "sf_strategy": "跟随盘面基差择机定价。",
                "decisions": [
                    {"variety": "工业硅 441#", "title": "【阶段挺价】", "basis": "现货均价支撑", "invalid": "跌破8400", "type": "normal"},
                    {"variety": "有机硅 DMC", "title": "【观望】", "basis": "下游按需采购", "invalid": "无", "type": "hold"},
                    {"variety": "硅铁 75#", "title": "【正常出货】", "basis": "钢招推进", "invalid": "钢招推迟", "type": "normal"},
                    {"variety": "期货套保 · 参考判断", "title": "【买保窗口】", "basis": "基差走强", "invalid": "基差转贴水", "type": "buy"}
                ],
                "certainty": {"facts_used": ["basis.value"], "unknowns": []}
            }

        system_prompt = f"""{prompt_template}

---
【参考知识底座】：
{knowledge_base}
"""
        user_prompt = f"请基于以下当日机读事实包 (analysis_facts)，严格按照上述 JSON Schema 和九条硬规则，输出合法的 JSON 产业研判分析：\n\n```json\n{facts_json_str}\n```"
        return self.chat_json(prompt=user_prompt, system_prompt=system_prompt, max_tokens=1800)
