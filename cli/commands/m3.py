# -*- coding: utf-8 -*-
"""
cli/commands/m3.py — 领导驾驶舱数据聚合子命令
聚合 CRM 业务台账、供应链在途、风险红灯区与市场行情指标，
输出标准的大屏展示数据包，无缝对接前端大屏。

数据可信标注（GUI与CLI完善 · 二期）：
  1. 每个数据块在顶层 data_meta 注册表中携带三元 meta —— source / updated_at / is_demo；
  2. 行情类数据按研报基线同一门槛（观测日期距今 > 3 自然日）判定 stale，
     过期时数据包顶层 degraded=true 并给出降级原因；
  3. 空态/故障态以 state + state_reason 表达，文案口径见《数据可信标注与空态规范》。
大屏只读渲染，不自行推断数据可信度。
"""
import os
import time
import json
from datetime import datetime, date
from typing import Dict, Any, List, Optional, Tuple
from ports import get_port
from cli.commands.m2 import scan_all_sla_rules
from cli.ui import print_header, print_table, print_json, print_success, print_info, c, Colors

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CRM_MOCK_FILE = os.path.join(ROOT_DIR, "data", "mock", "crm_data.json")

# ── 可信标注常量 ────────────────────────────────────────────────
TRUST_SCHEMA = "block-meta/v1"
VALID_SOURCES = ("crm", "erp", "logistics", "finance", "market", "mock")
# 与研报基线时效口径一致：观测日期超 3 个自然日即 STALE
STALE_THRESHOLD_DAYS = 3

# 数据块标识（与数据包顶层键一一对应，大屏按此查表渲染角标）
BLOCK_KPIS = "kpis"
BLOCK_SWIMLANES = "swimlanes"
BLOCK_RECEIVABLE = "receivable_board"
BLOCK_CUST_STRUCT = "customer_structure"
BLOCK_RED_ALERTS = "red_alert_items"
BLOCK_MARKET = "market_snapshot"

# 数据块 → 页面区域名（人读输出用，接口契约仍用英文块键）
BLOCK_LABELS = {
    BLOCK_KPIS: "关键指标",
    BLOCK_SWIMLANES: "节点链泳道",
    BLOCK_RECEIVABLE: "回款看板",
    BLOCK_CUST_STRUCT: "客户结构",
    BLOCK_RED_ALERTS: "风险红灯区",
    BLOCK_MARKET: "期货与行情",
}


def _now_str() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _mock_data_updated_at(mock_file: str = CRM_MOCK_FILE) -> str:
    """仿真通道的数据更新时间 = 仿真底表文件修改时间（真实通道为取数时刻）。"""
    try:
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(mock_file)))
    except OSError:
        return _now_str()


def _block_meta(source: str, *, updated_at: str, is_demo: bool,
                state: str = "ok", state_reason: str = "",
                records: Optional[int] = None, **extra) -> Dict[str, Any]:
    """三元 meta（source/updated_at/is_demo）+ 状态字段 = 大屏可信标注的最小契约。"""
    if source not in VALID_SOURCES:
        raise ValueError(f"非法数据源标识: {source}（允许 {'|'.join(VALID_SOURCES)}）")
    meta: Dict[str, Any] = {
        "source": source,
        "updated_at": updated_at,
        "is_demo": bool(is_demo),
        "state": state,                 # ok | empty | error
        "state_reason": state_reason,   # 机器可读原因码，文案由大屏按规范渲染
    }
    if records is not None:
        meta["records"] = records
    meta.update(extra)
    return meta


def _parse_date(val: Any) -> Optional[date]:
    if not val:
        return None
    text = str(val).strip()[:10]
    for fmt in ("%Y-%m-%d", "%Y%m%d", "%Y/%m/%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def _crm_state(items: List[Any], crm_error: str,
               reason_empty: str = "NO_DATA_IN_PERIOD") -> Tuple[str, str]:
    """CRM 系数据块状态判定：取数异常 > 无数据 > 正常。"""
    if crm_error:
        return "error", "FETCH_ERROR"
    return ("ok", "") if items else ("empty", reason_empty)


# ── 聚合计算 ────────────────────────────────────────────────────

def _aging_bucket(aging_days: Any) -> str:
    try:
        days = int(aging_days)
    except (TypeError, ValueError):
        return "unknown"
    if days <= 30:
        return "0-30"
    if days <= 60:
        return "31-60"
    if days <= 90:
        return "61-90"
    return "90+"


