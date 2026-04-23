"""
审查结果渲染器 - 把 ReviewResult 渲染为 Markdown / 简要文本
"""
from __future__ import annotations


_VERDICT_EMOJI = {"pass": "✅", "needs_revision": "⚠️", "blocked": "🛑"}
_STATUS_EMOJI = {"pass": "✅", "weak": "⚠️", "missing": "❌"}
_COVERAGE_EMOJI = {"covered": "✅", "partial": "🟡", "missing": "❌"}
_SEVERITY_EMOJI = {"high": "🔴", "medium": "🟡", "low": "🟢"}


def render_markdown(result: dict) -> str:
    prd = result.get("prd", {})
    overall = result.get("overall", {})
    lines: list[str] = []

    # Header
    lines.append("# PRD 评审哨兵报告")
    lines.append(f"\n- **文档**：{prd.get('title', '')}")
    lines.append(f"- **生成时间**：{result.get('generated_at', '')}")
    lines.append(f"- **审查模式**：{result.get('mode', '')}")
    verdict = overall.get("verdict", "")
    lines.append(f"- **结论**：{_VERDICT_EMOJI.get(verdict, '❓')} **{verdict.upper()}**")
    lines.append(f"- **建议**：{overall.get('recommendations_summary', '')}\n")

    _render_structural(result.get("structural", {}), lines)
    _render_historical(result.get("historical", {}), lines)
    _render_cross_doc(result.get("cross_doc", {}), lines)
    _render_top_risks(overall.get("top_risks", []), lines)
    _render_actions(result.get("actions", {}), lines)

    lines.append("---")
    lines.append("_由 [lark-prd-sentry](../SKILL.md) 自动生成_")
    return "\n".join(lines)


def render_summary(result: dict) -> str:
    """一行摘要。CI 或 IM 预览用。"""
    overall = result.get("overall", {})
    s = result.get("structural", {})
    verdict = overall.get("verdict", "")
    score = s.get("overall_score", 0)
    severe = s.get("severe_missing_count", 0)
    return (
        f"{_VERDICT_EMOJI.get(verdict, '?')} {verdict} · "
        f"score={score}/100 · severe_missing={severe} · "
        f"top_risks={len(overall.get('top_risks', []))}"
    )


def _render_structural(s: dict, lines: list[str]) -> None:
    if not s.get("dimensions"):
        return
    lines.append(f"## 一、结构化审查（{s.get('overall_score', 0)}/100）\n")
    lines.append(f"> {s.get('summary', '')}\n")
    lines.append("| 维度 | 状态 | 得分 | 主要问题 |")
    lines.append("|---|---|---|---|")
    for d in s["dimensions"]:
        status_emoji = _STATUS_EMOJI.get(d.get("status"), "❓")
        issues = "; ".join(f.get("issue", "")[:40] for f in d.get("findings", [])[:2]) or "—"
        lines.append(
            f"| {d.get('name')} | {status_emoji} {d.get('status')} | "
            f"{d.get('score', 0)} | {issues} |"
        )
    lines.append("")

    lines.append("### 详细发现\n")
    for d in s["dimensions"]:
        if not d.get("findings"):
            continue
        lines.append(f"**{d.get('name')}** ({d.get('status')})")
        for f in d["findings"]:
            sev = _SEVERITY_EMOJI.get(f.get("severity", ""), "⚪")
            lines.append(f"- {sev} {f.get('issue')} _(conf={f.get('confidence', 0):.2f})_")
            if f.get("anchor_text"):
                lines.append(f"  - 原文：「{f['anchor_text']}」")
            if f.get("suggestion"):
                lines.append(f"  - 建议：{f['suggestion']}")
        lines.append("")


def _render_historical(h: dict, lines: list[str]) -> None:
    if not h.get("lesson_categories"):
        return
    lines.append("## 二、历史教训注入\n")
    lines.append(f"> {h.get('summary', '')}\n")
    for c in h["lesson_categories"]:
        cov_emoji = _COVERAGE_EMOJI.get(c.get("coverage_in_current_prd"), "?")
        lines.append(f"### {cov_emoji} {c.get('category')}")
        lines.append(f"- 类别说明：{c.get('category_description', '')}")
        lines.append(f"- 当前 PRD 覆盖：**{c.get('coverage_in_current_prd')}**")
        if c.get("historical_evidence"):
            lines.append("- 历史依据：")
            for e in c["historical_evidence"]:
                lines.append(f"  - {e}")
        if c.get("evidence_in_current_prd"):
            lines.append(f"- 当前 PRD 原文：「{c['evidence_in_current_prd']}」")
        if c.get("recommendation"):
            lines.append(f"- 💡 建议：{c['recommendation']}")
        lines.append("")


def _render_cross_doc(cd: dict, lines: list[str]) -> None:
    if not cd.get("inconsistencies"):
        return
    lines.append("## 三、跨文档一致性\n")
    lines.append(f"> {cd.get('summary', '')}\n")
    if cd.get("coverage_ratio"):
        cr = cd["coverage_ratio"]
        lines.append(
            f"- 测试覆盖率：**{cr.get('test_coverage_percent', 0)}%** "
            f"({cr.get('prd_scenarios_in_test', 0)}/{cr.get('prd_scenarios_total', 0)})\n"
        )
    for inc in cd["inconsistencies"]:
        sev = _SEVERITY_EMOJI.get(inc.get("severity", ""), "⚪")
        lines.append(f"- {sev} **{inc.get('type')}**: {inc.get('description')}")
        lines.append(f"  - PRD：「{inc.get('prd_excerpt', '')}」")
        lines.append(f"  - {inc.get('other_doc', '?')}: 「{inc.get('other_excerpt', '')}」")
        if inc.get("recommendation"):
            lines.append(f"  - 💡 {inc['recommendation']}")
    lines.append("")


def _render_top_risks(top: list, lines: list[str]) -> None:
    if not top:
        return
    lines.append("## 四、TOP 风险点（建议转为待办）\n")
    for i, r in enumerate(top, 1):
        sev = _SEVERITY_EMOJI.get(r.get("severity", ""), "⚪")
        lines.append(f"{i}. {sev} {r.get('issue', '')}")
        if r.get("suggestion"):
            lines.append(f"   - 💡 {r['suggestion']}")
        lines.append(
            f"   - _来源：{r.get('_source', '')} · 置信度 {r.get('confidence', 0):.2f}_"
        )
    lines.append("")


def _render_actions(actions: dict, lines: list[str]) -> None:
    if not actions:
        return
    lines.append("## 五、执行动作（dry-run 预览）\n")
    if actions.get("comments"):
        matched = sum(1 for a in actions["comments"] if a.get("status") == "matched")
        total = len(actions["comments"])
        lines.append(f"- 📝 评论锚定：{total} 条")
        lines.append(f"  - matched={matched} / global_fallback={total - matched}")
    if actions.get("tasks"):
        lines.append(f"- 📋 创建待办：{len(actions['tasks'])} 条")
        for t in actions["tasks"]:
            lines.append(
                f"  - {t['summary']} (assignee={t.get('assignee')}, due={t['due_in_days']}d)"
            )
    if actions.get("im_card"):
        push = actions["im_card"].get("push", {})
        lines.append(f"- 💬 IM 卡片：ok={push.get('ok')} dry_run={push.get('dry_run', False)}")
    lines.append("")
