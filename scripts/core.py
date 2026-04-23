"""
核心审查流程 - 纯函数 review_prd(options) -> result
所有 CLI、评审会联动、审批 webhook 都应调用此函数，不要各自拼 argparse.Namespace。

退出码规范（供调用方遵循）：
  EXIT_PASS                0  verdict=pass，全流程成功
  EXIT_FATAL               1  致命错误（读不到 PRD 等）
  EXIT_BAD_ARGS            2  参数错误 / 未登录
  EXIT_BLOCKED             3  verdict=blocked（给 CI / 审批流使用）
  EXIT_PARTIAL_DEGRADED    4  部分 reviewer 失败降级，产出可用但不完整
"""
from __future__ import annotations
import json
import sys
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

SCRIPTS_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPTS_DIR.parent
sys.path.insert(0, str(SCRIPTS_DIR))

from llm_client import from_config as llm_from_config
from yaml_lite import load as yaml_load
from collectors.prd_fetcher import fetch as fetch_prd
from collectors.similar_prd_finder import find_similar
from collectors.bug_fetcher import fetch_bugs_for_prds
from reviewers import structural, historical, cross_doc
from writers import comment_anchor, im_card, task_dispatcher


# ===== 退出码 =====
EXIT_PASS = 0
EXIT_FATAL = 1
EXIT_BAD_ARGS = 2
EXIT_BLOCKED = 3
EXIT_PARTIAL_DEGRADED = 4


@dataclass
class ReviewOptions:
    """审查请求参数。所有调用方填此结构，不要直接传 Namespace。"""

    prd_url: str
    config_path: str = str(ROOT_DIR / "references" / "dimensions-default.yaml")
    mode: str = "full"  # full | quick | structural-only | historical-only | cross-doc-only
    post_comments: bool = False
    create_tasks: bool = False
    send_im: str | None = None  # chat_id；None 则不推送
    tech_spec_url: str | None = None
    test_case_url: str | None = None
    examples_dir: str | None = None
    bugs_file: str | None = None
    related_wiki: list[str] = field(default_factory=list)
    related_base: str | None = None
    offline: bool = False
    execute: bool = False  # dry_run = not execute
    verbose: bool = False
    log: Callable[[str], None] | None = None

    @property
    def dry_run(self) -> bool:
        return not self.execute


@dataclass
class ReviewResult:
    """审查结果。含最终产出 + 过程中的降级信息。"""

    data: dict
    exit_code: int
    degraded_modules: list[str] = field(default_factory=list)
    elapsed_seconds: float = 0.0

    def to_dict(self) -> dict:
        return {
            **self.data,
            "_meta": {
                "exit_code": self.exit_code,
                "degraded_modules": self.degraded_modules,
                "elapsed_seconds": self.elapsed_seconds,
            },
        }


