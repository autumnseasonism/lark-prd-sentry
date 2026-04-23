#!/usr/bin/env python3
"""
Agent-Native 数据采集器 - 纯采集,不调 LLM。

当 Claude / Cursor / 其他 Agent 直接调用本 skill 时,用此脚本:
- 采集 PRD 正文 + blocks(用于评论锚定)
- 检索相似历史 PRD
- 读取关联 Bug
- (可选)读取技术方案 / 测试用例
- 输出结构化 JSON + 3 个 prompt 模板

Agent 拿到结果后,自己完成分析(不需要再调外部 LLM),然后调用
scripts/writers/ 下的写回模块落地评论 / 待办 / IM 卡片。

用法:
  python3 scripts/gather.py --prd-url <url-or-path> [options]
  python3 scripts/gather.py demo               # 用 examples/ 数据
输出:JSON 到 stdout
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPTS_DIR.parent
sys.path.insert(0, str(SCRIPTS_DIR))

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


PROMPTS_DIR = ROOT_DIR / "references" / "prompts"


def gather(
    prd_url: str,
    config_path: str | None = None,
    tech_spec_url: str | None = None,
    test_case_url: str | None = None,
    examples_dir: str | None = None,
    bugs_file: str | None = None,
    related_wiki: list[str] | None = None,
    offline: bool = False,
) -> dict:
    """
    纯数据采集 + prompt 打包。不调 LLM。
    返回的 dict 结构可直接喂给 Agent:
    {
      "prd": {...},
      "historical_prds": [...],
      "bugs_by_prd": {...},
      "tech_spec": {...} | None,
      "test_case": {...} | None,
      "dimensions": [...],
      "prompts": {
        "structural": "...",
        "historical": "...",
        "cross_doc": "..."
      },
      "_agent_guide": "..."
    }
    """
    # 配置
    cfg_path = Path(config_path or (ROOT_DIR / "references" / "dimensions-default.yaml"))
    config = yaml_load(cfg_path.read_text(encoding="utf-8"))

    # 1. 读 PRD
    prd = fetch_prd(prd_url, offline=offline)

    # 2. 历史 PRD
    historical_prds = find_similar(
        prd,
        max_results=(config.get("historical", {}) or {}).get("max_similar_prds", 5),
        offline=offline,
        offline_dir=examples_dir,
        wiki_space_ids=related_wiki or [],
    )

    # 3. 关联 Bug
    bugs_by_prd = {}
    if historical_prds:
        bug_base = (config.get("historical", {}) or {}).get("bug_base", {}) or {}
        bugs_by_prd = fetch_bugs_for_prds(
            historical_prds,
            offline=offline,
            offline_file=bugs_file,
            app_token=bug_base.get("app_token", ""),
            table_id=bug_base.get("table_id", ""),
        )

    # 4. 跨文档
    tech_spec = fetch_prd(tech_spec_url, offline=offline) if tech_spec_url else None
    test_case = fetch_prd(test_case_url, offline=offline) if test_case_url else None

    # 5. Prompt 模板(填充数据后由 Agent 自行推理)
    prompts = _load_prompts(
        prd=prd,
        dimensions=config.get("dimensions", []),
        historical_prds=historical_prds,
        bugs_by_prd=bugs_by_prd,
        tech_spec=tech_spec,
        test_case=test_case,
    )

    return {
        "prd": prd,
        "historical_prds": historical_prds,
        "bugs_by_prd": bugs_by_prd,
        "tech_spec": tech_spec,
        "test_case": test_case,
        "dimensions": config.get("dimensions", []),
        "thresholds": config.get("thresholds", {}),
        "prompts": prompts,
        "_agent_guide": AGENT_GUIDE,
    }


def _load_prompts(
    prd: dict,
    dimensions: list,
    historical_prds: list,
    bugs_by_prd: dict,
    tech_spec: dict | None,
    test_case: dict | None,
) -> dict:
    """读取三个 prompt 模板并填充数据,返回 ready-to-use prompts。"""
    result = {}

    # Structural
    tpl = (PROMPTS_DIR / "structural-review.md").read_text(encoding="utf-8")
    dims_json = json.dumps(
        [{"id": d["id"], "name": d["name"], "description": d.get("description", ""), "checks": d.get("checks", [])} for d in dimensions],
        ensure_ascii=False, indent=2,
    )
    result["structural"] = (
        tpl.replace("{{prd_title}}", prd.get("title", ""))
           .replace("{{prd_content}}", prd.get("content", "")[:8000])
           .replace("{{dimensions_json}}", dims_json)
    )

    # Historical
    if historical_prds:
        tpl = (PROMPTS_DIR / "historical-lesson.md").read_text(encoding="utf-8")
        hist_block = _format_historical(historical_prds, bugs_by_prd)
        result["historical"] = (
            tpl.replace("{{current_prd_title}}", prd.get("title", ""))
               .replace("{{current_prd_content}}", prd.get("content", "")[:6000])
               .replace("{{historical_prds_and_bugs}}", hist_block)
        )
    else:
        result["historical"] = None

    # Cross-doc
    if tech_spec or test_case:
        tpl = (PROMPTS_DIR / "cross-doc-check.md").read_text(encoding="utf-8")
        result["cross_doc"] = (
            tpl.replace("{{prd_content}}", prd.get("content", "")[:5000])
               .replace("{{tech_spec_content}}", (tech_spec or {}).get("content", "（未提供）")[:3000])
               .replace("{{test_case_content}}", (test_case or {}).get("content", "（未提供）")[:3000])
        )
    else:
        result["cross_doc"] = None

    return result


def _format_historical(prds: list, bugs_by_prd: dict) -> str:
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


AGENT_GUIDE = """
你是当前正在调用本 skill 的 AI Agent。数据已采集完成,接下来请你自己完成分析:

