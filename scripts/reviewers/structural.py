"""
Structural Reviewer - 10 维度结构化审查
"""
from __future__ import annotations
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from llm_client import LLMClient


PROMPT_PATH = Path(__file__).parent.parent.parent / "references" / "prompts" / "structural-review.md"


def review(prd: dict, dimensions: list[dict], llm: LLMClient) -> dict:
    """
    prd: {title, content, ...}
    dimensions: [{id, name, description, checks}, ...]
    返回：{"dimensions": [...], "summary": str, "overall_score": int, "severe_missing_count": int}
    """
    if not prd.get("content", "").strip():
        return {
            "dimensions": [],
            "summary": "PRD 正文为空，无法做结构化审查",
            "overall_score": 0,
            "severe_missing_count": 0,
        }
    if not dimensions:
        return {
            "dimensions": [],
            "summary": "未配置审查维度",
            "overall_score": 0,
            "severe_missing_count": 0,
        }
    prompt_template = PROMPT_PATH.read_text(encoding="utf-8")
    dims_for_prompt = [
        {
            "id": d["id"],
            "name": d["name"],
            "description": d.get("description", ""),
            "checks": d.get("checks", []),
        }
        for d in dimensions
    ]
    prompt = (
        prompt_template
        .replace("{{prd_title}}", prd.get("title", ""))
        .replace("{{prd_content}}", prd.get("content", "")[:8000])
        .replace("{{dimensions_json}}", json.dumps(dims_for_prompt, ensure_ascii=False, indent=2))
    )
    result = llm.call_json(prompt)
    # 确保每个输入维度都有输出，缺失的补空条目
    input_ids = {d["id"] for d in dimensions}
    output_ids = {d.get("id") for d in result.get("dimensions", [])}
    for missing in input_ids - output_ids:
        result.setdefault("dimensions", []).append({
            "id": missing,
            "name": next((d["name"] for d in dimensions if d["id"] == missing), missing),
            "status": "missing",
            "score": 0,
            "findings": [],
        })
    result.setdefault("severe_missing_count", sum(
        1 for d in result.get("dimensions", []) if d.get("status") == "missing"
    ))
    return result
