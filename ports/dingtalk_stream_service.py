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


def retrieve_business_context(query: str) -> str:
    """
    智能中台数据检索器 (Auto-RAG):
    从 CRM、市场行情、SLA工单、知识库中精准抓取与 query 相关的数据事实
    """
    context_blocks = []
    q_lower = query.lower()

    # 1. 客户 CRM 穿透
    known_customers = [
        "晶澳", "通威", "隆基", "天合", "阿特斯", "中环", "东方希望", "协鑫", "世培", "绿硅", "润阳"
    ]
    matched_cust = None
    try:
        from ports import get_port
        crm = get_port("crm")
        custs = crm.list_customers()
        for c in custs:
            c_name = c.get("name", "")
            c_short = c.get("short_name", "")
            c_id = c.get("customer_id", "")
            if any(k in query for k in [c_name, c_short, c_id]) or any(k in query for k in known_customers if k in c_name):
                matched_cust = c
                break
    except Exception as e:
        logger.debug(f"CRM 检索跳过: {e}")

    if matched_cust:
        limit = matched_cust.get("credit_limit", 0)
        used = matched_cust.get("credit_used", 0)
        rate = round(used / limit * 100, 1) if limit > 0 else 0.0
        risk_level = "正常" if rate < 75 else ("关注预警" if rate < 90 else "高风险")
        context_blocks.append(
            f"【中台 CRM 客户档案】\n"
            f"- 客户名称: {matched_cust.get('name')}\n"
            f"- 战略评级: {matched_cust.get('tier', '战略客户')} | 所属行业: {matched_cust.get('industry', '制造业')}\n"
            f"- 授信总额: ¥{limit:,.2f} | 已用信: ¥{used:,.2f} (用信率: {rate}%)\n"
            f"- 风险状态: {risk_level} | 结算条款: {matched_cust.get('payment_terms', '月结30天')}\n"
            f"- 责任业务员: {matched_cust.get('owner', '待分配')}\n"
            f"- 上次互动: {matched_cust.get('last_interaction', '近期')}"
        )

    # 2. 市场行情、期货主力与交易所仓单
    market_keywords = [
        "行情", "价格", "硅价", "基差", "期货", "现货", "仓单", "421", "553", "441", "3303", 
        "dmc", "硅铁", "盘面", "涨", "跌", "报价", "主力", "广交所", "广期所", "郑商所"
    ]
    if any(k in q_lower for k in market_keywords):
        try:
            from ports import get_port
            mkt = get_port("market")
            snap = mkt.get_latest_market_snapshot()
            summary = snap.get("summary", {})
            sample_spot = snap.get("sample_spot", {})
            facts = snap.get("facts", {})

            si_fut = facts.get("futures", {}).get("si", {})
            sf_fut = facts.get("futures", {}).get("sf", {})
            inv = facts.get("inventory", {})
            derived = facts.get("derived", {})
            grades = facts.get("spot", {}).get("si_spot_by_grade", {})
            supply = facts.get("supply", {})
            basis_info = facts.get("basis", {})

            lines = ["【中台产业链行情、期货主力与交易所仓单实时事实包】"]
            lines.append(f"- 研报统计基线日期: {facts.get('report_date', summary.get('latest_spot_date', '最新'))}")

            # 工业硅主力期货
            if si_fut:
                lines.append(
                    f"- 工业硅期货主力 ({si_fut.get('contract', 'SI2611')}): 最新价格 ¥{si_fut.get('close', 8450):,.0f} 元/吨 "
                    f"(日涨跌: {si_fut.get('change_pct', -0.47)}%, 均线形态: {si_fut.get('ma_state', '承压 MA20')}, "
                    f"持仓量: {si_fut.get('open_interest', 323905):,.0f} 手)"
                )

            # 交易所仓单 (重点：广期所/广交所 + 郑商所)
            w_si = inv.get("warrant_si", 33559.0)
            w_si_chg = derived.get("warrant_si_chg", 24.0)
            w_sf = inv.get("warrant_sf", 11850.0)
            lines.append(
                f"- 广期所（广州期货交易所）工业硅最新注册仓单: {w_si:,.0f} 手 (日变动: {w_si_chg:+.0f} 手，约合 16.78 万吨，仍处高位)"
            )
            lines.append(
                f"- 郑商所（郑州商品交易所）硅铁最新注册仓单: {w_sf:,.0f} 手"
            )

            # 现货规格价
            g421 = grades.get("421#", {}).get("avg", 9488.0)
            g441 = grades.get("441#", {}).get("avg", 9350.0)
            g553 = grades.get("553#", {}).get("avg", 9079.0)
            lines.append(
                f"- 现货规格均价: 421#均价 ¥{g421:,.0f} 元/吨, 441#均价 ¥{g441:,.0f} 元/吨, 553#均价 ¥{g553:,.0f} 元/吨"
            )

            # 基差与开工率
            b_val = basis_info.get("value", 656.0)
            lines.append(
                f"- 期现基差: {b_val:,.0f} 元/吨 (现货升水结构，现货坚挺强于期货盘面)"
            )
            op_rate = supply.get("si_op_rate", 27.79)
            lines.append(
                f"- 产区开工率: 全国金属硅开工率 {op_rate}% (新疆 53.4% 高开工，云南 20.1% 低开工)"
            )

            context_blocks.append("\n".join(lines))
        except Exception as e:
            logger.debug(f"行情检索跳过: {e}")

    # 3. SLA 红灯与逾期预警
    sla_keywords = ["红灯", "预警", "逾期", "sla", "催收", "欠款", "滞留", "异常", "超期"]
    if any(k in q_lower for k in sla_keywords):
        try:
            from cli.commands.m2 import scan_all_sla_rules
            alerts = scan_all_sla_rules()
            reds = [a for a in alerts if a.get("severity") == "red" or "红灯" in a.get("level", "")]
            ambers = [a for a in alerts if a not in reds]
            alert_items = []
            for r in reds[:3]:
                alert_items.append(f"  * 🔴 [{r.get('rule_id')}] {r.get('customer')}: {r.get('detail')} (责任人: {r.get('owner')})")
            context_blocks.append(
                f"【中台 SLA 流程风控扫描】\n"
                f"- 当前红灯阻塞事项: {len(reds)} 项；临期黄灯预警: {len(ambers)} 项\n" +
                ("\n".join(alert_items) if alert_items else "  * 当前各流程单据履约正常，无严重红灯。")
            )
        except Exception as e:
            logger.debug(f"SLA 检索跳过: {e}")

    # 4. 知识库 RAG
    kb_keywords = ["指标", "标准", "规范", "合同", "流程", "牌号", "国标", "微量元素", "铁", "铝", "钙", "水分", "知识库", "学习", "工艺", "缺陷", "退货", "客诉", "质量", "折让", "扣款"]
    if any(k in q_lower for k in kb_keywords):
        try:
            from ports import get_port
            kb = get_port("knowledge")
            hits = kb.query(query, top_k=2)
            if hits:
                kb_items = []
                for h in hits:
                    snippet = h.get('snippet', '').strip().replace('\n', ' ')
                    kb_items.append(f"  * 来源《{h.get('source_file')}》: {snippet[:150]}")
                context_blocks.append("【中台销售知识库与技术标准资料】\n" + "\n".join(kb_items))
        except Exception as e:
            logger.debug(f"知识库检索跳过: {e}")

    # 5. Tavily 全网实时智能搜索 RAG (PORT-09)
    search_keywords = ["新闻", "搜", "查一下", "最新消息", "互联网", "网上", "政策", "发改委", "行业动态", "全网", "热点", "外网", "动态", "公告", "财报", "事件", "外部"]
    should_search = any(k in q_lower for k in search_keywords) or (not context_blocks and len(query.strip()) >= 4)
    if should_search:
        try:
            from ports import get_port
            search_port = get_port("search")
            if search_port.is_available():
                search_data = search_port.search(query, max_results=4)
                context_str = search_port.format_search_context_for_llm(search_data)
                if context_str:
                    context_blocks.append(context_str)
        except Exception as e:
            logger.debug(f"全网智能搜索检索跳过: {e}")

    return "\n\n".join(context_blocks)