def _build_receivable_board(receivables: List[Dict[str, Any]]) -> Dict[str, Any]:
    """回款看板：账龄 0-30/31-60/61-90/90+ 分布 + 逾期 Top（不出成本与授信明文）。"""
    buckets = {"0-30": 0, "31-60": 0, "61-90": 0, "90+": 0, "unknown": 0}
    bucket_amounts = {k: 0.0 for k in buckets}
    for rec in receivables:
        key = _aging_bucket(rec.get("aging_days"))
        unpaid = float(rec.get("unpaid_amount", rec.get("amount", 0)) or 0)
        buckets[key] += 1
        bucket_amounts[key] += unpaid

    overdue = [r for r in receivables if "逾期" in str(r.get("status", ""))]
    overdue_top = sorted(
        ({"customer_name": r.get("customer_name", "—"),
          "salesman": r.get("salesman", "—"),
          "unpaid_amount": float(r.get("unpaid_amount", r.get("amount", 0)) or 0),
          "aging_days": r.get("aging_days"),
          "due_date": r.get("due_date", "")} for r in overdue),
        key=lambda x: x["unpaid_amount"], reverse=True)[:10]

    return {
        "aging_buckets": buckets,
        "aging_amounts": bucket_amounts,
        "overdue_count": len(overdue),
        "overdue_top": overdue_top,
    }


def _build_customer_structure(customers: List[Dict[str, Any]],
                              contracts: List[Dict[str, Any]]) -> Dict[str, Any]:
    """客户结构：按分层/按行业分布 + 签约额集中度（毛利分布涉密不出）。"""
    by_tier: Dict[str, int] = {}
    by_industry: Dict[str, int] = {}
    for cust in customers:
        tier = cust.get("tier") or "未分层"
        ind = cust.get("industry") or "未标注"
        by_tier[tier] = by_tier.get(tier, 0) + 1
        by_industry[ind] = by_industry.get(ind, 0) + 1

    amount_by_customer: Dict[str, float] = {}
    total_amount = 0.0
    for ct in contracts:
        amt = float(ct.get("amount", 0) or 0)
        total_amount += amt
        name = ct.get("customer_name", "—")
        amount_by_customer[name] = amount_by_customer.get(name, 0.0) + amt

    ranked = sorted(amount_by_customer.items(), key=lambda kv: kv[1], reverse=True)
    top1_share = round(ranked[0][1] / total_amount * 100, 1) if (ranked and total_amount) else 0.0
    top3_share = round(sum(v for _, v in ranked[:3]) / total_amount * 100, 1) if total_amount else 0.0

    return {
        "by_tier": by_tier,
        "by_industry": by_industry,
        "concentration": {
            "top1_customer": ranked[0][0] if ranked else "—",
            "top1_share_pct": top1_share,
            "top3_share_pct": top3_share,
        },
    }


def _market_trust(market_snap: Dict[str, Any], fetched_at: str) -> Tuple[Dict[str, Any], bool, str]:
    """行情块可信标注：观测日期距今超阈值 → stale（口径同研报基线时效）。"""
    summary = market_snap.get("summary") or {}
    obs_raw = summary.get("latest_spot_date")
    obs_date = _parse_date(obs_raw)
    data_date = str(obs_raw)[:10] if obs_raw else ""
    today = date.today()

    base = dict(source="market", is_demo=False, fetched_at=fetched_at, data_date=data_date,
                stale=False, stale_threshold_days=STALE_THRESHOLD_DAYS)
    spot_records = market_snap.get("spot_records_count", 0)

    if not obs_date:
        meta = _block_meta(updated_at=fetched_at, state="empty", state_reason="SOURCE_UNAVAILABLE",
                           records=spot_records, stale_age_days=None, **base)
        meta["stale"] = True
        return meta, True, "行情数据中心未返回可解析的现货观测日期，行情板块按非实时数据处理。"

    age_days = (today - obs_date).days
    meta = _block_meta(updated_at=data_date, state="ok", state_reason="",
                       records=spot_records, stale_age_days=age_days, **base)
    if age_days > STALE_THRESHOLD_DAYS:
        meta["stale"] = True
        reason = (f"⚠ 现货/指标基线观测日期 {obs_date.isoformat()} 距今 {age_days} 天，"
                  f"已超 {STALE_THRESHOLD_DAYS} 天时效阈值 → STALE，行情板块为非实时数据，"
                  f"不得作为 {today.isoformat()} 实时行情使用。")
        return meta, True, reason
    return meta, False, ""


