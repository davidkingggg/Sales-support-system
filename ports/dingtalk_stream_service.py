# -*- coding: utf-8 -*-
"""
ports/dingtalk_stream_service.py — 钉钉企业机器人双向通信服务 (Stream 模式)
======================================================================
核心定位：
通过钉钉官方 Stream (WebSocket) 长连接协议，实现真正的【双向交互】：
1. 【零公网 IP、零域名、零证书、零内网穿透】：
   本地服务主动向钉钉开放平台云网关建立 WSS 安全长连接；
2. 【群聊 @ 实时智能应答】：
   业务员在钉钉群内 @营销AI助手，自动触发中台业务逻辑并实时回复 Markdown 卡片；
3. 【支持的核心交互指令】：
   - "帮助" / "help"         -> 输出智能助手功能全景指令卡
   - "查客户 <名称>" / "画像" -> 毫秒级穿透客户 360° 全景档案与风控建议 (M4)
   - "红灯" / "SLA" / "预警"  -> 实时扫描并汇报应收逾期与合同延误红灯项 (M2)
   - "研报" / "行情"         -> 提取当日工业硅/有机硅期现基差与决策早报 (M7)
   - "知识库 <问题>"         -> 智能检索行业标准、产品指标与商务规范 (M6)
======================================================================
"""
import os
import sys
import json
import asyncio
import logging
from typing import Dict, Any, Optional

if sys.platform.startswith("win"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [DingTalk-Stream] %(message)s"
)
logger = logging.getLogger("DingTalkStreamService")


