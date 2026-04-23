"""
Historical Reviewer - 基于历史 PRD + Bug 的教训注入
"""
from __future__ import annotations
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from llm_client import LLMClient


PROMPT_PATH = Path(__file__).parent.parent.parent / "references" / "prompts" / "historical-lesson.md"


def review(
    current_prd: dict,
    historical_prds: list[dict],
    bugs_by_prd: dict[str, list[dict]],
    llm: LLMClient,
) -> dict:
    """
    current_prd: {title, content, ...}
    historical_prds: 相似历史 PRD 列表
    bugs_by_prd: {prd_title: [bug_record, ...]}
    """
    if not historical_prds:
        return {
            "lesson_categories": [],
            "summary": "未找到相似历史 PRD，跳过历史教训注入。",
            "missing_categories_count": 0,
        }

    prompt_template = PROMPT_PATH.read_text(encoding="utf-8")
    historical_block = _format_historical(historical_prds, bugs_by_prd)

    prompt = (
        prompt_template
        .replace("{{current_prd_title}}", current_prd.get("title", ""))
        .replace("{{current_prd_content}}", current_prd.get("content", "")[:6000])
        .replace("{{historical_prds_and_bugs}}", historical_block)
    )
    result = llm.call_json(prompt)
    result.setdefault("missing_categories_count", sum(
        1 for c in result.get("lesson_categories", [])
        if c.get("coverage_in_current_prd") == "missing"
    ))
    return result


def _format_historical(prds: list[dict], bugs_by_prd: dict[str, list[dict]]) -> str:
    parts = []
    for i, prd in enumerate(prds, 1):
        title = prd.get("title", "")
        content_preview = prd.get("content", "")[:1500]
        bugs = bugs_by_prd.get(title, [])
        parts.append(f"--- 历史 PRD {i}: {title} ---")
        parts.append(f"PRD 摘要:\n{content_preview}\n")
        if bugs:
            parts.append("上线后暴露的问题（来自 Bug 表）:")
            for b in bugs:
                parts.append(
                    f"- [{b.get('level', '?')}] {b.get('bug_id', '')}: "
                    f"{b.get('title', '')}（根因: {b.get('root_cause', '')}; "
                    f"影响: {b.get('loss_estimate', '')}）"
                )
        else:
            parts.append("（未关联 Bug 记录）")
        parts.append("")
    return "\n".join(parts)
