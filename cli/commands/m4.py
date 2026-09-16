# -*- coding: utf-8 -*-
"""
cli/commands/m4.py — M4 客户画像与流失预警子命令
对齐《客户画像实现方案 V1.0》：
1. 客户分层（战略 / 重点 / 潜力 / 观察 / 挽留）
2. 客户 360 卡片（历史订单、应收账龄、互动频率、履约节点）
3. 两个专项模型：
   - 流失预警模型（采购滑动环比下滑 + 互动停滞）
   - 信用建议模型（合规严守 P3 红线，仅输出建议档位与依据摘要，不泄露公式）
"""
import os
import re
import json
import datetime
from typing import List, Dict, Any, Optional
from ports import get_port
from cli.ui import print_header, print_table, print_json, print_success, print_warning, print_error, print_info, c, Colors

# ── 分层口径（对齐《客户画像实现方案 V1.0》§4.1：五级 + 权重 40/25/20/15）──────
TIERS = ["战略", "重点", "潜力", "观察", "挽留"]
UNTIRED = "未分层"
TIER_WEIGHTS = {"scale": 0.40, "trend": 0.25, "relation": 0.20, "risk": 0.15}
# 得分 → 层级（≥85 战略 / ≥70 重点 / ≥55 潜力 / ≥40 观察 / 其余 挽留）
TIER_BANDS = [(85.0, "战略"), (70.0, "重点"), (55.0, "潜力"), (40.0, "观察"), (0.0, "挽留")]
MARGIN_SCORE = {"高": 100.0, "中": 65.0, "低": 35.0}
RISK_SCORE = {"正常": 100.0, "关注预警": 55.0, "高风险": 10.0}

# P3 合规红线：授信额度/已用额度等明文本模块任何输出与接口一律不外露
P3_DROP_FIELDS = ("credit_limit", "credit_used")

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def canon_tier(raw: Any) -> str:
    """把 '战略客户' / '战略档' / '战略' 归一为 '战略'；无法识别归入未分层。"""
    s = str(raw or "").strip()
    for t in TIERS:
        if s.startswith(t):
            return t
    return UNTIRED if s else UNTIRED


def normalize_tier_arg(raw: Any) -> Optional[str]:
    """命令行 --tier 取值归一；all/空 → None（不过滤）；非法值 → 返回 None 并由调用方判错。"""
    s = str(raw or "").strip()
    if s in ("", "all", "全部", "ALL"):
        return None
    if s.startswith(UNTIRED):
        return UNTIRED
    t = canon_tier(s)
    return t if t in TIERS else None


def current_quarter(today: Optional[datetime.date] = None) -> str:
    d = today or datetime.date.today()
    return f"{d.year}Q{(d.month - 1) // 3 + 1}"


def _clamp(v: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, v))


def score_portrait(p: Dict[str, Any]) -> Dict[str, Any]:
    """四维加权评分 → 建议层级（规则透明，明细随清单交付，不做黑箱）。"""
    scale = 0.60 * _clamp(p.get("annual_volume_tons", 0) / 15000.0 * 100) \
        + 0.40 * MARGIN_SCORE.get(p.get("margin_tier", "中"), 65.0)
    trend = _clamp((p.get("volume_trend_pct", 0.0) + 50.0) / 70.0 * 100)
    relation = 0.50 * _clamp(p.get("interaction_count_30d", 0) / 20.0 * 100) \
        + 0.50 * _clamp(p.get("inquiry_conversion_pct", 0.0))
    risk = 0.70 * _clamp(p.get("payment_punctuality_pct", 0.0)) \
        + 0.30 * RISK_SCORE.get(p.get("churn_risk_level", "正常"), 100.0)

    total = round(scale * TIER_WEIGHTS["scale"] + trend * TIER_WEIGHTS["trend"]
                  + relation * TIER_WEIGHTS["relation"] + risk * TIER_WEIGHTS["risk"], 1)
    suggested = next(name for floor, name in TIER_BANDS if total >= floor)

    # §4.1 附加规则：流失预警高风险（L2 红）直接建议降至"挽留"，但仍走确认流
    override = p.get("churn_risk_level") == "高风险"
    if override:
        suggested = "挽留"
    return {
        "score": total,
        "suggested_tier": suggested,
        "override": "流失预警高风险 → 建议层级降至挽留" if override else "",
        "breakdown": {
            "规模(40%)": round(scale, 1),
            "趋势(25%)": round(trend, 1),
            "关系(20%)": round(relation, 1),
            "风险(15%)": round(risk, 1),
        },
    }


