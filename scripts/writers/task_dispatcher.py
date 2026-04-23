"""
Task Dispatcher - 把 TOP-N 风险点转为飞书待办并 @ owner
"""
from __future__ import annotations
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))


def dispatch_tasks(
    top_risks: list[dict],
    assignee_rules: list[dict] | None = None,
    default_assignee: str | None = None,
    prd_url: str = "",
    dry_run: bool = True,
) -> list[dict]:
    """
    top_risks: [{issue, suggestion, severity, dimension_id, ...}]
    assignee_rules: [{dimension: "xxx", assignee_role: "yyy"}]
    """
    results = []
    for risk in top_risks:
        assignee = _resolve_assignee(risk, assignee_rules, default_assignee)
        summary = _build_summary(risk)
        due_in_days = {"high": 1, "medium": 3, "low": 7}.get(risk.get("severity", "medium"), 3)

        task = {
            "summary": summary,
            "description": _build_description(risk, prd_url),
            "assignee": assignee,
            "severity": risk.get("severity"),
            "due_in_days": due_in_days,
        }

        if dry_run:
            task["dry_run"] = True
            results.append(task)
        else:
            task["result"] = _create_task(task)
            results.append(task)
    return results


def _resolve_assignee(risk: dict, rules: list[dict] | None, default: str | None) -> str | None:
    if not rules:
        return default
    dim_id = risk.get("dimension_id", "")
    for rule in rules:
        if rule.get("dimension") == dim_id:
            return rule.get("assignee_role") or rule.get("assignee") or default
    return default


def _build_summary(risk: dict) -> str:
    sev_emoji = {"high": "🔴", "medium": "🟡", "low": "🟢"}.get(risk.get("severity", ""), "⚪")
    return f"{sev_emoji} PRD 风险点：{risk.get('issue', '')[:60]}"


def _build_description(risk: dict, prd_url: str) -> str:
    parts = [
        f"由 PRD Sentry 自动识别的风险点，评审会前请确认处理。",
        f"\n**问题**：{risk.get('issue', '')}",
    ]
    if risk.get("suggestion"):
        parts.append(f"**建议**：{risk['suggestion']}")
    if risk.get("anchor_text"):
        parts.append(f"**原文**：{risk['anchor_text']}")
    if prd_url:
        parts.append(f"**PRD**：{prd_url}")
    parts.append(f"\n_severity={risk.get('severity')} confidence={risk.get('confidence', 0):.2f}_")
    return "\n".join(parts)


def _create_task(task: dict) -> dict:
    try:
        from lark_cli import run
        args = [
            "task", "+create",
            "--summary", task["summary"],
            "--description", task["description"],
        ]
        if task.get("assignee"):
            args.extend(["--assignee", task["assignee"]])
        resp = run(*args, timeout=30)
        return {"ok": True, "response": resp}
    except Exception as e:
        return {"ok": False, "error": str(e)}
