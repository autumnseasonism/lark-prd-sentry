"""
Comment Anchor - 将 AI 审查结果以评论形式精准挂到 PRD 原文段落
核心算法：
1. 拿 anchor_text + PRD blocks
2. 模糊匹配找到最相似的 block_id
3. 调飞书评论 API 回写
"""
from __future__ import annotations
import difflib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))


def anchor_findings(
    prd: dict,
    findings: list[dict],
    confidence_threshold: float = 0.7,
    max_comments: int = 10,
    dry_run: bool = True,
) -> list[dict]:
    """
    findings: [{issue, anchor_text, suggestion, confidence, severity, ...}]
    返回：[{block_id, comment_text, matched_similarity, status, ...}]
    """
    blocks = prd.get("blocks", [])
    to_post = []

    qualified = [
        f for f in findings
        if f.get("confidence", 0) >= confidence_threshold
        and f.get("anchor_text", "").strip()
    ]
    qualified.sort(key=lambda f: (_severity_rank(f.get("severity", "low")), -f.get("confidence", 0)))
    qualified = qualified[:max_comments]

    for f in qualified:
        match = _find_best_block(f["anchor_text"], blocks)
        comment_text = _compose_comment(f)
        if match:
            to_post.append({
                "block_id": match["block_id"],
                "matched_text": match["text"][:80],
                "matched_similarity": match["similarity"],
                "comment_text": comment_text,
                "anchor_text": f["anchor_text"],
                "severity": f.get("severity"),
                "status": "matched",
            })
        else:
            to_post.append({
                "block_id": None,
                "matched_text": None,
                "matched_similarity": 0.0,
                "comment_text": f"【锚定降级 - 全局评论】\n原始锚点: 「{f['anchor_text']}」\n\n" + comment_text,
                "anchor_text": f["anchor_text"],
                "severity": f.get("severity"),
                "status": "global_fallback",
            })

    # 处理没有 anchor_text 但 confidence 足够高的（作为全局评论）
    for f in findings:
        if (
            f.get("confidence", 0) >= confidence_threshold
            and not f.get("anchor_text", "").strip()
            and len(to_post) < max_comments
        ):
            to_post.append({
                "block_id": None,
                "matched_text": None,
                "matched_similarity": 0.0,
                "comment_text": "【全局问题】\n" + _compose_comment(f),
                "anchor_text": "",
                "severity": f.get("severity"),
                "status": "global_only",
            })

    if not dry_run:
        doc_id = prd.get("doc_id", "")
        for item in to_post:
            item["post_result"] = _post_comment(doc_id, item)

    return to_post


def _find_best_block(anchor_text: str, blocks: list[dict]) -> dict | None:
    """在 blocks 中找最匹配 anchor_text 的那块。"""
    if not blocks or not anchor_text.strip():
        return None

    anchor_norm = _normalize(anchor_text)
    best = None
    best_sim = 0.0

    for b in blocks:
        block_text = b.get("text", "")
        if not block_text:
            continue
        block_norm = _normalize(block_text)

        # 子串匹配优先
        if anchor_norm and (anchor_norm in block_norm or block_norm in anchor_norm):
            return {"block_id": b["block_id"], "text": block_text, "similarity": 1.0}

        sim = difflib.SequenceMatcher(None, anchor_norm, block_norm).ratio()
        if sim > best_sim:
            best_sim = sim
            best = {"block_id": b["block_id"], "text": block_text, "similarity": sim}

    if best and best_sim >= 0.4:
        return best
    return None


def _normalize(s: str) -> str:
    return re.sub(r"\s+", "", s).lower()


def _severity_rank(severity: str) -> int:
    return {"high": 0, "medium": 1, "low": 2}.get(severity, 3)


def _compose_comment(finding: dict) -> str:
    parts = []
    sev_emoji = {"high": "🔴", "medium": "🟡", "low": "🟢"}.get(finding.get("severity", ""), "⚪")
    parts.append(f"{sev_emoji} PRD Sentry · {finding.get('severity', '').upper()}")
    parts.append(f"\n问题：{finding.get('issue', '')}")
    if finding.get("suggestion"):
        parts.append(f"建议：{finding['suggestion']}")
    if finding.get("_source"):
        parts.append(f"来源：{finding['_source']}")
    parts.append(f"\n（置信度 {finding.get('confidence', 0):.2f} · 由 lark-prd-sentry 自动生成）")
    return "\n".join(parts)


def _post_comment(doc_id: str, item: dict) -> dict:
    """调飞书评论 API 真实回写。"""
    try:
        from lark_cli import run
        endpoint = f"/open-apis/drive/v1/files/{doc_id}/comments"
        payload = {
            "content": {
                "elements": [
                    {"type": "text_run", "text_run": {"text": item["comment_text"]}}
                ]
            }
        }
        if item.get("block_id"):
            payload["reply_in_block_id"] = item["block_id"]
        resp = run(
            "api", "POST", endpoint,
            "--params", '{"file_type":"docx"}',
            "--data", __import__("json").dumps(payload, ensure_ascii=False),
            timeout=30,
        )
        return {"ok": True, "response": resp}
    except Exception as e:
        return {"ok": False, "error": str(e)}