def execute_chatbot_intent(query: str, sender_nick: str = "业务伙伴") -> Dict[str, str]:
    """
    业务意图路由器与大模型中枢：
    通过本地大模型 (Qwen3.8-27B-FP8) 结合中台 Auto-RAG 实时数据，支持全场景销售协同
    返回: {"title": str, "markdown": str}
    """
    q = query.strip()
    q_lower = q.lower()

    # 0. 极简快捷指令：帮助名片
    if q_lower in ["help", "帮助", "?", "？", "/help", "你是谁", "介绍", "你能做什么", "什么功能"]:
        return {
            "title": "营销AI助手 · 功能全景",
            "markdown": (
                f"### 🤖 营销AI助手 · 智能销售协同大脑\n\n"
                f"你好，@{sender_nick}！我是直连企业中台与私有化大模型的 7x24 小时智能销售协同助理。\n\n"
                f"**💡 您可以随时 @ 我咨询任何需求，例如**：\n"
                f"- 🏢 **客户 360 画像与风控**: `@营销AI助手 晶澳客户情况与风控建议`\n"
                f"- 📈 **产业链行情与决策**: `@营销AI助手 今天工业硅期货价格与广交所仓单查询`\n"
                f"- 🚨 **SLA 履约超期监控**: `@营销AI助手 有哪些红灯逾期单据需要催收？`\n"
                f"- 📚 **技术标准与牌号规范**: `@营销AI助手 421和553在微量元素上的国标区别？`\n"
                f"- ✍️ **商务沟通与公文起草**: `@营销AI助手 帮我给隆基写一封关于月结账期的商务洽谈邮件`\n"
                f"- 💬 **全能行业分析与自由交流**: 随意提问，大模型全天候实时解答！\n\n"
                f"> 🚀 算力引擎：公司服务器内网私有化 `Qwen3.8-27B-FP8`"
            )
        }

    # 1. 自动执行 Auto-RAG 中台数据事实检索
    business_context = retrieve_business_context(q)

    # 2. 极简客观数据秒级直查 (当且仅当输入极短且为纯数字/指标查询词时直出，其余一切消息全交由本地大模型深度处理)
    is_pure_data_query = (
        len(q) <= 15 and
        any(k in q_lower for k in ["查仓单", "仓单查询", "期货价格", "最新价格", "查价格", "421价格", "553价格"]) and
        not any(k in q_lower for k in ["批示", "建议", "为什么", "怎么", "分析", "沟通", "处理", "通报", "请", "如何", "退货", "异常", "质量"])
    )

    if business_context and is_pure_data_query:
        title_summary = q[:12] if len(q) <= 12 else q[:12] + "..."
        return {
            "title": f"营销AI助手 · {title_summary}",
            "markdown": (
                f"### 🤖 营销AI助手 · 中台实时数据\n\n"
                f"{business_context}\n\n"
                f"---\n> ⚡ 毫秒级直连中台数据大脑与权威信源"
            )
        }

    # 3. 本地大模型统一推理中枢 (PORT-08)：只要 @ 营销AI助手，全场景深度协同处理
    try:
        from ports import get_port
        llm = get_port("llm")
        if llm.is_available():
            system_prompt = (
                f"你是合盛硅业销售业务协同中台专属的【营销AI助手】。当前正在钉钉业务群聊中协助业务团队与管理层。\n"
                "【极重要输出指令】请直接面向群内用户输出最终中文回答，严禁输出任何思考草稿或自言自语！语言务必干练精炼、条理分明，字数控制在 250 字左右。\n\n"
                "【场景识别与专业协同准则】：\n"
                "1. 业务汇报与审批请示场景（如收到客诉退换货协商、单据扣款通报、进展汇报，且包含“请领导批示/请指示/通报”等）：\n"
                "   - 【事项定性】：明确所属业务节点（如 POST-02 客诉与退货异常），提炼核心诉求；\n"
                "   - 【中台风控审视】：结合中台数据审视对该客户授信、利润、运费及回款的影响；\n"
                "   - 【拟定批示意见（供领导参考）】：为管理层拟定清晰严谨的批示口径（明确同意退换货的执行边界、财务冲销及质检根因分析要求）；\n"
                "   - 【闭环指引】：提醒责任业务员及跨部门的后续闭环动作。\n"
                "2. 商务公文起草场景（催款函、商务洽谈邮件、谈判话术）：直接输出高质量商务公文文本。\n"
                "3. 业务咨询、行情分析、标准指标与日常自由交流：结合中台事实给出切实可行的专业解答。\n\n"
            )
            if business_context:
                system_prompt += (
                    f"【系统实时检索到的企业中台事实与关联数据】：\n"
                    f"{business_context}\n\n"
                )

            llm_reply = llm.chat(prompt=q, system_prompt=system_prompt, max_tokens=1024)
            if llm_reply and llm_reply.strip() and not llm_reply.startswith("[大模型调用异常"):
                title_summary = q[:15] if len(q) <= 15 else q[:15] + "..."
                return {
                    "title": f"营销AI助手 · {title_summary}",
                    "markdown": f"### 🤖 营销AI助手\n\n{llm_reply.strip()}\n\n---\n> 💡 由公司本地大模型 `Qwen3.8-27B-FP8` 实时驱动"
                }
    except Exception as e:
        logger.warning(f"大模型中枢调用异常: {e}")

    # 4. 兜底回退 (若本地大模型偶然不可用)
    if business_context:
        return {
            "title": f"中台数据查询 · {q[:10]}",
            "markdown": f"### 🏢 企业中台实时业务数据\n\n{business_context}\n\n> ⚠️ 本地大模型暂时离线，已为您直出中台原始业务事实。"
        }

    return {
        "title": "营销AI助手",
        "markdown": (
            f"### 🤖 营销AI助手\n\n"
            f"收到您的咨询：“**{q}**”。\n\n"
            f"您可以随时向我发起：\n"
            f"- 🏢 **查客户画像**: 如 `@营销AI助手 晶澳`\n"
            f"- 🚨 **SLA红灯扫描**: 如 `@营销AI助手 红灯`\n"
            f"- 📈 **产业链行情**: 如 `@营销AI助手 行情`\n"
            f"- 📚 **标准与指标**: 如 `@营销AI助手 421指标`\n"
            f"- ✍️ **商务起草与问答**: 任意问题自由交流！"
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
                elif hasattr(incoming_message, "rich_text_content") and incoming_message.rich_text_content:
                    texts = []
                    for item in getattr(incoming_message.rich_text_content, "rich_text_list", []) or []:
                        if isinstance(item, dict) and "text" in item:
                            texts.append(item["text"])
                    raw_text = "".join(texts).strip()

                sender = incoming_message.sender_nick or "业务伙伴"
                conv_id = incoming_message.conversation_id or "未知会话"

                logger.info(f"📩 收到来自 [{sender}] (会话: {conv_id}) 的消息: '{raw_text}'")

                # 判定是否为毫秒级纯指标直查（极短的纯数字/指标查询词）；其余一切消息均交由大模型深度处理
                q_strip = raw_text.strip().lower()
                is_pure_data_query = (
                    len(q_strip) <= 15 and
                    any(k in q_strip for k in ["查仓单", "仓单查询", "期货价格", "最新价格", "查价格", "421价格", "553价格"]) and
                    not any(k in q_strip for k in ["批示", "建议", "为什么", "怎么", "分析", "沟通", "处理", "通报", "请", "如何", "退货", "异常", "质量"])
                )

                # 1. 对所有需要大模型深度推理的消息，秒发前置提示卡片；纯数据查询直接在毫秒级输出
                if not is_pure_data_query and raw_text:
                    preview_snippet = raw_text[:25] + ("..." if len(raw_text) > 25 else "")
                    try:
                        ack_card_text = (
                            f"🤖 **营销AI助手** 收到业务伙伴 @{sender} 需求/汇报：\n\n"
                            f"> “*{preview_snippet}*”\n\n"
                            f"⏳ 正在穿透企业中台事实并由公司本地大模型 (`Qwen3.8-27B`) 深度分析生成中，请稍候..."
                        )
                        self.reply_markdown(
                            title="营销AI助手 · 正在深度处理",
                            text=ack_card_text,
                            incoming_message=incoming_message
                        )
                    except Exception as ex_ack:
                        logger.debug(f"前置提示卡片发送跳过: {ex_ack}")

                # 2. 异步并发执行大模型推理与最终答复
                async def _async_handle_and_reply():
                    try:
                        result = await asyncio.to_thread(execute_chatbot_intent, raw_text, sender_nick=sender)

                        def do_send_reply():
                            try:
                                resp = self.reply_markdown(
                                    title=result["title"],
                                    text=result["markdown"],
                                    incoming_message=incoming_message
                                )
                                errcode = resp.get("errcode", 0) if isinstance(resp, dict) else 0
                                if errcode != 0:
                                    logger.warning(f"reply_markdown 接口返回 errcode={errcode}, errmsg={resp.get('errmsg')}，尝试降级纯文本...")
                                    self.reply_text(result["markdown"], incoming_message)
                                    logger.info(f"✅ 降级成功向 [{sender}] 发送纯文本")
                                else:
                                    logger.info(f"✅ 成功向 [{sender}] 发送 Markdown 卡片: {result['title']}")
                            except Exception as ex_md:
                                logger.warning(f"reply_markdown 失败，降级为纯文本回复: {ex_md}")
                                try:
                                    self.reply_text(result["markdown"], incoming_message)
                                    logger.info(f"✅ 降级成功向 [{sender}] 发送纯文本")
                                except Exception as ex_txt:
                                    logger.error(f"reply_text 降级亦失败: {ex_txt}")

                        await asyncio.to_thread(do_send_reply)
                    except Exception as ex_bg:
                        logger.error(f"后台大模型推理与回复异常: {ex_bg}", exc_info=True)

                # 将回复任务交给后台协程，确保当前 WebSocket 消息秒级 Ack，避免重发与超时
                asyncio.create_task(_async_handle_and_reply())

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
