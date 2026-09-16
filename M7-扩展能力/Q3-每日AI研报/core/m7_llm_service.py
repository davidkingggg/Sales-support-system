# -*- coding: utf-8 -*-
"""
core/m7_llm_service.py — M7 每日 AI 研报通义千问大模型生成与门禁集成服务
职责：
1. 读取当日 Facts 事实包，组装提示词与专业术语知识库；
2. 调度本地部署通义千问（Qwen3.8-27B-FP8）生成产业分析 JSON 草案；
3. 执行 analysis_gate 严格机检门禁（数值零编造、三要素、合规禁用词）；
4. 门禁通过则落盘 config/analysis_overlay.json，使 V2 分析段落即刻生效；
5. 门禁未过或内网离线时，优雅返回原因，平滑降级至 rules-v1 规则模板。
"""
import os
import sys
import json
from typing import Dict, Any, Tuple, Optional

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT_DIR = os.path.dirname(os.path.dirname(BASE_DIR))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

PROMPT_V2_FILE = os.path.join(BASE_DIR, "analysis", "分析提示词_v2.md")
KNOWLEDGE_FILE = os.path.join(BASE_DIR, "analysis", "硅产业术语与决策知识库.md")


def generate_v2_analysis_with_llm(facts: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], Optional[str], list]:
    """
    调度本地大模型自动生成 V2 分析并提交出报门禁。
    返回: (analysis_data_or_none, error_or_reason, warnings_list)
    """
    if not facts:
        return None, "事实包 (facts) 为空，无法调用大模型生成", []

    # 1. 检查 Prompt 模板与知识库文件
    if not os.path.exists(PROMPT_V2_FILE) or not os.path.exists(KNOWLEDGE_FILE):
        return None, "分析提示词 V2 或硅产业知识库文件缺失", []

    try:
        with open(PROMPT_V2_FILE, "r", encoding="utf-8") as f:
            prompt_template = f.read()
        with open(KNOWLEDGE_FILE, "r", encoding="utf-8") as f:
            knowledge_base = f.read()
    except Exception as e:
        return None, f"读取提示词资产异常: {e}", []

    # 2. 获取本地大模型端口
    try:
        from ports import get_port
        llm = get_port("llm")
    except Exception as e:
        return None, f"获取 LLM 端口适配器失败: {e}", []

    # 3. 序列化事实包
    facts_str = json.dumps(facts, ensure_ascii=False, indent=2)

    # 4. 调用通义千问大模型进行产业决策推导
    try:
        analysis = llm.generate_m7_analysis(
            prompt_template=prompt_template,
            knowledge_base=knowledge_base,
            facts_json_str=facts_str
        )
    except Exception as e:
        return None, f"本地通义千问大模型推理异常: {e}", []

    if not isinstance(analysis, dict):
        return None, f"大模型输出格式非法（非字典结构）", []

    # 5. 提交出报门禁校验 (analysis_gate)
    try:
        from core.analysis_gate import publish
        ok, errors, warnings, overlay_path = publish(analysis, facts)
        if not ok:
            err_msg = " ｜ ".join(errors[:4])
            return None, f"大模型草案出报门禁机检未通过: {err_msg}", warnings
        return analysis, None, warnings
    except Exception as e:
        return None, f"门禁校验流程执行异常: {e}", []