# ── 视图模型 ────────────────────────────────────────────────────

def generate_cockpit_view_model() -> Dict[str, Any]:
    fetched_at = _now_str()
    degraded_reasons: List[str] = []

    crm = get_port("crm")
    market = get_port("market")

    crm_is_demo = bool(getattr(crm, "is_mock", lambda: True)())
    crm_updated_at = _mock_data_updated_at() if crm_is_demo else fetched_at

    # CRM 取数：故障时降级为空态，不阻断整包
    crm_error = ""
    customers: List[Dict[str, Any]] = []
    contracts: List[Dict[str, Any]] = []
    orders: List[Dict[str, Any]] = []
    receivables: List[Dict[str, Any]] = []
    try:
        customers = crm.list_customers()
        contracts = crm.list_contracts()
        orders = crm.list_orders()
        receivables = crm.list_receivables()
    except Exception as exc:
        crm_error = str(exc)
        customers, contracts, orders, receivables = [], [], [], []
        crm_updated_at = fetched_at

    alerts: List[Dict[str, Any]] = []
    alerts_error = ""
    try:
        alerts = scan_all_sla_rules()
    except Exception as exc:
        alerts_error = str(exc)

    # 指标聚合
    total_receivable = sum(r.get("amount", 0) for r in receivables)
    overdue_receivable = sum(r.get("amount", 0) for r in receivables if "逾期" in str(r.get("status", "")))
    total_order_tons = sum(o.get("quantity_tons", 0) for o in orders)
    red_alert_items = [a for a in alerts if "红灯" in str(a.get("level", ""))]
    crm_records = len(customers) + len(contracts) + len(orders) + len(receivables)

    market_snap: Dict[str, Any] = {}
    market_error = ""
    try:
        if hasattr(market, "get_latest_market_snapshot"):
            market_snap = market.get_latest_market_snapshot()
    except Exception as exc:
        market_error = str(exc)

    if crm_error:
        degraded_reasons.append(f"CRM 取数异常，业务数据块不可用：{crm_error}")

    kpis = {
        "total_receivables": total_receivable,
        "overdue_receivables": overdue_receivable,
        "in_progress_tons": total_order_tons,
        "active_contracts_count": len(contracts),
        "red_alerts_count": len(red_alert_items),
    }
    swimlanes = {
        "pre_sales_count": len([ct for ct in contracts if "未回传" in str(ct.get("status", ""))]),
        "sales_in_progress_count": len(orders),
        "post_sales_receivables_count": len(receivables),
    }
    receivable_board = _build_receivable_board(receivables)
    customer_structure = _build_customer_structure(customers, contracts)

    # ── 三元 meta 注册表 ──
    kpi_state, kpi_reason = _crm_state([total_receivable, total_order_tons, len(contracts)], crm_error)
    lane_state, lane_reason = _crm_state(contracts + orders + receivables, crm_error)
    recv_state, recv_reason = _crm_state(receivables, crm_error)
    cust_state, cust_reason = _crm_state(customers, crm_error)
    alert_state, alert_reason = _crm_state(alerts, alerts_error)

    data_meta = {
        BLOCK_KPIS: _block_meta("crm", updated_at=crm_updated_at, is_demo=crm_is_demo,
                                state=kpi_state, state_reason=kpi_reason, records=crm_records,
                                note="KPI 由 CRM 台账聚合；CRM 未授权时为仿真数据"),
        BLOCK_SWIMLANES: _block_meta("crm", updated_at=crm_updated_at, is_demo=crm_is_demo,
                                     state=lane_state, state_reason=lane_reason,
                                     records=len(contracts) + len(orders) + len(receivables),
                                     note="节点状态当前取自 CRM；ERP/物流/财务接入后本块 source 改 erp"),
        BLOCK_RECEIVABLE: _block_meta("crm", updated_at=crm_updated_at, is_demo=crm_is_demo,
                                      state=recv_state, state_reason=recv_reason,
                                      records=len(receivables),
                                      note="账龄与逾期为应收台账口径，仅出应收额与天数"),
        BLOCK_CUST_STRUCT: _block_meta("crm", updated_at=crm_updated_at, is_demo=crm_is_demo,
                                       state=cust_state, state_reason=cust_reason,
                                       records=len(customers),
                                       note="集中度为签约额口径，不含盈利性指标"),
        BLOCK_RED_ALERTS: _block_meta("crm", updated_at=crm_updated_at, is_demo=crm_is_demo,
                                      state=alert_state, state_reason=alert_reason,
                                      records=len(red_alert_items),
                                      note="SLA 规则引擎扫描结果（红灯为升级件）"),
    }

    if market_error:
        market_meta = _block_meta("market", updated_at=fetched_at, is_demo=False,
                                  state="error", state_reason="FETCH_ERROR",
                                  fetched_at=fetched_at, data_date="", stale=True,
                                  stale_age_days=None, stale_threshold_days=STALE_THRESHOLD_DAYS)
        degraded_reasons.append(f"行情通道取数异常，行情板块不可用：{market_error}")
    else:
        market_meta, market_degraded, mk_reason = _market_trust(market_snap, fetched_at)
        if market_degraded and mk_reason:
            degraded_reasons.append(mk_reason)
    data_meta[BLOCK_MARKET] = market_meta

    return {
        "meta": {
            "title": "工业硅AI销售支持系统 · 领导驾驶舱全景视图",
            "generated_at": fetched_at,
            "data_source_mode": "中台统一聚合 (CRM + 行情 + SLA)",
            "trust_schema": TRUST_SCHEMA,
            "demo_mode": crm_is_demo,
        },
        # 顶层可信度：degraded=true 时大屏须显示降级横幅
        "degraded": bool(degraded_reasons),
        "degraded_reasons": degraded_reasons,
        "data_meta": data_meta,
        "kpis": kpis,
        "swimlanes": swimlanes,
        "receivable_board": receivable_board,
        "customer_structure": customer_structure,
        "red_alert_items": alerts,
        "market_snapshot": market_snap,
    }