1. 结构化审查
   - 读 `prompts.structural`,按其中的 JSON schema 输出 10 维度审查结果
   - 输出挂到变量 `structural_result`

2. 历史教训注入(如果 prompts.historical 非空)
   - 读 `prompts.historical`,按 schema 输出 lesson_categories
   - 输出挂到 `historical_result`

3. 跨文档一致性(如果 prompts.cross_doc 非空)
   - 读 `prompts.cross_doc`,按 schema 输出 inconsistencies
   - 输出挂到 `cross_doc_result`

4. 组装完整 ReviewResult(参考 references/output-schemas/review-result.schema.json)
   合并上述结果 + 决定 verdict (pass / needs_revision / blocked) + 提取 top_risks

5. 回写动作(可选,按用户需求决定)
   - 评论锚定:`from writers.comment_anchor import anchor_findings`
       findings 从 structural + historical + cross_doc 抽取 confidence≥0.7 的
   - IM 卡片:`from writers.im_card import build_card, send`
   - 待办分派:`from writers.task_dispatcher import dispatch_tasks`

6. 渲染报告
   - `from render import render_markdown`
   - 写到 out/ 并给用户预览

核心原则:
- 原文锚定 anchor_text 必须是 PRD 原文逐字摘录,才能精准挂到飞书 docx 的 block
- confidence < 0.7 的 finding 不要回写评论,避免污染文档
- 默认 dry-run,除非用户明确要求 --execute
""".strip()


def main() -> int:
    ap = argparse.ArgumentParser(prog="prd-sentry-gather", description="Agent-native 数据采集")
    sub = ap.add_subparsers(dest="command")

    p_run = sub.add_parser("run", help="采集并输出 JSON 到 stdout")
    p_run.add_argument("--prd-url", required=False)
    p_run.add_argument("--config", default=None)
    p_run.add_argument("--tech-spec", default=None)
    p_run.add_argument("--test-case", default=None)
    p_run.add_argument("--examples-dir", default=None)
    p_run.add_argument("--bugs-file", default=None)
    p_run.add_argument("--related-wiki", action="append", default=[])
    p_run.add_argument("--offline", action="store_true")

    sub.add_parser("demo", help="离线 demo,用 examples/ 数据")

    args = ap.parse_args()

    if args.command == "demo":
        result = gather(
            prd_url=str(ROOT_DIR / "examples" / "sample-prd.md"),
            tech_spec_url=str(ROOT_DIR / "examples" / "sample-tech-spec.md"),
            test_case_url=str(ROOT_DIR / "examples" / "sample-test-cases.md"),
            examples_dir=str(ROOT_DIR / "examples" / "sample-historical"),
            bugs_file=str(ROOT_DIR / "examples" / "sample-bugs" / "bugs.json"),
            offline=True,
        )
    elif args.command == "run":
        if not args.prd_url:
            print("❌ --prd-url 必填", file=sys.stderr)
            return 2
        result = gather(
            prd_url=args.prd_url,
            config_path=args.config,
            tech_spec_url=args.tech_spec,
            test_case_url=args.test_case,
            examples_dir=args.examples_dir,
            bugs_file=args.bugs_file,
            related_wiki=args.related_wiki,
            offline=args.offline,
        )
    else:
        ap.print_help()
        return 2

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
