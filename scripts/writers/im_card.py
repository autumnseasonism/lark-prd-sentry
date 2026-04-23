"""
IM Card - 把审查结果合成飞书交互卡片，推送到群或个人
"""
from __future__ import annotations
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))


def build_card(prd: dict, review_result: dict) -> dict:
    """
    构建飞书交互卡片 JSON（遵循飞书 message_card 规范）
    """
    overall = review_result.get("overall", {})
    structural = review_result.get("structural", {})
    historical = review_result.get("historical", {})
    cross_doc = review_result.get("cross_doc", {})

    verdict = overall.get("verdict", "needs_revision")
    verdict_color = {"pass": "green", "needs_revision": "orange", "blocked": "red"}.get(verdict, "grey")
    verdict_text = {"pass": "✅ 可进入评审", "needs_revision": "⚠️ 需要修订", "blocked": "🛑 严重缺失，建议打回"}.get(verdict)

    dims = structural.get("dimensions", [])
    pass_cnt = sum(1 for d in dims if d.get("status") == "pass")
    weak_cnt = sum(1 for d in dims if d.get("status") == "weak")
    missing_cnt = sum(1 for d in dims if d.get("status") == "missing")

    top_risks = overall.get("top_risks", [])[:3]

    elements = [
        {
            "tag": "div",
            "text": {
                "tag": "lark_md",
                "content": (
                    f"**📋 PRD 评审哨兵报告**\n\n"
                    f"**文档**：{prd.get('title', '')}\n"
                    f"**结论**：**<font color='{verdict_color}'>{verdict_text}</font>** · "
                    f"综合得分 **{structural.get('overall_score', 0)}/100**"
                )
            }
        },
        {"tag": "hr"},
        {
            "tag": "div",
            "fields": [
                {"is_short": True, "text": {"tag": "lark_md", "content": f"**✅ 通过**\n{pass_cnt} 项"}},
                {"is_short": True, "text": {"tag": "lark_md", "content": f"**⚠️ 薄弱**\n{weak_cnt} 项"}},
                {"is_short": True, "text": {"tag": "lark_md", "content": f"**❌ 缺失**\n{missing_cnt} 项"}},
            ]
        },
    ]

    if top_risks:
        risk_lines = ["\n**🔥 TOP 风险点**\n"]
        for i, r in enumerate(top_risks, 1):
            sev = {"high": "🔴", "medium": "🟡", "low": "🟢"}.get(r.get("severity", ""), "⚪")
            risk_lines.append(f"{i}. {sev} {r.get('issue', '')}")
            if r.get("suggestion"):
                risk_lines.append(f"   💡 {r['suggestion']}")
        elements.append({"tag": "div", "text": {"tag": "lark_md", "content": "\n".join(risk_lines)}})

    if historical.get("lesson_categories"):
        elements.append({"tag": "hr"})
        missing_lessons = [
            c for c in historical["lesson_categories"]
            if c.get("coverage_in_current_prd") == "missing"
        ]
        if missing_lessons:
            lines = ["**📚 历史教训提醒（当前 PRD 未覆盖）**\n"]
            for c in missing_lessons[:3]:
                lines.append(f"- ⚠️ **{c['category']}**：{c.get('recommendation', '')}")
                if c.get("historical_evidence"):
                    lines.append(f"  _历史依据：{c['historical_evidence'][0][:60]}..._")
            elements.append({"tag": "div", "text": {"tag": "lark_md", "content": "\n".join(lines)}})

    if cross_doc.get("inconsistencies"):
        elements.append({"tag": "hr"})
        lines = [f"**🔀 跨文档矛盾：{len(cross_doc['inconsistencies'])} 处**"]
        for inc in cross_doc["inconsistencies"][:2]:
            lines.append(f"- {inc.get('type')}: {inc.get('description', '')}")
        elements.append({"tag": "div", "text": {"tag": "lark_md", "content": "\n".join(lines)}})

    elements.append({"tag": "hr"})
    elements.append({
        "tag": "note",
        "elements": [
            {
                "tag": "plain_text",
                "content": "🤖 由 lark-prd-sentry 自动生成 · 详情见完整 markdown 报告"
            }
        ]
    })

    card = {
        "config": {"wide_screen_mode": True},
        "header": {
            "title": {"tag": "plain_text", "content": f"PRD 评审预检 · {prd.get('title', '')}"},
            "template": verdict_color,
        },
        "elements": elements,
    }
    return card


def send(card: dict, receive_id: str, receive_id_type: str = "chat_id", dry_run: bool = True) -> dict:
    if dry_run:
        return {"ok": True, "dry_run": True, "receive_id": receive_id, "card_preview": card}
    try:
        from lark_cli import run
        resp = run(
            "im", "msg", "send",
            "--receive-id", receive_id,
            "--receive-id-type", receive_id_type,
            "--msg-type", "interactive",
            "--content", json.dumps(card, ensure_ascii=False),
            timeout=30,
        )
        return {"ok": True, "response": resp}
    except Exception as e:
        return {"ok": False, "error": str(e)}
