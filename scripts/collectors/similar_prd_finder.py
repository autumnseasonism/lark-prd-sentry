"""
Similar PRD Finder — 从知识库检索相似历史 PRD
- online: lark-cli docs +search / wiki +search
- offline: 扫描 examples/sample-historical/
"""
from __future__ import annotations
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from collectors.prd_fetcher import fetch as fetch_prd


def find_similar(
    current_prd: dict,
    max_results: int = 5,
    offline: bool = False,
    offline_dir: str | None = None,
    wiki_space_ids: list[str] | None = None,
    similarity_method: str = "keyword",
) -> list[dict]:
    """
    返回相似 PRD 列表：
    [{"title": str, "doc_id": str, "content": str, "similarity": float, "source": "..."}]
    """
    if offline or offline_dir:
        return _find_offline(current_prd, offline_dir or "examples/sample-historical", max_results)
    return _find_online(current_prd, max_results, wiki_space_ids or [])


def _find_offline(current_prd: dict, offline_dir: str, max_results: int) -> list[dict]:
    dir_path = Path(offline_dir)
    if not dir_path.is_absolute():
        dir_path = Path.cwd() / dir_path
    if not dir_path.exists():
        return []

    candidates = []
    for md_file in dir_path.glob("*.md"):
        prd = fetch_prd(str(md_file), offline=True)
        sim = _keyword_similarity(current_prd.get("content", ""), prd.get("content", ""))
        candidates.append({
            "title": prd["title"],
            "doc_id": prd["doc_id"],
            "content": prd["content"],
            "similarity": sim,
            "source": "offline",
            "path": str(md_file),
        })

    candidates.sort(key=lambda x: -x["similarity"])
    return candidates[:max_results]


def _find_online(current_prd: dict, max_results: int, wiki_space_ids: list[str]) -> list[dict]:
    from lark_cli import run

    # 从当前 PRD 提取关键词作为搜索词
    keywords = _extract_keywords(current_prd.get("title", "") + " " + current_prd.get("content", ""))
    query = " ".join(keywords[:3])

    results: list[dict] = []
    try:
        resp = run("docs", "+search", "--query", query, timeout=60)
        items = resp.get("items", []) if isinstance(resp, dict) else resp if isinstance(resp, list) else []
        for item in items[: max_results * 2]:
            doc_id = item.get("doc_token") or item.get("obj_token") or item.get("token")
            if not doc_id or doc_id == current_prd.get("doc_id"):
                continue
            try:
                prd = fetch_prd(doc_id, offline=False)
                sim = _keyword_similarity(current_prd.get("content", ""), prd.get("content", ""))
                results.append({
                    "title": prd["title"],
                    "doc_id": prd["doc_id"],
                    "content": prd["content"],
                    "similarity": sim,
                    "source": "online",
                })
            except Exception as e:
                print(f"[similar] 跳过 {doc_id}: {e}", file=sys.stderr)
    except Exception as e:
        print(f"[similar] 搜索失败: {e}", file=sys.stderr)

    results.sort(key=lambda x: -x["similarity"])
    return results[:max_results]


def _extract_keywords(text: str) -> list[str]:
    """简单关键词提取：去重保序，过滤常见停用词。"""
    words = re.findall(r"[一-龥a-zA-Z]{2,}", text)
    stop = {"需求", "文档", "PRD", "功能", "设计", "系统", "用户", "进行", "支持"}
    seen = set()
    result = []
    for w in words:
        if w in stop or w in seen:
            continue
        seen.add(w)
        result.append(w)
    return result


def _keyword_similarity(a: str, b: str) -> float:
    """简易关键词 Jaccard 相似度（中文按 2 字滑窗）。"""
    def tokens(s: str) -> set:
        s = re.sub(r"\s+", "", s.lower())
        # 英文按单词、中文按 2 字 n-gram
        eng = set(re.findall(r"[a-z]{3,}", s))
        chinese = re.findall(r"[一-龥]+", s)
        ngrams = set()
        for seg in chinese:
            for i in range(len(seg) - 1):
                ngrams.add(seg[i : i + 2])
        return eng | ngrams

    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return 0.0
    inter = ta & tb
    union = ta | tb
    return round(len(inter) / len(union), 4)


if __name__ == "__main__":
    current = fetch_prd(sys.argv[1] if len(sys.argv) > 1 else "examples/sample-prd.md", offline=True)
    results = find_similar(current, max_results=5, offline=True)
    for r in results:
        print(f"[sim={r['similarity']:.3f}] {r['title']} ({r['source']})")
