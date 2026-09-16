# -*- coding: utf-8 -*-
"""
knowledge_port.py — Q&A 知识库端口适配器
对齐总体方案 M6 模块与 资料/ 行业学习资料五册
支持基于关键词与权重的纯本地知识检索与可溯源答案输出

v2 新增（M6 窗口 · 知识库导入与统计）：
  - 导入区 data/knowledge/ + 索引 data/knowledge_index.json（幂等入库、可重建）
  - 入库密级标注与 P3 红线拦截（成本公式/底价/授信类内容拒绝入库）
  - 检索命中流水 data/knowledge_hits.jsonl（供统计与内容补齐驱动）
"""
import os
import re
import time
import glob
import json
import hashlib
from typing import Dict, Any, List, Optional
from ports.base import BaseConnector, PortResponse

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CORPUS_DIR = os.path.join(ROOT_DIR, "资料")
IMPORT_DIR = os.path.join(ROOT_DIR, "data", "knowledge")
INDEX_FILE = os.path.join(ROOT_DIR, "data", "knowledge_index.json")
HITS_FILE = os.path.join(ROOT_DIR, "data", "knowledge_hits.jsonl")

INDEX_VERSION = 1

# P3 红线词表：命中即拒绝入库（行业公开推算口径如"电力占成本 30–45%"不在此列）
P3_BLOCK_WORDS = [
    "成本公式", "价格底线", "底价", "最低售价", "授信额度", "授信审批",
    "成本明细表", "毛利测算", "返利政策", "返点比例",
]

LEVELS = ("P0", "P1", "P2")

