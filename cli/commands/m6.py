# -*- coding: utf-8 -*-
"""
cli/commands/m6.py — M6 Q&A 销售知识库子命令
基于 资料/ 工业硅下游五册行业权威资料提供可溯源问答与检索。

动作：
  ask    检索问答（缺省动作，裸问题即检索），答案绑定溯源出处
  import 文档入库 / 重建索引（幂等 + P3 红线闸门）
  stats  文档数、索引条目数与检索命中统计
"""
from ports import get_port
from ports.knowledge_port import WEAK_TOP_SCORE
from cli.ui import (print_header, print_table, print_json, print_info, print_warning,
                    print_success, print_error, c, Colors)


def handle_m6_command(args):
    action = getattr(args, "m6_action", None) or "ask"
    if action == "import":
        return _handle_import(args)
    if action == "stats":
        return _handle_stats(args)
    return _handle_ask(args)


# ---------- ask：检索问答（原行为，保持裸问题可用） ----------

def _handle_ask(args):
    query_text = getattr(args, "query_flag", "") or getattr(args, "query", None)
    if not query_text:
        print_warning("请提供检索问题：python sales_cli.py m6 \"421工业硅指标\"（或 m6 ask --query <问题>）")
        return

    top_k = getattr(args, "top_k", 3)
    k_port = get_port("knowledge")
    hits = k_port.query(query_text, top_k=top_k)

    # 优先调度本地部署通义千问生成 RAG 专家解答
    rag_answer = None
    if hits:
        try:
            llm = get_port("llm")
            if not llm.is_mock():
                rag_answer = llm.generate_rag_qa(query_text, hits)
        except Exception:
            pass

    if _json_mode(args):
        resp = {"query": query_text, "hits": hits}
        if rag_answer:
            resp["rag_answer"] = rag_answer
            resp["engine"] = "Qwen3.8-27B (本地大模型)"
        print_json(resp)
        return

    print_header(f"知识库 · 销售问答: {query_text}", f"检索命中权威资料片段 (Top {len(hits)})")
    if not hits:
        print_warning("知识库未检索到直接匹配的段落。根据保密原则，未匹配内容不予推测。")
        print_info("该问题已登记检索流水，可在 'm6 stats' 的未命中清单中查看并补充内容。")
        return

    if rag_answer:
        print(c("🤖 通义千问（本地部署 Qwen3.8-27B）专家提炼答复：", Colors.BOLD + Colors.GREEN))
        print("-" * 80)
        print(rag_answer)
        print("-" * 80 + "\n")

    print(c("📚 权威溯源引证依据：", Colors.BOLD + Colors.CYAN))
    for i, h in enumerate(hits, 1):
        src_file = h["source_file"]
        origin = h.get("source_path") or f"资料/{src_file}"
        title_tag = c(f"[{i}] 溯源出处: {origin}", Colors.BOLD + Colors.CYAN)
        print(f"  {title_tag}")
        print(f"      {h['snippet']}\n")
    if hits and hits[0].get("score", 0) < WEAK_TOP_SCORE:
        print_warning(f"匹配强度偏低（Top score={hits[0]['score']} < {WEAK_TOP_SCORE}）：以上片段仅供线索，"
                      "请换用更具体的牌号/工艺词重试或人工复核，勿直接作为对外口径。")
    print_info("回答规范: 所有结论均严格绑定溯源出处，确保业务与技术参数真实可靠。")


# ---------- import：文档入库 / 重建索引 ----------