def review_prd(options: ReviewOptions) -> ReviewResult:
    """
    执行一次 PRD 审查的主流程。纯函数：给它 options，拿到 result；不做任何 CLI I/O。

    调用方（CLI / pre_review / 审批 webhook）负责：
      - 参数收集（argparse / webhook payload / SDK 调用）
      - 结果渲染（markdown / JSON / 飞书卡片）
      - 根据 result.exit_code 决定进程返回值
    """
    t0 = time.time()
    log = options.log or (lambda _msg: None)
    degraded: list[str] = []

    # 1. 读配置
    try:
        config = yaml_load(Path(options.config_path).read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError) as e:
        return ReviewResult(
            data={"error": f"配置读取失败: {e}"},
            exit_code=EXIT_FATAL,
            elapsed_seconds=time.time() - t0,
        )

    dimensions = config.get("dimensions", [])
    thresholds = config.get("thresholds", {})
    llm_cfg = config.get("llm", {})
    output_cfg = config.get("output", {})

    # 2. 读 PRD
    log(f"[1/6] 读取 PRD: {options.prd_url}")
    try:
        prd = fetch_prd(options.prd_url, offline=options.offline)
    except (FileNotFoundError, ValueError) as e:
        return ReviewResult(
            data={"error": f"PRD 读取失败: {e}", "prd_url": options.prd_url},
            exit_code=EXIT_FATAL,
            elapsed_seconds=time.time() - t0,
        )
    log(f"      标题: {prd['title']} · {prd['word_count']} 字 · {len(prd['blocks'])} blocks")

    result: dict[str, Any] = {
        "prd": {
            "url": options.prd_url,
            "title": prd["title"],
            "doc_id": prd["doc_id"],
            "word_count": prd["word_count"],
        },
        "generated_at": datetime.now().isoformat(),
        "mode": options.mode,
        "structural": {},
        "historical": {},
        "cross_doc": {},
        "overall": {},
    }

    # 3. LLM 初始化
    llm = llm_from_config(llm_cfg, offline_mode=options.offline, verbose=options.verbose)

    # 4. 结构化审查
    if options.mode in ("full", "quick", "structural-only"):
        log(f"[2/6] 结构化审查（{len(dimensions)} 维度）...")
        try:
            result["structural"] = structural.review(prd, dimensions, llm)
            log(
                f"      overall_score={result['structural'].get('overall_score', 0)} "
                f"severe_missing={result['structural'].get('severe_missing_count', 0)}"
            )
        except Exception as e:
            log(f"      ❌ 结构化审查失败: {e}")
            degraded.append("structural")
            result["structural"] = {"error": str(e), "dimensions": []}

    # 5. 历史复盘
    if options.mode in ("full", "historical-only"):
        log("[3/6] 检索历史相似 PRD...")
        try:
            historical_prds = find_similar(
                prd,
                max_results=(config.get("historical", {}) or {}).get("max_similar_prds", 5),
                offline=options.offline,
                offline_dir=options.examples_dir,
                wiki_space_ids=options.related_wiki or [],
            )
            log(f"      找到 {len(historical_prds)} 份相似 PRD")
        except Exception as e:
            log(f"      ❌ 历史 PRD 检索失败: {e}")
            historical_prds = []
            degraded.append("similar_prd_finder")

        bugs_by_prd: dict = {}
        if historical_prds:
            log("[4/6] 读取关联 Bug...")
            try:
                bugs_by_prd = fetch_bugs_for_prds(
                    historical_prds,
                    offline=options.offline,
                    offline_file=options.bugs_file,
                    app_token=((config.get("historical", {}) or {}).get("bug_base", {}) or {}).get("app_token", ""),
                    table_id=((config.get("historical", {}) or {}).get("bug_base", {}) or {}).get("table_id", ""),
                )
                total_bugs = sum(len(v) for v in bugs_by_prd.values())
                log(f"      共 {total_bugs} 条历史 Bug")
            except Exception as e:
                log(f"      ❌ Bug 读取失败: {e}")
                degraded.append("bug_fetcher")

            log("      调用 LLM 做教训归纳与对照...")
            try:
                result["historical"] = historical.review(prd, historical_prds, bugs_by_prd, llm)
                log(f"      未覆盖类别数: {result['historical'].get('missing_categories_count', 0)}")
            except Exception as e:
                log(f"      ❌ 历史复盘失败: {e}")
                degraded.append("historical")
                result["historical"] = {"error": str(e), "lesson_categories": []}

    # 6. 跨文档校验
    if options.mode in ("full", "cross-doc-only") and (options.tech_spec_url or options.test_case_url):
        log("[5/6] 跨文档一致性校验...")
        try:
            tech = fetch_prd(options.tech_spec_url, offline=options.offline) if options.tech_spec_url else None
            test = fetch_prd(options.test_case_url, offline=options.offline) if options.test_case_url else None
            result["cross_doc"] = cross_doc.review(prd, tech, test, llm)
            log(f"      发现 {len(result['cross_doc'].get('inconsistencies', []))} 处矛盾")
        except Exception as e:
            log(f"      ❌ 跨文档校验失败: {e}")
            degraded.append("cross_doc")
            result["cross_doc"] = {"error": str(e), "inconsistencies": []}

    # 7. 汇总 overall
    result["overall"] = _build_overall(result, thresholds)

    # 8. 回写动作（评论 / 任务 / IM）
    log(f"[6/6] 后续动作（dry_run={options.dry_run}）...")
    actions: dict = {}

    if options.post_comments:
        try:
            findings = _collect_findings_for_comments(result)
            anchored = comment_anchor.anchor_findings(
                prd, findings,
                confidence_threshold=thresholds.get("comment_confidence", 0.7),
                max_comments=thresholds.get("auto_comment_max", 10),
                dry_run=options.dry_run,
            )
            actions["comments"] = anchored
            matched = sum(1 for a in anchored if a["status"] == "matched")
            log(f"      评论锚定: {len(anchored)} 条 (matched={matched})")
        except Exception as e:
            log(f"      ❌ 评论锚定失败: {e}")
            degraded.append("comment_anchor")

    if options.create_tasks:
        try:
            top_n = thresholds.get("high_risk_task_count", 3)
            tasks = task_dispatcher.dispatch_tasks(
                result["overall"].get("top_risks", [])[:top_n],
                assignee_rules=output_cfg.get("task_assignee_rules", []),
                prd_url=options.prd_url,
                dry_run=options.dry_run,
            )
            actions["tasks"] = tasks
            log(f"      待办创建: {len(tasks)} 条")
        except Exception as e:
            log(f"      ❌ 待办创建失败: {e}")
            degraded.append("task_dispatcher")

    if options.send_im:
        try:
            card = im_card.build_card(prd, result)
            push = im_card.send(card, options.send_im, dry_run=options.dry_run)
            actions["im_card"] = {"card": card, "push": push}
            log(f"      IM 推送: ok={push.get('ok')}")
        except Exception as e:
            log(f"      ❌ IM 推送失败: {e}")
            degraded.append("im_card")

    result["actions"] = actions

    # 9. 退出码决策
    verdict = result["overall"].get("verdict", "pass")
    if verdict == "blocked":
        exit_code = EXIT_BLOCKED
    elif degraded:
        exit_code = EXIT_PARTIAL_DEGRADED
    else:
        exit_code = EXIT_PASS

    return ReviewResult(
        data=result,
        exit_code=exit_code,
        degraded_modules=degraded,
        elapsed_seconds=time.time() - t0,
    )