def tier_counts(portraits: List[Dict[str, Any]]) -> Dict[str, int]:
    """五层级 + 未分层 的计数（保证各层之和恒等于总数，供自洽校验）。"""
    counts = {t: 0 for t in TIERS}
    counts[UNTIRED] = 0
    for p in portraits:
        counts[p.get("tier_canonical", UNTIRED)] = counts.get(p.get("tier_canonical", UNTIRED), 0) + 1
    return counts


def list_portraits(crm) -> List[Dict[str, Any]]:
    out = []
    for base in crm.list_customers():
        p = get_customer_portrait(base["customer_id"])
        if p:
            out.append(p)
    return out

# 样例客户丰富指标画像数据（对齐 M4 三层模型中 12 家仿真客户基线）
MOCK_PORTRAIT_METRICS = {
    "CUST-1001": {
        "annual_volume_tons": 12000,
        "volume_trend_pct": 8.5,
        "margin_tier": "高",
        "interaction_count_30d": 18,
        "days_since_last_interaction": 0,
        "inquiry_conversion_pct": 72.0,
        "payment_punctuality_pct": 98.0,
        "churn_risk_level": "正常",
        "credit_suggest_tier": "优质档",
        "credit_reason": "光伏龙头客户，月结遵从度极高，无坏账记录，建议维持最优商业信用账期。"
    },
    "CUST-1002": {
        "annual_volume_tons": 18500,
        "volume_trend_pct": 12.0,
        "margin_tier": "高",
        "interaction_count_30d": 24,
        "days_since_last_interaction": 1,
        "inquiry_conversion_pct": 85.0,
        "payment_punctuality_pct": 100.0,
        "churn_risk_level": "正常",
        "credit_suggest_tier": "优质档",
        "credit_reason": "战略核心客户，款到发货履约稳健，现金流贡献排名前列。"
    },
    "CUST-1003": {
        "annual_volume_tons": 8400,
        "volume_trend_pct": -4.2,
        "margin_tier": "中",
        "interaction_count_30d": 12,
        "days_since_last_interaction": 0,
        "inquiry_conversion_pct": 60.0,
        "payment_punctuality_pct": 91.0,
        "churn_risk_level": "正常",
        "credit_suggest_tier": "标准档",
        "credit_reason": "多晶硅骨干客户，受下游排产轻微扰动采购微降，整体履约稳定，建议维持月结45天。"
    },
    "CUST-1004": {
        "annual_volume_tons": 5600,
        "volume_trend_pct": -18.5,
        "margin_tier": "中",
        "interaction_count_30d": 4,
        "days_since_last_interaction": 3,
        "inquiry_conversion_pct": 35.0,
        "payment_punctuality_pct": 88.0,
        "churn_risk_level": "关注预警",
        "credit_suggest_tier": "标准档",
        "credit_reason": "有机硅单体下游DMC低迷，采购缩水且互动频率降低，建议业务员安排线下拜访与技术对齐。"
    },
    "CUST-1005": {
        "annual_volume_tons": 1200,
        "volume_trend_pct": -38.0,
        "margin_tier": "低",
        "interaction_count_30d": 2,
        "days_since_last_interaction": 1,
        "inquiry_conversion_pct": 18.0,
        "payment_punctuality_pct": 62.0,
        "churn_risk_level": "高风险",
        "credit_suggest_tier": "严控档",
        "credit_reason": "发生铝锭超标客诉且应收逾期超30天，环比采购断崖式下滑，建议立即冻结新增赊销并重点清收。"
    },
    "CUST-1006": {
        "annual_volume_tons": 9600,
        "volume_trend_pct": -8.2,
        "margin_tier": "中",
        "interaction_count_30d": 8,
        "days_since_last_interaction": 2,
        "inquiry_conversion_pct": 58.0,
        "payment_punctuality_pct": 74.0,
        "churn_risk_level": "关注预警",
        "credit_suggest_tier": "标准档",
        "credit_reason": "三季度受多晶硅排产检修影响对账顺延12天，履约基础良好，建议维持定金20%+月结45天，加强商务对账沟通。"
    },
    "CUST-1007": {
        "annual_volume_tons": 4500,
        "volume_trend_pct": 5.0,
        "margin_tier": "中",
        "interaction_count_30d": 10,
        "days_since_last_interaction": 0,
        "inquiry_conversion_pct": 65.0,
        "payment_punctuality_pct": 95.0,
        "churn_risk_level": "正常",
        "credit_suggest_tier": "优质档",
        "credit_reason": "华南铝合金长单履约优良，开票后付款顺畅，现金流安全度高。"
    }
}

