#!/usr/bin/env python3
"""
端到端离线测试 - 不依赖真实飞书 / API key
验证：
1. PRD 解析、block 切分
2. 相似 PRD 检索
3. Bug 关联
4. 三个 reviewer 输出合规 JSON（调用 mock LLM）
5. 评论锚定 block_id 命中率
6. 待办生成 / IM 卡片构建
7. Markdown 报告渲染
"""
from __future__ import annotations
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

os.environ["PRD_SENTRY_OFFLINE"] = "1"

from llm_client import LLMClient
from yaml_lite import load as yaml_load
from collectors.prd_fetcher import fetch as fetch_prd
from collectors.similar_prd_finder import find_similar
from collectors.bug_fetcher import fetch_bugs_for_prds
from reviewers import structural, historical, cross_doc
from writers import comment_anchor, im_card, task_dispatcher


PASS = []
FAIL = []


def t(name: str, cond: bool, detail: str = ""):
    if cond:
        PASS.append(name)
        print(f"  ✅ {name}")
    else:
        FAIL.append((name, detail))
        print(f"  ❌ {name}: {detail}")


def section(title: str):
    print(f"\n━━ {title} ━━")


def main():
    print("🧪 PRD Sentry 端到端离线测试\n")

    config = yaml_load((ROOT / "references" / "dimensions-default.yaml").read_text(encoding="utf-8"))
    dimensions = config.get("dimensions", [])
    llm = LLMClient(offline_mode=True, verbose=False)

    # 1. PRD 解析
    section("1. PRD 解析")
    prd = fetch_prd(str(ROOT / "examples" / "sample-prd.md"), offline=True)
    t("PRD 标题提取", prd["title"].startswith("积分商城"))
    t("block 切分", len(prd["blocks"]) >= 10, f"got {len(prd['blocks'])}")
    t("word_count > 0", prd["word_count"] > 100)

    # 2. 相似 PRD 检索
    section("2. 相似 PRD 检索")
    similar = find_similar(prd, max_results=5, offline=True,
                           offline_dir=str(ROOT / "examples" / "sample-historical"))
    t("检索到 3 份历史 PRD", len(similar) == 3, f"got {len(similar)}")
    t("相似度降序", all(similar[i]["similarity"] >= similar[i+1]["similarity"]
                     for i in range(len(similar)-1)))

    # 3. Bug 关联
    section("3. Bug 关联")
    bugs = fetch_bugs_for_prds(similar, offline=True,
                                offline_file=str(ROOT / "examples" / "sample-bugs" / "bugs.json"))
    total_bugs = sum(len(v) for v in bugs.values())
    t("Bug 总数 = 6", total_bugs == 6, f"got {total_bugs}")
    t("会员退款 v2 匹配 3 条", len(bugs.get("会员退款功能 PRD v2", [])) == 3,
      f"got {len(bugs.get('会员退款功能 PRD v2', []))}")

    # 4. 结构化 reviewer
    section("4. 结构化审查")
    s_result = structural.review(prd, dimensions, llm)
    t("返回 10 个维度", len(s_result.get("dimensions", [])) == 10,
      f"got {len(s_result.get('dimensions', []))}")
    t("overall_score 存在", "overall_score" in s_result)
    t("severe_missing_count = 3", s_result.get("severe_missing_count") == 3,
      f"got {s_result.get('severe_missing_count')}")
    t("至少 3 个 high severity finding", sum(
        1 for d in s_result["dimensions"] for f in d.get("findings", [])
        if f.get("severity") == "high"
    ) >= 3)

    # 5. 历史 reviewer
    section("5. 历史教训注入")
    h_result = historical.review(prd, similar, bugs, llm)
    t("返回 4 个教训类别", len(h_result.get("lesson_categories", [])) == 4)
    missing_count = sum(
        1 for c in h_result["lesson_categories"]
        if c.get("coverage_in_current_prd") == "missing"
    )
    t("2 个类别未覆盖", missing_count == 2, f"got {missing_count}")

    # 6. 跨文档 reviewer
    section("6. 跨文档一致性")
    tech = fetch_prd(str(ROOT / "examples" / "sample-tech-spec.md"), offline=True)
    test = fetch_prd(str(ROOT / "examples" / "sample-test-cases.md"), offline=True)
    c_result = cross_doc.review(prd, tech, test, llm)
    t("发现 2 处矛盾", len(c_result.get("inconsistencies", [])) == 2)
    t("测试覆盖率 75%", c_result.get("coverage_ratio", {}).get("test_coverage_percent") == 75.0)

    # 7. 评论锚定
    section("7. 评论锚定")
    all_findings = []
    for d in s_result["dimensions"]:
        for f in d.get("findings", []):
            all_findings.append({**f, "dimension_id": d["id"]})
    anchored = comment_anchor.anchor_findings(prd, all_findings, dry_run=True)
    matched = sum(1 for a in anchored if a["status"] == "matched")
    t("至少生成 8 条评论", len(anchored) >= 8, f"got {len(anchored)}")
    t("至少 70% 成功锚定到 block", matched / len(anchored) >= 0.7 if anchored else False,
      f"matched={matched}/{len(anchored)}")

    # 8. 待办
    section("8. 待办分派")
    top_risks = [
        {**f, "dimension_id": d["id"]}
        for d in s_result["dimensions"]
        for f in d.get("findings", [])
        if f.get("severity") == "high" and f.get("confidence", 0) >= 0.7
    ][:3]
    tasks = task_dispatcher.dispatch_tasks(
        top_risks,
        assignee_rules=config.get("output", {}).get("task_assignee_rules", []),
        prd_url="offline://sample",
        dry_run=True,
    )
    t("生成 3 个待办", len(tasks) == 3)
    t("所有 task 都是 dry_run", all(t.get("dry_run") for t in tasks))

    # 9. IM 卡片
    section("9. IM 卡片")
    full_result = {
        "structural": s_result,
        "historical": h_result,
        "cross_doc": c_result,
        "overall": {"verdict": "blocked", "top_risks": top_risks, "recommendations_summary": "test"},
    }
    card = im_card.build_card(prd, full_result)
    t("卡片有 header", "header" in card)
    t("卡片有 elements 且 > 3", len(card.get("elements", [])) > 3)
    push = im_card.send(card, "oc_mock_chat", dry_run=True)
    t("推送 dry_run 成功", push.get("ok") and push.get("dry_run"))

    # 10. YAML 解析
    section("10. YAML 解析器")
    parsed = yaml_load("""
a: 1
b: "hello"
c:
  - item1
  - item2
d:
  - name: foo
    value: 10
  - name: bar
    value: 20
e: true
""")
    t("简单字段", parsed.get("a") == 1 and parsed.get("b") == "hello")
    t("列表", parsed.get("c") == ["item1", "item2"])
    t("列表嵌套 map", len(parsed.get("d", [])) == 2
      and parsed["d"][0].get("name") == "foo" and parsed["d"][1].get("value") == 20)
    t("布尔", parsed.get("e") is True)

    # 汇总
    print("\n" + "=" * 60)
    print(f"✅ PASS: {len(PASS)}  ❌ FAIL: {len(FAIL)}")
    if FAIL:
        print("\n失败项：")
        for name, detail in FAIL:
            print(f"  - {name}: {detail}")
        sys.exit(1)
    print("🎉 全部通过")


if __name__ == "__main__":
    main()
