#!/usr/bin/env python3
"""
端到端离线测试(v2 · agent-native)
- 不依赖外部 LLM、不依赖真实飞书
- 验证:
  1. PRD 解析、block 切分
  2. 相似 PRD 检索 / Bug 关联
  3. gather.py 输出结构(含 3 个填好数据的 prompt)
  4. comment_anchor 锚定算法命中率
  5. im_card 构建 + task_dispatcher 分派
  6. render markdown 渲染
  7. write.py CLI 4 子命令连通性
  8. YAML lite 解析
"""
from __future__ import annotations
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        sys.stderr.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        pass

from yaml_lite import load as yaml_load
from collectors.prd_fetcher import fetch as fetch_prd
from collectors.similar_prd_finder import find_similar
from collectors.bug_fetcher import fetch_bugs_for_prds
from writers import comment_anchor, im_card, task_dispatcher
from render import render_markdown, render_summary
from gather import gather, GatherError


PASS: list[str] = []
FAIL: list[tuple[str, str]] = []


def t(name: str, cond: bool, detail: str = "") -> None:
    if cond:
        PASS.append(name)
        print(f"  ✅ {name}")
    else:
        FAIL.append((name, detail))
        print(f"  ❌ {name}: {detail}")


def section(title: str) -> None:
    print(f"\n━━ {title} ━━")


def _py() -> str:
    return sys.executable or "python3"