def get_customer_portrait(cust_id: str) -> Optional[Dict[str, Any]]:
    crm = get_port("crm")
    cust = crm.get_customer(cust_id)
    if not cust:
        # 尝试模糊匹配全称或简称
        cust_id_clean = str(cust_id).strip()
        for c in crm.list_customers():
            c_name = c.get("name", "")
            c_short = c.get("short_name", "")
            if (cust_id_clean in c_name or c_name in cust_id_clean or
                cust_id_clean in c_short or c_short in cust_id_clean):
                cust = c
                break
    if not cust:
        return None

    cid = cust.get("customer_id")
    metrics = MOCK_PORTRAIT_METRICS.get(cid, {
        "annual_volume_tons": 2000,
        "volume_trend_pct": 0.0,
        "margin_tier": "中",
        "interaction_count_30d": 5,
        "days_since_last_interaction": 2,
        "inquiry_conversion_pct": 50.0,
        "payment_punctuality_pct": 85.0,
        "churn_risk_level": "正常",
        "credit_suggest_tier": "标准档",
        "credit_reason": "常规基准客户，按标准流程跟进。"
    })

    # 合并 CRM 基础与指标层
    portrait = dict(cust)
    portrait.update(metrics)
    # P3 合规：授信额度等明文在本模块所有出口（CLI / 复用此函数的 API）统一剥离
    for f in P3_DROP_FIELDS:
        portrait.pop(f, None)
    portrait["tier_canonical"] = canon_tier(portrait.get("tier"))
    return portrait