# ===== 以下为流程内部辅助函数 =====

def _collect_findings_for_comments(result: dict) -> list[dict]:
    findings: list[dict] = []
    for d in result.get("structural", {}).get("dimensions", []):
        for f in d.get("findings", []):
            findings.append({**f, "dimension_id": d.get("id"), "_source": f"结构化·{d.get('name')}"})
    for c in result.get("historical", {}).get("lesson_categories", []):
        if c.get("coverage_in_current_prd") in ("missing", "partial"):
            findings.append({
                "issue": f"[历史教训] {c.get('category')}: {c.get('category_description', '')}",
                "anchor_text": c.get("anchor_text") or c.get("evidence_in_current_prd", ""),
                "suggestion": c.get("recommendation", ""),
                "confidence": c.get("confidence", 0),
                "severity": c.get("severity", "medium"),
                "dimension_id": "historical_lesson",
                "_source": "历史教训",
            })
    for inc in result.get("cross_doc", {}).get("inconsistencies", []):
        findings.append({
            "issue": f"[跨文档] {inc.get('description', '')}",
            "anchor_text": inc.get("prd_excerpt", ""),
            "suggestion": inc.get("recommendation", ""),
            "confidence": inc.get("confidence", 0),
            "severity": inc.get("severity", "medium"),
            "dimension_id": "cross_doc",
            "_source": f"跨文档·{inc.get('type')}",
        })
    return findings


def _build_overall(result: dict, thresholds: dict) -> dict:
    dims = result.get("structural", {}).get("dimensions", [])
    severe = result.get("structural", {}).get("severe_missing_count", 0)
    total = max(len(dims), 1)
    missing_ratio = severe / total
    severe_threshold = thresholds.get("severe_missing_ratio", 0.3)

    historical_missing = result.get("historical", {}).get("missing_categories_count", 0)
    cross_high = sum(
        1 for i in result.get("cross_doc", {}).get("inconsistencies", [])
        if i.get("severity") == "high"
    )

    if missing_ratio >= severe_threshold or historical_missing >= 2 or cross_high >= 2:
        verdict = "blocked"
    elif severe > 0 or historical_missing > 0 or cross_high > 0:
        verdict = "needs_revision"
    else:
        verdict = "pass"

    top_risks: list[dict] = []
    for d in dims:
        for f in d.get("findings", []):
            if f.get("severity") == "high" and f.get("confidence", 0) >= 0.7:
                top_risks.append({**f, "dimension_id": d["id"], "_source": f"结构化·{d.get('name')}"})
    for c in result.get("historical", {}).get("lesson_categories", []):
        if c.get("severity") == "high" and c.get("coverage_in_current_prd") != "covered":
            top_risks.append({
                "issue": f"[历史教训未覆盖] {c.get('category')}",
                "anchor_text": c.get("anchor_text", ""),
                "suggestion": c.get("recommendation", ""),
                "confidence": c.get("confidence", 0),
                "severity": "high",
                "dimension_id": "historical_lesson",
                "_source": "历史教训",
            })
    top_risks.sort(key=lambda r: -r.get("confidence", 0))

    return {
        "verdict": verdict,
        "top_risks": top_risks[: thresholds.get("high_risk_task_count", 3) + 2],
        "missing_ratio": round(missing_ratio, 2),
        "recommendations_summary": _summary_text(verdict, severe, historical_missing, cross_high),
    }


def _summary_text(verdict: str, severe: int, hist_miss: int, cross_high: int) -> str:
    if verdict == "blocked":
        return f"严重缺失 {severe} 项 / 历史教训未覆盖 {hist_miss} 项 / 跨文档高风险 {cross_high} 处，建议打回修订"
    if verdict == "needs_revision":
        return f"需要修订：{severe} 维度缺失、{hist_miss} 类历史教训未覆盖、{cross_high} 处跨文档矛盾"
    return "整体质量可进入评审"