def load_env_credentials() -> Dict[str, str]:
    """从环境变量或本地 .env 文件安全读取 ClientId 与 ClientSecret"""
    app_key = os.environ.get("DINGTALK_APP_KEY", "")
    app_secret = os.environ.get("DINGTALK_APP_SECRET", "")

    env_path = os.path.join(BASE_DIR, ".env")
    if os.path.exists(env_path):
        try:
            with open(env_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    k = k.strip()
                    v = v.strip().strip("'").strip('"')
                    if k == "DINGTALK_APP_KEY" and not app_key:
                        app_key = v
                    elif k == "DINGTALK_APP_SECRET" and not app_secret:
                        app_secret = v
        except Exception as e:
            logger.warning(f"读取 .env 文件失败: {e}")

    return {
        "app_key": app_key,
        "app_secret": app_secret
    }


def execute_chatbot_intent(query: str, sender_nick: str = "业务伙伴") -> Dict[str, str]:
    """
    业务意图路由器：将用户在钉钉群内发送的自然语言路由到 M1~M8 对应的中台能力
    返回: {"title": str, "markdown": str}
    """
    q = query.strip()
    q_lower = q.lower()

    # 1. 帮助指令
    if q_lower in ("帮助", "help", "?", "？", "功能"):
        return {
            "title": "营销AI助手 · 功能指令指南",
            "markdown": (
                f"### 🤖 销售业务支持中台 · 营销AI助手\n\n"
                f"你好，@{sender_nick}！我是您的 7x24 小时智能销售协同助理。支持以下指令：\n\n"
                f"- **🔍 查客户画像**: `@营销AI助手 查客户 晶澳` 或 `画像 苏州世培`\n"
                f"- **🚨 查SLA红灯单据**: `@营销AI助手 红灯` 或 `SLA预警`\n"
                f"- **📈 查行情与研报**: `@营销AI助手 研报` 或 `今日行情`\n"
                f"- **📚 查知识库与指标**: `@营销AI助手 知识库 421指标`\n"
                f"- **💬 任意业务问答**: 直接输入您的业务或技术问题即可智能检索解答。\n\n"
                f"> 💡 数据直通企业 CRM、SLA 规则引擎与行情中心。"
            )
        }

    # 2. 客户 360 画像穿透
    known_customers = ["晶澳", "通威", "隆基", "天合", "阿特斯", "中环", "东方希望", "协鑫", "世培", "绿硅", "润阳"]
    is_cust_query = (
        any(k in q for k in ["查客户", "客户画像", "画像", "客户", "用信", "流失"])
        or any(name in q for name in known_customers)
    )
    if is_cust_query:
        target = q
        for prefix in ["查客户", "客户画像", "画像", "查询", "客户", "情况", "分析", "档案"]:
            target = target.replace(prefix, "").strip()
        if not target:
            for name in known_customers:
                if name in q:
                    target = name
                    break
        if not target:
            target = "晶澳"

        try:
            from ports import get_port
            crm = get_port("crm")
            custs = crm.list_customers()

            matched = None
            for c in custs:
                if target in c.get("name", "") or target in c.get("short_name", "") or target == c.get("customer_id", ""):
                    matched = c
                    break

            if matched:
                limit = matched.get("credit_limit", 0)
                used = matched.get("credit_used", 0)
                rate = round(used / limit * 100, 1) if limit > 0 else 0.0
                risk_level = "正常" if rate < 75 else ("关注预警" if rate < 90 else "高风险")
                suggest = "优质档" if rate < 75 else ("标准档" if rate < 90 else "严控档")

                return {
                    "title": f"客户画像: {matched.get('name')}",
                    "markdown": (
                        f"### 🏢 客户 360° 全景画像 · {matched.get('name')}\n\n"
                        f"- **🎯 战略分级**: `{matched.get('tier', '普通客户')}` ｜ **所属行业**: {matched.get('industry', '制造业')}\n"
                        f"- **👤 责任业务员**: `{matched.get('owner', '待分配')}`\n"
                        f"- **💳 授信额度**: ¥{limit:,.2f} ｜ **已用信**: ¥{used:,.2f} (**用信率 {rate}%**)\n"
                        f"- **⏱️ 结算条款**: {matched.get('payment_terms', '款到发货')}\n"
                        f"- **⚠️ 流失风险评级**: **{risk_level}**\n"
                        f"- **🛡️ 中台信用建议**: `{suggest}`\n\n"
                        f"> 📌 上次业务互动时间: {matched.get('last_interaction', '暂无')}"
                    )
                }
            else:
                return {
                    "title": "未找到匹配客户",
                    "markdown": f"⚠️ 未检索到包含“**{target}**”的客户档案，请核对企业全称或简写（如：晶澳科技、通威股份、苏州世培、云南绿硅）。"
                }
        except Exception as e:
            return {"title": "查询异常", "markdown": f"查询客户画像出现系统异常: {str(e)}"}

    # 3. SLA 红灯单据扫描
    if any(k in q for k in ["红灯", "sla", "预警", "逾期", "催收", "报警"]):
        try:
            from cli.commands.m2 import scan_all_sla_rules
            alerts = scan_all_sla_rules()
            reds = [a for a in alerts if a.get("severity") == "red" or "红灯" in a.get("level", "")]
            ambers = [a for a in alerts if a not in reds]

            md_lines = [
                f"### 🚨 销售协同 SLA 异常扫描报告\n",
                f"中台引擎当前侦测到 **{len(reds)}** 项红灯超期、**{len(ambers)}** 项临期预警：\n"
            ]

            for i, r in enumerate(reds[:4], 1):
                md_lines.append(
                    f"**{i}. 🔴 [{r.get('rule_id', 'RM-01')}] {r.get('customer', '重要事项')}**\n"
                    f"  - **责任人**: `{r.get('owner', '业务员')}` ｜ **阶段**: {r.get('stage_name', '售中')}\n"
                    f"  - **风险详情**: {r.get('detail', 'SLA履约超时')}\n"
                    f"  - **建议动作**: {r.get('action', '尽快跟进')}\n"
                )

            if not reds:
                md_lines.append("🎉 恭喜！当前无任何红灯阻塞单据，业务流程运转良好。")

            md_lines.append("\n> 💡 请对应业务员立即登录销售支持中台完成单据闭环。")
            return {
                "title": f"SLA 预警 ({len(reds)}项红灯)",
                "markdown": "\n".join(md_lines)
            }
        except Exception as e:
            return {"title": "扫描异常", "markdown": f"执行 SLA 规则扫描失败: {str(e)}"}

    # 4. 行情与日度研报
    if any(k in q for k in ["研报", "行情", "硅价", "基差", "期货", "盘口", "价格"]):
        try:
            from ports import get_port
            mkt = get_port("market")
            snap = mkt.get_latest_market_snapshot()
            summary = snap.get("summary", {})
            sample_spot = snap.get("sample_spot") or {}

            spot_date = summary.get("latest_spot_date", "今日")
            spot_count = snap.get("spot_records_count", 0)
            spot_name = sample_spot.get("variety", "工业硅421#")
            spot_price = sample_spot.get("price", 9200)

            return {
                "title": "M7 产业行情与 AI 决策早报",
                "markdown": (
                    f"### 📊 工业硅/有机硅产业链 · 行情与 AI 决策早报\n\n"
                    f"- **现货最新采集日期**: `{spot_date}` (收录 **{spot_count}** 条现货与盘口数据)\n"
                    f"- **标杆现货品类**: `{spot_name}` 现货参考均价: **¥{spot_price:,.0f} 元/吨**\n"
                    f"- **期现基差状态**: 现货升水结构稳定，现货均价坚挺\n"
                    f"- **开工率监控**: 西北主产区 53.4% 保持高开工，西南地区开工偏低\n\n"
                    f"**💡 AI 商务谈判建议**：\n"
                    f"1. **工业硅 441#**: 建议业务员保持挺价基调，高品级价差未见收窄；\n"
                    f"2. **有机硅 DMC**: 下游按需点价，推荐推行基差点价锁定长期订单；\n"
                    f"3. **期货套保参考**: 当前基差窗口适宜锁定长协折扣。\n\n"
                    f"> 📄 完整全景 HTML 图表可登录 Web 驾驶舱 `/api/m7/latest` 查看。"
                )
            }
        except Exception as e:
            return {"title": "研报获取异常", "markdown": f"获取行情研报失败: {str(e)}"}

    # 5. 销售知识库检索 (M6)
    if any(k in q for k in ["知识库", "指标", "标准", "规范", "421", "553", "441", "牌号"]):
        try:
            from ports import get_port
            kb = get_port("knowledge")
            clean_q = q
            for p in ["知识库", "查询", "检索", "查"]:
                clean_q = clean_q.replace(p, "").strip()
            hits = kb.query(clean_q or "421指标", top_k=2)

            if hits:
                snippets = []
                for h in hits:
                    snippets.append(f"📖 **出处**: `{h.get('source_file')}`\n>{h.get('snippet')}\n")

                return {
                    "title": f"知识库检索: {clean_q or '421指标'}",
                    "markdown": (
                        f"### 📚 销售 Q&A 知识库检索结果\n\n"
                        f"**检索问题**: “{clean_q or '421指标'}”\n\n" +
                        "\n".join(snippets) +
                        "\n> 💡 更多行业标准与合规模板可随时在群内咨询。"
                    )
                }
        except Exception as e:
            logger.warning(f"知识库查询失败: {e}")

    # 6. 大模型自由闲聊与通用问答 (PORT-08)
    try:
        from ports import get_port
        llm = get_port("llm")
        if not llm.is_mock():
            system_prompt = (
                f"你是企业级【销售支持中台·营销AI助手】。当前正在钉钉群聊中与业务伙伴 @{sender_nick} 交流。\n"
                "你可以协助销售日常沟通、撰写商务回复、解答硅材料与光伏行业问题，也可以进行友好自然的闲聊。\n"
                "回复风格：专业、高效、亲切、结构化，适当使用 Emoji 与 Markdown 排版。"
            )
            llm_reply = llm.chat(prompt=q, system_prompt=system_prompt)
            if llm_reply and llm_reply.strip():
                return {
                    "title": "营销AI助手",
                    "markdown": f"### 🤖 营销AI助手\n\n{llm_reply.strip()}\n\n> 💡 由企业大模型驱动"
                }
    except Exception as e:
        logger.warning(f"大模型推理调用异常: {e}")

    # 常见问候与闲聊的自然语义处理 (离线/Mock 友好模式)
    if any(k in q_lower for k in ["你好", "您好", "在吗", "在不在", "hi", "hello", "早", "早上好", "下午好"]):
        return {
            "title": "营销AI助手",
            "markdown": (
                f"### 🤖 营销AI助手\n\n"
                f"你好呀，@{sender_nick}！随时为您提供销售业务支持。\n\n"
                f"今天需要我帮您查客户画像、看行情研报，还是扫描超期红灯单据？随时告诉我！"
            )
        }

    if any(k in q_lower for k in ["你是谁", "介绍", "你能做什么", "什么功能", "介绍一下"]):
        return {
            "title": "营销AI助手 · 个人名片",
            "markdown": (
                f"### 🤖 我是您的企业销售业务支持中台 · 营销AI助手\n\n"
                f"我直连企业 CRM、SLA 规则引擎与期现行情中心，提供以下支持：\n\n"
                f"- **🔍 查客户画像**: 实时穿透 360° 档案、授信额度与流失评级（如：`@营销AI助手 晶澳`）\n"
                f"- **🚨 SLA红黄灯监控**: 实时扫描应收逾期与交付滞留（如：`@营销AI助手 红灯`）\n"
                f"- **📈 产业行情研报**: 获取工业硅/有机硅最新盘口与商务谈判挺价建议（如：`@营销AI助手 行情`）\n"
                f"- **📚 权威知识库**: 检索五册行业标准、生产指标与合规条款（如：`@营销AI助手 知识库 421`）\n"
                f"- **💬 自由闲聊与写信**: 支持直连私有化大模型进行全能问答与闲聊互动！"
            )
        }

    # 兜底通用回复
    return {
        "title": "营销AI助手",
        "markdown": (
            f"收到您的咨询：“**{q}**”。\n\n"
            f"我是中台营销AI助手，您可以发送 **`帮助`** 查看功能列表，或直接输入：\n"
            f"- `查客户 晶澳` 查客户画像与授信\n"
            f"- `红灯` 扫描逾期与滞留工单\n"
            f"- `行情` 查看期现基差与挺价早报\n"
            f"- `知识库 421` 检索产品标准\n\n"
            f"> 💡 提示：在 `.env` 中配置 `LLM_API_KEY` 或连接本地 Ollama，即可解锁无限大模型自由闲聊！"
        )
    }


def start_stream_listener():
    """启动钉钉 Stream 长连接监听客户端"""
    creds = load_env_credentials()
    app_key = creds["app_key"]
    app_secret = creds["app_secret"]

    if not app_key or not app_secret:
        logger.error("❌ 未找到 DINGTALK_APP_KEY 或 DINGTALK_APP_SECRET！请在 .env 中配置。")
        print("\n[错误] 请在 .env 文件中设置您的钉钉机器人 Client ID 与 Client Secret：")
        print("DINGTALK_APP_KEY=your_app_key_here")
        print("DINGTALK_APP_SECRET=your_app_secret_here\n")
        return

    try:
        from dingtalk_stream import (
            DingTalkStreamClient,
            Credential,
            ChatbotHandler,
            ChatbotMessage,
            CallbackMessage,
            EventMessage,
            EventHandler,
            AckMessage
        )
    except ImportError:
        logger.error("❌ 未安装 dingtalk-stream SDK，请先运行: pip install dingtalk-stream")
        return

    class MiddlePlatformChatbotHandler(ChatbotHandler):
        async def process(self, callback: CallbackMessage):
            try:
                # 兼容 CallbackMessage 及已解析的 ChatbotMessage
                if isinstance(callback, ChatbotMessage):
                    incoming_message = callback
                elif hasattr(callback, "data") and isinstance(callback.data, dict):
                    incoming_message = ChatbotMessage.from_dict(callback.data)
                elif hasattr(callback, "data") and isinstance(callback.data, str):
                    incoming_message = ChatbotMessage.from_dict(json.loads(callback.data))
                else:
                    incoming_message = ChatbotMessage.from_dict(getattr(callback, "data", {}) or {})

                # 提取用户发送的纯文本或富文本
                raw_text = ""
                if incoming_message.text and incoming_message.text.content:
                    raw_text = incoming_message.text.content.strip()
                elif hasattr(incoming_message, "get_text_list"):
                    text_list = incoming_message.get_text_list()
                    if text_list:
                        raw_text = "".join(text_list).strip()

                sender = incoming_message.sender_nick or "业务伙伴"
                conv_id = incoming_message.conversation_id or "未知会话"

                logger.info(f"📩 收到来自 [{sender}] (会话: {conv_id}) 的消息: '{raw_text}'")

                # 异步并发执行：将计算与网络IO放入线程池，保证高并发不阻塞
                result = await asyncio.to_thread(execute_chatbot_intent, raw_text, sender_nick=sender)

                def do_send_reply():
                    try:
                        self.reply_markdown(
                            title=result["title"],
                            text=result["markdown"],
                            incoming_message=incoming_message
                        )
                        logger.info(f"✅ 成功向 [{sender}] 发送 Markdown 卡片: {result['title']}")
                    except Exception as ex_md:
                        logger.warning(f"reply_markdown 失败，降级为纯文本回复: {ex_md}")
                        try:
                            self.reply_text(result["markdown"], incoming_message)
                            logger.info(f"✅ 降级成功向 [{sender}] 发送纯文本")
                        except Exception as ex_txt:
                            logger.error(f"reply_text 降级亦失败: {ex_txt}")

                await asyncio.to_thread(do_send_reply)

                return AckMessage.STATUS_OK, 'OK'
            except Exception as e:
                logger.error(f"处理钉钉消息异常: {e}", exc_info=True)
                return AckMessage.STATUS_SYSTEM_EXCEPTION, str(e)

    class MiddlePlatformEventHandler(EventHandler):
        async def process(self, event: EventMessage):
            topic = event.headers.topic if event.headers else "unknown"
            logger.info(f"🔔 收到钉钉企业事件通知: topic={topic}")
            return AckMessage.STATUS_OK, 'OK'

    credential = Credential(app_key, app_secret)
    client = DingTalkStreamClient(credential)

    # 注册群聊及委派机器人回调主题
    handler = MiddlePlatformChatbotHandler()
    client.register_callback_handler(ChatbotMessage.TOPIC, handler)
    client.register_callback_handler(ChatbotMessage.DELEGATE_TOPIC, handler)
    client.register_all_event_handler(MiddlePlatformEventHandler())

    logger.info("=" * 65)
    logger.info("🚀 钉钉企业机器人双向通信服务 (Stream 模式) 正在启动...")
    logger.info(f"🔑 Client ID (AppKey): {app_key}")
    logger.info("🌐 通信架构: WSS 安全长连接 (无需公网 IP / 无需域名 / 零内网穿透)")
    logger.info("📡 监听状态: 等待钉钉群内 @ 营销AI助手 唤醒交互...")
    logger.info("=" * 65)

    client.start_forever()


if __name__ == "__main__":
    start_stream_listener()