def _handle_import(args):
    file_path = getattr(args, "file", None)
    rebuild = bool(getattr(args, "rebuild", False))
    k_port = get_port("knowledge")

    if not file_path:
        if not rebuild:
            print_warning("请通过 --file 指定待入库文档；仅重建索引用 m6 import --rebuild")
            return
        idx = k_port.rebuild_index()
        docs = idx.get("docs", {})
        payload = {
            "action": "rebuild",
            "docs": len(docs),
            "entries": sum(d.get("entries", 0) for d in docs.values()),
            "index_updated_at": idx.get("updated_at"),
        }
        if _json_mode(args):
            print_json(payload)
        else:
            print_header("知识库 · 索引重建", "扫描主语料区与导入区，重建检索条目")
            print_success(f"索引重建完成：{payload['docs']} 份文档 / {payload['entries']} 条检索条目")
        return

    resp = k_port.import_document(file_path, rebuild=getattr(args, "rebuild", False),
                                  level=getattr(args, "level", None))
    payload = {"success": resp.success, "error": resp.error, **(resp.data or {})}
    if _json_mode(args):
        print_json(payload)
        return

    print_header("知识库 · 文档入库", f"{file_path}")
    if not resp.success:
        print_error(resp.error or "入库失败")
        blocked = (resp.data or {}).get("blocked_lines") or []
        for b in blocked:
            line_tag = c("第 %s 行" % b["line"], Colors.YELLOW)
            word_tag = c("「%s」" % b["word"], Colors.RED)
            print(f"      {line_tag} 命中红线词{word_tag} → {b['excerpt']}")
        if blocked:
            print_info("P3 内容不得进入检索库：请脱敏删除相关行后重新导入。")
        return

    d = resp.data
    label = {"imported": "已入库", "updated": "已更新（内容变更）", "skipped": "已跳过（内容未变，幂等）"}[d["action"]]
    print_success(f"{d['file']} → {label}")
    print_table(
        ["字段", "值"],
        [
            ["存放位置", d["stored_at"]],
            ["密级", d["level"]],
            ["新增检索条目", d["entries"]],
            ["字符数", d["chars"]],
            ["索引总文档数", d["index_total_docs"]],
            ["索引总条目数", d["index_total_entries"]],
        ],
    )


# ---------- stats：规模与检索统计 ----------

def _handle_stats(args):
    k_port = get_port("knowledge")
    data = k_port.stats(recent_hits=getattr(args, "recent", 10))
    if _json_mode(args):
        print_json(data)
        return

    rt = data["retrieval"]
    print_header("知识库 · 规模与检索统计",
                 f"主语料区 {data['corpus_dir']} ＋ 导入区 {data['import_dir']}")
    print_table(
        ["指标", "数值"],
        [
            ["文档数", data["docs"]],
            ["— 行业资料五册", data["docs_by_root"].get("corpus", 0)],
            ["— 导入文档", data["docs_by_root"].get("import", 0)],
            ["检索条目数", data["entries"]],
            ["语料字符数", f"{data['chars']:,}"],
            ["密级分布", " / ".join(f"{k}:{v}" for k, v in sorted(data["docs_by_level"].items())) or "—"],
            ["索引更新时间", data["index_updated_at"] or "—"],
            ["最近一次导入", (data.get("last_import") or {}).get("at", "—")],
        ],
    )

    print(c("  检索命中统计", Colors.BOLD) + "\n")
    if not rt.get("logged"):
        print_info(rt.get("message", "暂无检索流水"))
        return
    print_table(
        ["指标", "数值"],
        [
            ["累计检索次数", rt["logged"]],
            ["命中率（有返回）", f"{rt['hit_rate']}%"],
            ["有效命中率", f"{rt.get('effective_rate', '—')}%（弱命中 {rt.get('weak_count', 0)} 次，门槛 score<{rt.get('weak_threshold', '—')}）"],
            ["未命中次数", rt["miss_count"]],
            ["首次/最近检索", f"{rt.get('first_at')} → {rt.get('last_at')}"],
        ],
    )
    if rt.get("top_queries"):
        print(c("\n  高频问题 Top5", Colors.BOLD) + "\n")
        print_table(["问题", "次数"],
                    [[q["query"], q["count"]] for q in rt["top_queries"]])
    if rt.get("miss_examples"):
        print(c("\n  未命中问题（待补充内容）", Colors.BOLD) + "\n")
        print_table(["问题"], [[m or "—"] for m in rt["miss_examples"]])
    print_info("内容迭代闭环：点踩/未命中 → 补内容 → 下周期核对命中率。")


def _json_mode(args) -> bool:
    """全局 --json 与子命令 --json 双入口。"""
    return bool(getattr(args, "json", False) or getattr(args, "m6_json", False))
