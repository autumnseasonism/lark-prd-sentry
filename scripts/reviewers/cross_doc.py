"""
Cross-Doc Reviewer - PRD 与技术方案/测试用例的一致性校验
"""
from __future__ import annotations
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from llm_client import LLMClient


PROMPT_PATH = Path(__file__).parent.parent.parent / "references" / "prompts" / "cross-doc-check.md"


def review(
    prd: dict,
    tech_spec: dict | None,
    test_case: dict | None,
    llm: LLMClient,
) -> dict:
    if not tech_spec and not test_case:
        return {
            "inconsistencies": [],
            "summary": "未提供技术方案或测试用例，跳过跨文档校验。",
            "coverage_ratio": {},
        }

    prompt_template = PROMPT_PATH.read_text(encoding="utf-8")
    prompt = (
        prompt_template
        .replace("{{prd_content}}", prd.get("content", "")[:5000])
        .replace("{{tech_spec_content}}", (tech_spec or {}).get("content", "（未提供）")[:3000])
        .replace("{{test_case_content}}", (test_case or {}).get("content", "（未提供）")[:3000])
    )
    return llm.call_json(prompt)