def handle_m4_command(args):
    action = getattr(args, "m4_action", "list")
    crm = get_port("crm")

    if action == "list":
        portrait_list = list_portraits(crm)
        counts = tier_counts(portrait_list)

        tier_arg = getattr(args, "tier", None)
        if tier_arg is not None and str(tier_arg).strip() not in ("", "all", "全部", "ALL"):
            tier_filter = normalize_tier_arg(tier_arg)
            if not tier_filter:
                print_error(f"无效分层: {tier_arg}（可选 {'/'.join(TIERS)}{'/' + UNTIRED} 或 all，也接受 '战略客户'/'战略档' 写法）")
                return
        else:
            tier_filter = None

        shown = [p for p in portrait_list if tier_filter is None or p["tier_canonical"] == tier_filter]

        if getattr(args, "json", False):
            print_json({
                "total_customers": len(portrait_list),
                "tier_filter": tier_filter or "all",
                "filtered_count": len(shown),
                "tier_counts": counts,
                "tier_counts_sum_matches_total": sum(counts.values()) == len(portrait_list),
                "customers": shown,
            })
            return

        scope = f"分层筛选: {tier_filter}" if tier_filter else "全部分层"
        print_header("客户画像 · 分层一览表", f"{scope} | 共 {len(shown)} 家 / 全量 {len(portrait_list)} 家")
        headers = ["客户ID", "客户简称", "行业属性", "客户分层", "责任业务", "近12月销量", "环比走势", "流失预警", "信用档位建议"]
        rows = []
        for p in shown:
            risk = p["churn_risk_level"]
            risk_color = Colors.RED if "高风险" in risk else (Colors.YELLOW if "预警" in risk else Colors.GREEN)
            trend_str = f"{p['volume_trend_pct']:+.1f}%"
            trend_color = Colors.GREEN if p["volume_trend_pct"] >= 0 else Colors.RED

            rows.append([
                c(p["customer_id"], Colors.BOLD),
                p["short_name"],
                p["industry"],
                p["tier"],
                p["owner"],
                f"{p['annual_volume_tons']} 吨",
                c(trend_str, trend_color),
                c(risk, risk_color),
                p["credit_suggest_tier"]
            ])
        print_table(headers, rows)
        dist = " / ".join(f"{t} {counts[t]}" for t in TIERS)
        if counts[UNTIRED]:
            dist += f" / {UNTIRED} {counts[UNTIRED]}"
        ok = sum(counts.values()) == len(portrait_list)
        print_info(f"全量分层分布: {dist}（合计 {sum(counts.values())} {'= 总数' if ok else '≠ 总数，请检查'} {len(portrait_list)}）")
        print_info("提示: 运行 'sales_cli.py m4 profile --id <客户ID>' 查看客户 360 度全景卡片；"
                   "'sales_cli.py m4 confirm-tier' 导出季度分层确认清单。")

    elif action == "profile":
        cust_id = getattr(args, "id", None) or getattr(args, "customer_id", None)
        if not cust_id:
            # 默认演示苏州世培
            cust_id = "CUST-1005"
            print_info(f"未提供客户ID，默认展示重点关注客户 [CUST-1005 苏州世培] 360 卡片：\n")

        p = get_customer_portrait(cust_id)
        if not p:
            print_error(f"未找到客户画像档案: {cust_id}")
            return

        if getattr(args, "json", False):
            print_json(p)
            return

        print_header(f"客户 360 画像卡: {p['name']} ({p['customer_id']})", f"分层: {p['tier']} | 责任业务: {p['owner']}")
        print(f"  {c('【基础与信用信息】', Colors.BOLD + Colors.CYAN)}")
        print(f"    所属行业: {p['industry']}             当前状态: {p['status']}")
        print(f"    结算条件: {p['payment_terms']}       回款准时率: {p['payment_punctuality_pct']}%\n")

        print(f"  {c('【交易与行为指标】', Colors.BOLD + Colors.CYAN)}")
        trend_c = Colors.GREEN if p['volume_trend_pct'] >= 0 else Colors.RED
        trend_str = f"{p['volume_trend_pct']:+.1f}%"
        print(f"    近12月采购: {p['annual_volume_tons']} 吨         采购环比走势: {c(trend_str, trend_c)}")
        print(f"    询价转化率: {p['inquiry_conversion_pct']}%           近30天互动条数: {p['interaction_count_30d']} 条")
        print(f"    最近互动时间: {p.get('last_interaction', '近期')} (已距 {p['days_since_last_interaction']} 天未动作)\n")

        # 专项模型 1: 流失预警
        risk_lvl = p['churn_risk_level']
        risk_c = Colors.RED if "高风险" in risk_lvl else (Colors.YELLOW if "预警" in risk_lvl else Colors.GREEN)
        print(f"  {c('【专项模型 · 流失预警】', Colors.BOLD + Colors.CYAN)}")
        print(f"    综合判定等级: {c(risk_lvl, risk_c)}")
        if "高风险" in risk_lvl or "预警" in risk_lvl:
            print(f"    {c('⚠ 处置建议:', Colors.YELLOW)} 连续采购量大幅收缩且互动停滞，建议由责任业务 {p['owner']} 发起主管联席会谈，复盘客诉与竞品替代情况。\n")
        else:
            print(f"    {c('✔ 监控结论:', Colors.GREEN)} 客户互动与排产节奏平稳，处于受控健康区间。\n")

        # 专项模型 2: 信用评级建议 (严格 P3 安全红线)
        print(f"  {c('【专项模型 · 信用建议（P3合规隔离）】', Colors.BOLD + Colors.CYAN)}")
        print(f"    建议信用档位: {c(p['credit_suggest_tier'], Colors.BOLD)}")
        print(f"    定级依据摘要: {p['credit_reason']}")
        print(c("    [P3安全红线说明: 本模型严格仅输出建议档位与宏观依据，底线价格/成本公式严禁进入大模型上下文]", Colors.DIM) + "\n")

    elif action == "churn-risk":
        customers = crm.list_customers()
        risks = []
        for c_base in customers:
            p = get_customer_portrait(c_base["customer_id"])
            if p and p["churn_risk_level"] != "正常":
                risks.append(p)

        if getattr(args, "json", False):
            print_json({"churn_risks_count": len(risks), "customers": risks})
            return

        print_header("客户画像 · 流失风险预警清单", f"扫描发现 {len(risks)} 家客户存在需求流失或订单转移风险")
        headers = ["客户ID", "客户名称", "预警等级", "采购滑落", "未跟进天数", "责任人", "核心线索"]
        rows = []
        for r in risks:
            lvl_c = Colors.RED if "高风险" in r["churn_risk_level"] else Colors.YELLOW
            rows.append([
                r["customer_id"],
                r["short_name"],
                c(r["churn_risk_level"], lvl_c),
                f"{r['volume_trend_pct']:.1f}%",
                f"{r['days_since_last_interaction']} 天",
                r["owner"],
                r["credit_reason"][:30] + "..."
            ])
        print_table(headers, rows)

    elif action == "confirm-tier":
        quarter = str(getattr(args, "quarter", "") or "").strip() or current_quarter()
        if not re.match(r"^\d{4}Q[1-4]$", quarter):
            print_error(f"季度格式应为 YYYYQn（如 2026Q3），当前收到: {quarter!r}")
            return

        portrait_list = list_portraits(crm)
        counts = tier_counts(portrait_list)

        items, kept = [], 0
        for p in portrait_list:
            s = score_portrait(p)
            current = p["tier_canonical"]
            suggested = s["suggested_tier"]
            if current == suggested:
                kept += 1
                continue
            if current == UNTIRED:
                direction = "首次定级"
            else:
                direction = "升级" if TIERS.index(suggested) < TIERS.index(current) else "降级"
            reasons = [
                f"采购环比 {p['volume_trend_pct']:+.1f}%",
                f"近30天互动 {p['interaction_count_30d']} 条",
                f"回款准时 {p['payment_punctuality_pct']}%",
                f"流失预警 {p['churn_risk_level']}",
            ]
            if s["override"]:
                reasons.append(s["override"])
            items.append({
                "customer_id": p["customer_id"],
                "customer": p["short_name"],
                "industry": p["industry"],
                "owner": p["owner"],
                "current_tier": current,
                "suggested_tier": suggested,
                "direction": direction,
                "score": s["score"],
                "score_breakdown": s["breakdown"],
                "evidence": reasons,
                "decision": "",  # 留空：确认结论由领导在钉钉侧给出后另行回写
            })

        payload = {
            "meta": {
                "quarter": quarter,
                "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "rule": "四维加权评分 规模40/趋势25/关系20/风险15 → 战略≥85 / 重点≥70 / 潜力≥55 / 观察≥40 / 其余挽留；流失预警高风险直降挽留",
                "scanned_customers": len(portrait_list),
                "tier_counts": counts,
                "unchanged_count": kept,
                "needs_confirm_count": len(items),
                "confirm_channel": "清单仅供领导确认，确认动作走钉钉待办/审批（进度提醒引擎契约）；本命令不推送、不改写当前层级",
                "p3_note": "P3 合规：不含授信额度、成本与底价任何明文",
            },
            "items": items,
        }

        out_dir = os.path.join(BASE_DIR, "outputs")
        os.makedirs(out_dir, exist_ok=True)
        out_file = os.path.join(out_dir, f"tier_confirmation_{quarter}.json")
        with open(out_file, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

        if getattr(args, "json", False):
            print_json(payload)
            return

        print_header(f"客户分层 · {quarter} 季度确认清单",
                     f"扫描 {len(portrait_list)} 家 | 层级维持 {kept} 家 | 待确认调整 {len(items)} 家")
        if items:
            headers = ["客户ID", "客户简称", "责任业务", "当前层级", "建议层级", "方向", "评分", "主要依据"]
            rows = []
            for it in items:
                d_c = Colors.GREEN if it["direction"] == "升级" else (Colors.RED if it["direction"] == "降级" else Colors.YELLOW)
                rows.append([
                    c(it["customer_id"], Colors.BOLD),
                    it["customer"],
                    it["owner"],
                    it["current_tier"],
                    it["suggested_tier"],
                    c(it["direction"], d_c),
                    it["score"],
                    "；".join(it["evidence"][:3]),
                ])
            print_table(headers, rows)
        else:
            print_success(f"{quarter} 系统建议与当前层级完全一致，无需调整。")

        print_success(f"确认清单已导出: {out_file}")
        print_info("下一步：清单交领导在钉钉侧确认（待办/审批）后回写当前层级；本命令不自动改级、不推送。")