def main() -> int:
    print("🧪 PRD Sentry v2 E2E 测试(agent-native)\n")

    # 1. PRD 解析
    section("1. PRD 解析")
    prd = fetch_prd(str(ROOT / "examples" / "sample-prd.md"), offline=True)
    t("PRD 标题提取", prd["title"].startswith("积分商城"))
    t("block 切分 ≥ 10", len(prd["blocks"]) >= 10, f"got {len(prd['blocks'])}")
    t("word_count > 100", prd["word_count"] > 100)

    # 2. 相似 PRD + Bug
    section("2. 相似 PRD + Bug")
    similar = find_similar(prd, max_results=5, offline=True,
                           offline_dir=str(ROOT / "examples" / "sample-historical"))
    t("检索到 3 份历史 PRD", len(similar) == 3, f"got {len(similar)}")
    bugs = fetch_bugs_for_prds(similar, offline=True,
                                offline_file=str(ROOT / "examples" / "sample-bugs" / "bugs.json"))
    total_bugs = sum(len(v) for v in bugs.values())
    t("Bug 总数 = 6", total_bugs == 6, f"got {total_bugs}")

    # 3. gather.py 输出结构
    section("3. gather.py 输出结构")
    bundle = gather(
        prd_url=str(ROOT / "examples" / "sample-prd.md"),
        tech_spec_url=str(ROOT / "examples" / "sample-tech-spec.md"),
        test_case_url=str(ROOT / "examples" / "sample-test-cases.md"),
        examples_dir=str(ROOT / "examples" / "sample-historical"),
        bugs_file=str(ROOT / "examples" / "sample-bugs" / "bugs.json"),
        offline=True,
    )
    required_top_keys = {"prd", "historical_prds", "bugs_by_prd", "tech_spec",
                         "test_case", "dimensions", "thresholds", "prompts", "_agent_guide"}
    t("gather 输出含所有顶层键", required_top_keys <= set(bundle.keys()),
      f"missing: {required_top_keys - set(bundle.keys())}")
    t("structural prompt 非空",
      isinstance(bundle["prompts"].get("structural"), str)
      and len(bundle["prompts"]["structural"]) > 200)
    t("historical prompt 非 null", bundle["prompts"].get("historical") is not None)
    t("cross_doc prompt 非 null", bundle["prompts"].get("cross_doc") is not None)
    t("_agent_guide 含三步提示",
      "步骤 1" in bundle["_agent_guide"] and "write.py" in bundle["_agent_guide"])

    # 4. gather 错误分支
    section("4. gather 错误分支")
    try:
        gather(prd_url="")
        t("空 prd_url 抛 ValueError", False, "no exception raised")
    except ValueError:
        t("空 prd_url 抛 ValueError", True)
    except Exception as e:
        t("空 prd_url 抛 ValueError", False, f"wrong type: {type(e).__name__}")

    try:
        gather(prd_url="nonexistent.md", offline=True)
        t("不存在 PRD 抛 FileNotFoundError", False)
    except FileNotFoundError:
        t("不存在 PRD 抛 FileNotFoundError", True)
    except Exception as e:
        t("不存在 PRD 抛 FileNotFoundError", False, f"wrong: {type(e).__name__}")

    # 5. 评论锚定
    section("5. 评论锚定算法")
    fake_findings = [
        {"issue": "24h 审核无超时兜底",
         "anchor_text": "系统需在 24 小时内完成审核",
         "suggestion": "补充超时处理", "confidence": 0.9, "severity": "high"},
        {"issue": "审核人员权限未分级",
         "anchor_text": "审核人员可在后台审核退款申请",
         "suggestion": "按金额分级", "confidence": 0.8, "severity": "high"},
        {"issue": "无埋点说明", "anchor_text": "",
         "suggestion": "补埋点章节", "confidence": 0.95, "severity": "high"},
    ]
    anchored = comment_anchor.anchor_findings(prd, fake_findings, dry_run=True)
    t("锚定 3 条", len(anchored) == 3, f"got {len(anchored)}")
    matched = sum(1 for a in anchored if a["status"] == "matched")
    t("至少 2 条精准锚定到 block", matched >= 2, f"matched={matched}")
    t("空 anchor_text 降级为 global_only",
      any(a["status"] == "global_only" for a in anchored))

    # 6. IM 卡片
    section("6. IM 卡片")
    fake_result = {
        "structural": {"dimensions": [{"status": "missing", "name": "X", "findings": []}],
                       "overall_score": 56, "summary": "..."},
        "historical": {"lesson_categories": [], "summary": ""},
        "cross_doc": {"inconsistencies": [], "summary": ""},
        "overall": {"verdict": "blocked",
                    "top_risks": fake_findings[:2],
                    "recommendations_summary": "需修订"},
    }
    card = im_card.build_card(prd, fake_result)
    t("卡片有 header", "header" in card)
    t("卡片有 elements > 3", len(card.get("elements", [])) > 3)

    # 7. 任务分派
    section("7. 任务分派")
    tasks = task_dispatcher.dispatch_tasks(fake_findings, prd_url="offline://x", dry_run=True)
    t("生成 3 个待办", len(tasks) == 3)
    t("所有 task 都是 dry_run", all(t.get("dry_run") for t in tasks))

    # 8. markdown 渲染
    section("8. Markdown 渲染")
    md = render_markdown({
        "prd": {"title": prd["title"]},
        "generated_at": "2026-04-22T10:00:00",
        "mode": "full",
        **fake_result,
    })
    t("markdown 有标题", md.startswith("# PRD"))
    t("markdown 含 verdict", "BLOCKED" in md)
    summary_line = render_summary({**fake_result})
    t("render_summary 含 verdict", "blocked" in summary_line)

    # 9. write.py CLI 端到端(subprocess)
    section("9. write.py CLI subprocess 连通")
    # 先落地两个文件
    prd_tmp = ROOT / "_test_prd.json"
    findings_tmp = ROOT / "_test_findings.json"
    try:
        prd_tmp.write_text(json.dumps(prd, ensure_ascii=False), encoding="utf-8")
        findings_tmp.write_text(json.dumps(fake_findings, ensure_ascii=False), encoding="utf-8")

        env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
        cmd = [_py(), str(SCRIPTS / "write.py"), "comments",
               "--prd", str(prd_tmp), "--findings", str(findings_tmp)]
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              encoding="utf-8", env=env, timeout=30)
        t("comments 子命令 exit=0", proc.returncode == 0,
          f"stderr: {proc.stderr[:200]}")
        try:
            out = json.loads(proc.stdout)
            t("comments 输出合法 JSON", True)
            t("comments 有 matched 字段", "matched" in out)
        except json.JSONDecodeError as e:
            t("comments 输出合法 JSON", False, str(e)[:80])

        # tasks
        risks_tmp = ROOT / "_test_risks.json"
        risks_tmp.write_text(json.dumps(fake_findings[:2], ensure_ascii=False), encoding="utf-8")
        cmd = [_py(), str(SCRIPTS / "write.py"), "tasks",
               "--risks", str(risks_tmp), "--prd-url", "offline://x"]
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              encoding="utf-8", env=env, timeout=30)
        t("tasks 子命令 exit=0", proc.returncode == 0)
        risks_tmp.unlink()
    finally:
        prd_tmp.unlink(missing_ok=True)
        findings_tmp.unlink(missing_ok=True)

    # 10. YAML 解析
    section("10. YAML 解析器")
    parsed = yaml_load("""
a: 1
b: "hello"
c:
  - item1
  - item2
e: true
""")
    t("简单字段", parsed.get("a") == 1 and parsed.get("b") == "hello")
    t("列表", parsed.get("c") == ["item1", "item2"])
    t("布尔", parsed.get("e") is True)

    # 11. dimensions-default.yaml 无 llm: 段
    section("11. 配置文件干净度")
    cfg_text = (ROOT / "references" / "dimensions-default.yaml").read_text(encoding="utf-8")
    t("yaml 无 llm: 段落(v2 已删)", "\nllm:" not in cfg_text)
    cfg = yaml_load(cfg_text)
    t("配置仍能加载 10 个 dimensions", len(cfg.get("dimensions", [])) == 10)

    # 汇总
    print("\n" + "=" * 60)
    print(f"✅ PASS: {len(PASS)}  ❌ FAIL: {len(FAIL)}")
    if FAIL:
        print("\n失败项:")
        for name, detail in FAIL:
            print(f"  - {name}: {detail}")
        return 1
    print("🎉 全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