def handle_m3_command(args):
    action = getattr(args, "m3_action", "export")
    view_data = generate_cockpit_view_model()

    if getattr(args, "json", False):
        print_json(view_data)
        return

    out_file = getattr(args, "output", None)
    if out_file:
        os.makedirs(os.path.dirname(os.path.abspath(out_file)), exist_ok=True)
        with open(out_file, "w", encoding="utf-8") as f:
            json.dump(view_data, f, ensure_ascii=False, indent=2)
        print_success(f"驾驶舱全景数据已导出至: {out_file}")

    print_header("经营驾驶舱 · 全景指标看板", f"生成时间: {view_data['meta']['generated_at']}")
    kpis = view_data["kpis"]
    print(f"  {c('◆ 应收总额:', Colors.BOLD)} ￥{kpis['total_receivables']:,.2f}    {c('◆ 逾期款项:', Colors.BOLD + Colors.RED)} ￥{kpis['overdue_receivables']:,.2f}")
    print(f"  {c('◆ 在途总量:', Colors.BOLD)} {kpis['in_progress_tons']} 吨                {c('◆ 履约合同:', Colors.BOLD)} {kpis['active_contracts_count']} 份")
    print(f"  {c('◆ 待办红灯:', Colors.BOLD + Colors.RED)} {kpis['red_alerts_count']} 项告警\n")

    # 可信度角标：演示/真实徽标 · 更新时间 · STALE / 空态 / 故障态
    for block, meta in view_data["data_meta"].items():
        badge = c("[演示]", Colors.YELLOW) if meta["is_demo"] else c("[真实]", Colors.GREEN)
        stale = c(" · STALE", Colors.RED) if meta.get("stale") else ""
        state = "" if meta["state"] == "ok" else c(f" · {meta['state'].upper()}", Colors.YELLOW)
        label = f"{BLOCK_LABELS.get(block, block):<6}"
        print(f"  {badge} {c(label, Colors.BOLD)}{block:<18} 源={meta['source']:<8} 更新={meta['updated_at']}{stale}{state}")

    if view_data["degraded"]:
        print()
        for reason in view_data["degraded_reasons"]:
            print_info(c(f"降级提示: {reason}", Colors.YELLOW))

    print_info("提示: 前端可配置定期拉取该 JSON 实现全自动化大屏上屏更新。")