# 弱命中门槛（演示值）：五册真实问题的最高分多在 4 以上，无意义提问约 2 分
WEAK_TOP_SCORE = 3


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _sha1(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def split_segments(content: str) -> List[str]:
    """检索条目切分：空行分段，过短片段不作为条目。"""
    return [p.strip() for p in content.replace("\r\n", "\n").split("\n\n") if len(p.strip()) > 20]


def scan_p3(text: str) -> List[Dict[str, Any]]:
    """P3 红线扫描，返回命中明细（行号 + 命中词 + 摘要）。"""
    hits = []
    for no, line in enumerate(text.splitlines(), 1):
        for word in P3_BLOCK_WORDS:
            if word in line:
                hits.append({"line": no, "word": word, "excerpt": line.strip()[:60]})
                break
    return hits


def detect_level(text: str, default: str = "P1") -> str:
    """密级自动预判：含限内部/禁发标记者按 P2，其余用默认档。"""
    if re.search(r"🔒|限内部|内部资料|禁止外发", text):
        return "P2"
    return default


class KnowledgeConnector(BaseConnector):
    def __init__(self, config: Dict[str, Any]):
        super().__init__("销售 Q&A 知识库", config)
        self.status = "已就绪"
        self.mode = "local"
        rel_corpus = config.get("corpus_path") or "资料"
        self.corpus_dir = os.path.join(ROOT_DIR, str(rel_corpus))
        self.import_dir = IMPORT_DIR
        self.index_file = INDEX_FILE
        self.hits_file = HITS_FILE

    # ---------- 索引读写 ----------

    def _load_index(self) -> Dict[str, Any]:
        if os.path.exists(self.index_file):
            try:
                with open(self.index_file, "r", encoding="utf-8") as f:
                    idx = json.load(f)
                if isinstance(idx, dict) and isinstance(idx.get("docs"), dict):
                    return idx
            except Exception:
                pass
        return {"version": INDEX_VERSION, "updated_at": "", "docs": {}}

    def _save_index(self, idx: Dict[str, Any]) -> None:
        os.makedirs(os.path.dirname(self.index_file), exist_ok=True)
        idx["version"] = INDEX_VERSION
        idx["updated_at"] = _now()
        tmp = self.index_file + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(idx, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.index_file)

    def _index_one(self, docs: Dict[str, Any], root: str, path: str,
                   text: str, level: Optional[str] = None) -> Dict[str, Any]:
        base = os.path.basename(path)
        key = "%s:%s" % (root, base)
        old = docs.get(key, {})
        sha = _sha1(text)
        entry = {
            "root": root,
            "file": base,
            "path": os.path.relpath(path, ROOT_DIR).replace("\\", "/"),
            "level": (level or old.get("level") or detect_level(text)).upper(),
            "sha1": sha,
            "chars": len(text),
            "lines": text.count("\n") + 1,
            "entries": len(split_segments(text)),
            "imported_at": old.get("imported_at") or _now(),
            "updated_at": old.get("updated_at") if old.get("sha1") == sha else _now(),
        }
        docs[key] = entry
        return entry

    def rebuild_index(self) -> Dict[str, Any]:
        """重建索引：扫描主语料区（行业资料五册）+ 导入区。"""
        idx = self._load_index()
        old = idx.get("docs", {})
        docs: Dict[str, Any] = {}
        for root, directory in (("corpus", self.corpus_dir), ("import", self.import_dir)):
            if not os.path.isdir(directory):
                continue
            for path in sorted(glob.glob(os.path.join(directory, "*.md"))):
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        text = f.read()
                except Exception:
                    continue
                prev_level = old.get("%s:%s" % (root, os.path.basename(path)), {}).get("level")
                self._index_one(docs, root, path, text, level=prev_level)
        idx["docs"] = docs
        if idx.get("docs"):
            idx["rebuild_count"] = idx.get("rebuild_count", 0) + 1
        self._save_index(idx)
        return idx

    def ensure_index(self) -> Dict[str, Any]:
        """索引缺失或文件集变化时自动重建（导入/统计/检索共用）。"""
        idx = self._load_index()
        if not idx.get("docs"):
            return self.rebuild_index()
        on_disk = set()
        for directory in (self.corpus_dir, self.import_dir):
            if os.path.isdir(directory):
                for path in glob.glob(os.path.join(directory, "*.md")):
                    on_disk.add(os.path.normpath(path))
        indexed = {os.path.normpath(os.path.join(ROOT_DIR, e["path"])) for e in idx["docs"].values()}
        if on_disk != indexed:
            return self.rebuild_index()
        return idx

    # ---------- 入库 ----------

    def import_document(self, file_path: str, rebuild: bool = False,
                        level: Optional[str] = None) -> PortResponse:
        start_t = time.time()
        try:
            if rebuild:
                self.rebuild_index()
            src = os.path.abspath(file_path)
            if not os.path.exists(src):
                return PortResponse(success=False, error="文件不存在: %s" % src, mode=self.mode)
            if not src.lower().endswith((".md", ".markdown", ".txt")):
                return PortResponse(success=False, error="仅支持 .md / .markdown / .txt 文档入库", mode=self.mode)

            with open(src, "r", encoding="utf-8") as f:
                text = f.read()
            if not text.strip():
                return PortResponse(success=False, error="文件内容为空，未入库", mode=self.mode)

            # P3 红线闸门：命中即整篇拒绝，不做"部分入库"
            p3_hits = scan_p3(text)
            if p3_hits:
                return PortResponse(
                    success=False,
                    error="P3 红线内容禁止入库（需人工脱敏后重导）",
                    data={"blocked_lines": p3_hits[:10], "hit_count": len(p3_hits)},
                    mode=self.mode,
                )

            lvl = (level or detect_level(text)).upper()
            if lvl == "P3":
                return PortResponse(success=False, error="P3 内容不得进入检索库", mode=self.mode)
            if lvl not in LEVELS:
                return PortResponse(success=False, error="密级 %s 非法，仅允许 P0/P1/P2" % lvl, mode=self.mode)

            base = os.path.basename(src)
            os.makedirs(self.import_dir, exist_ok=True)
            dest = os.path.join(self.import_dir, base)
            sha = _sha1(text)
            action = "imported"
            if os.path.exists(dest):
                with open(dest, "r", encoding="utf-8") as f:
                    action = "skipped" if _sha1(f.read()) == sha else "updated"
            if action != "skipped":
                with open(dest, "w", encoding="utf-8") as f:
                    f.write(text)

            idx = self.ensure_index()
            entry = self._index_one(idx["docs"], "import", dest, text, level=lvl)
            idx["last_import"] = {"file": base, "at": _now(), "action": action}
            self._save_index(idx)

            return PortResponse(
                success=True,
                data={
                    "action": action,
                    "file": base,
                    "stored_at": entry["path"],
                    "level": entry["level"],
                    "entries": entry["entries"],
                    "chars": entry["chars"],
                    "sha1": entry["sha1"],
                    "index_total_docs": len(idx["docs"]),
                    "index_total_entries": sum(d["entries"] for d in idx["docs"].values()),
                },
                mode=self.mode,
                latency_ms=(time.time() - start_t) * 1000,
            )
        except Exception as e:
            return PortResponse(success=False, error="入库失败: %s" % e, mode=self.mode)

    # ---------- 统计 ----------

    def stats(self, recent_hits: int = 10) -> Dict[str, Any]:
        idx = self.ensure_index()
        docs = idx.get("docs", {})
        by_root: Dict[str, int] = {"corpus": 0, "import": 0}
        by_level: Dict[str, int] = {}
        for d in docs.values():
            r = d.get("root", "corpus")
            by_root[r] = by_root.get(r, 0) + 1
            lv = d.get("level", "P1")
            by_level[lv] = by_level.get(lv, 0) + 1

        hit_log = self._read_hits(limit=500)
        return {
            "corpus_dir": os.path.relpath(self.corpus_dir, ROOT_DIR).replace("\\", "/"),
            "import_dir": os.path.relpath(self.import_dir, ROOT_DIR).replace("\\", "/"),
            "docs": len(docs),
            "docs_by_root": by_root,
            "docs_by_level": by_level,
            "entries": sum(d.get("entries", 0) for d in docs.values()),
            "chars": sum(d.get("chars", 0) for d in docs.values()),
            "index_updated_at": idx.get("updated_at") or "",
            "last_import": idx.get("last_import"),
            "documents": [
                {
                    "file": d["file"], "root": d["root"], "level": d["level"],
                    "entries": d["entries"], "chars": d["chars"],
                    "imported_at": d.get("imported_at"), "updated_at": d.get("updated_at"),
                }
                for d in sorted(docs.values(), key=lambda x: (x["root"], x["file"]))
            ],
            "retrieval": self._summarize_hits(hit_log, recent=recent_hits),
        }

    def _read_hits(self, limit: int = 500) -> List[Dict[str, Any]]:
        if not os.path.exists(self.hits_file):
            return []
        try:
            with open(self.hits_file, "r", encoding="utf-8") as f:
                lines = f.read().splitlines()[-limit:]
            out = []
            for ln in lines:
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    out.append(json.loads(ln))
                except Exception:
                    continue
            return out
        except Exception:
            return []

    @staticmethod
    def _summarize_hits(hits: List[Dict[str, Any]], recent: int = 10) -> Dict[str, Any]:
        total = len(hits)
        if not total:
            return {"logged": 0, "message": "暂无检索流水，首次检索后自动登记"}
        matched = [h for h in hits if h.get("hit_count", 0) > 0]
        miss = [h for h in hits if h.get("hit_count", 0) == 0]
        weak = [h for h in matched if h.get("top_score", 0) < WEAK_TOP_SCORE]
        effective = [h for h in matched if h.get("top_score", 0) >= WEAK_TOP_SCORE]
        counter: Dict[str, int] = {}
        for h in hits:
            key = (h.get("query") or "").strip()[:40]
            if key:
                counter[key] = counter.get(key, 0) + 1
        top = sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
        return {
            "logged": total,
            "hit_rate": round(len(matched) / total * 100, 1),
            "effective_rate": round(len(effective) / total * 100, 1),
            "weak_threshold": WEAK_TOP_SCORE,
            "weak_count": len(weak),
            "miss_count": len(miss),
            "first_at": hits[0].get("at"),
            "last_at": hits[-1].get("at"),
            "top_queries": [{"query": q, "count": n} for q, n in top],
            "recent": hits[-recent:][::-1],
            "miss_examples": [h.get("query") for h in miss[-5:]][::-1],
        }

    # ---------- 健康检查与检索 ----------

    def health_check(self) -> PortResponse:
        start_t = time.time()
        files = glob.glob(os.path.join(self.corpus_dir, "*.md"))
        imported = glob.glob(os.path.join(self.import_dir, "*.md"))
        elapsed = (time.time() - start_t) * 1000
        info = "本地行业五册资料就绪，已加载 %d 份权威文档" % len(files)
        if imported:
            info += "，另有 %d 份导入文档" % len(imported)
        return PortResponse(
            success=True,
            data={
                "status": self.status,
                "target": self.name,
                "corpus_files": len(files),
                "imported_files": len(imported),
                "confidentiality": "P0-P2 授权检索 (P3 隔离安全保护)",
                "info": info
            },
            mode="local",
            latency_ms=elapsed
        )

    def query(self, text: str, top_k: int = 5, log_hit: bool = True) -> List[Dict[str, Any]]:
        """
        基于行业文档的快速检索与溯源（带章节溯源）
        检索面 = 主语料区（行业资料五册）+ 导入区，二者之外的文件一律不进上下文
        """
        results: List[Dict[str, Any]] = []
        if not text:
            return results

        raw_terms = text.replace(",", " ").replace("，", " ").replace("、", " ").split()
        keywords = set()
        for t in raw_terms:
            t_clean = t.strip().lower()
            if len(t_clean) >= 2:
                keywords.add(t_clean)
            # 提取英文/数字与中文组合片段 (例如 '421指标' -> '421', '指标')
            for p in re.findall(r'[a-zA-Z0-9]+|[一-龥]{2,}', t_clean):
                if len(p) >= 2:
                    keywords.add(p)
            # 若中文长度 >= 4，增加二元子串 (例如 '吹氧精炼' -> '吹氧', '精炼')
            cn_chars = re.findall(r'[一-龥]', t_clean)
            if len(cn_chars) >= 4:
                for i in range(len(cn_chars) - 1):
                    keywords.add("".join(cn_chars[i:i+2]))

        if not keywords:
            keywords = {text.strip().lower()}

        for directory, root in ((self.corpus_dir, "corpus"), (self.import_dir, "import")):
            if not os.path.isdir(directory):
                continue
            for file_path in sorted(glob.glob(os.path.join(directory, "*.md"))):
                file_name = os.path.basename(file_path)
                try:
                    with open(file_path, "r", encoding="utf-8") as f:
                        content = f.read()
                except Exception:
                    continue

                for p in split_segments(content):
                    p_lower = p.lower()
                    score = 0
                    matched_kws = []
                    for kw in keywords:
                        if kw in p_lower:
                            score += p_lower.count(kw)
                            matched_kws.append(kw)
                    if score > 0:
                        clean_snippet = p.replace("\r\n", "\n").strip()
                        if len(clean_snippet) > 260:
                            clean_snippet = clean_snippet[:260] + "..."
                        results.append({
                            "source_file": file_name,
                            "source_root": root,
                            "source_path": os.path.relpath(file_path, ROOT_DIR).replace("\\", "/"),
                            "score": score,
                            "matched_keywords": list(set(matched_kws)),
                            "snippet": clean_snippet
                        })

        results.sort(key=lambda x: x["score"], reverse=True)
        top = results[:top_k]
        if log_hit:
            self._log_hit(text, top)
        return top

    def _log_hit(self, query_text: str, results: List[Dict[str, Any]]) -> None:
        """检索命中流水（追加式）：任何异常都不影响检索本身。"""
        try:
            os.makedirs(os.path.dirname(self.hits_file), exist_ok=True)
            rec = {
                "at": _now(),
                "query": query_text.strip()[:120],
                "hit_count": len(results),
                "top_score": results[0]["score"] if results else 0,
                "sources": [r["source_file"] for r in results],
            }
            with open(self.hits_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        except Exception:
            pass
