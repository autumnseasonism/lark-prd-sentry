#!/usr/bin/env python3
"""
PRD Sentry CLI - 单次审查入口
子命令：
  run    执行 PRD 审查
  init   生成默认配置到工作目录
  demo   一键离线 demo（使用 examples/ 数据）
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPTS_DIR.parent
sys.path.insert(0, str(SCRIPTS_DIR))

# Windows 控制台 UTF-8 输出
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        sys.stderr.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        pass

from core import (
    ReviewOptions,
    review_prd,
    EXIT_BAD_ARGS,
    EXIT_FATAL,
)
from render import render_markdown

DEFAULT_CONFIG = ROOT_DIR / "references" / "dimensions-default.yaml"


def main() -> int:
    parser = argparse.ArgumentParser(prog="prd-sentry", description="PRD 评审哨兵")
    sub = parser.add_subparsers(dest="command")

    p_init = sub.add_parser("init", help="生成默认配置文件")
    p_init.add_argument("--out", default="./prd-sentry.yaml")

    p_run = sub.add_parser("run", help="执行 PRD 审查")
    _add_run_args(p_run)

    sub.add_parser("demo", help="内置离线 demo")

    args = parser.parse_args()

    if args.command == "init":
        return cmd_init(args)
    if args.command == "run":
        return cmd_run(args)
    if args.command == "demo":
        return cmd_demo()
    parser.print_help()
    return EXIT_BAD_ARGS


def _add_run_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--prd-url", required=False, default=None, help="PRD URL 或本地文件路径")
    p.add_argument("--config", default=str(DEFAULT_CONFIG))
    p.add_argument("--mode", default="full",
                   choices=["full", "quick", "structural-only", "historical-only", "cross-doc-only"])
    p.add_argument("--post-comments", action="store_true")
    p.add_argument("--create-tasks", action="store_true")
    p.add_argument("--send-im", default=None, help="推送 IM 的 chat_id")
    p.add_argument("--output", default="markdown", choices=["json", "markdown"])
    p.add_argument("--output-dir", default="./out")
    p.add_argument("--related-wiki", action="append", default=[])
    p.add_argument("--related-base", default=None)
    p.add_argument("--examples-dir", default=None, help="离线模式历史 PRD 目录")
    p.add_argument("--bugs-file", default=None, help="离线模式 bugs.json")
    p.add_argument("--tech-spec", default=None, help="技术方案路径/URL")
    p.add_argument("--test-case", default=None, help="测试用例路径/URL")
    p.add_argument("--offline", action="store_true", help="离线模式（不连飞书）")
    p.add_argument("--execute", action="store_true",
                   help="关闭 dry-run，真实写入飞书（评论/任务/IM）。默认 dry-run")
    p.add_argument("--verbose", action="store_true")


def cmd_init(args) -> int:
    src = DEFAULT_CONFIG
    dst = Path(args.out)
    if dst.exists():
        print(f"⚠️  {dst} 已存在，跳过")
        return 0
    dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"✅ 已生成配置 {dst}，可编辑后再 run")
    return 0


def cmd_run(args) -> int:
    if not args.prd_url:
        print("❌ 必须提供 --prd-url", file=sys.stderr)
        return EXIT_BAD_ARGS

    options = ReviewOptions(
        prd_url=args.prd_url,
        config_path=args.config,
        mode=args.mode,
        post_comments=args.post_comments,
        create_tasks=args.create_tasks,
        send_im=args.send_im,
        tech_spec_url=args.tech_spec,
        test_case_url=args.test_case,
        examples_dir=args.examples_dir,
        bugs_file=args.bugs_file,
        related_wiki=args.related_wiki,
        related_base=args.related_base,
        offline=args.offline,
        execute=args.execute,
        verbose=args.verbose,
        log=_logger(args.verbose),
    )

    result = review_prd(options)
    if "error" in result.data and result.exit_code == EXIT_FATAL:
        print(f"❌ {result.data.get('error')}", file=sys.stderr)
        return result.exit_code

    _write_outputs(result.data, args.output, args.output_dir, args.verbose)
    print(f"\n⏱️  总耗时: {result.elapsed_seconds:.1f}s  · exit_code={result.exit_code}", flush=True)
    if result.degraded_modules:
        print(f"⚠️  降级模块: {', '.join(result.degraded_modules)}", file=sys.stderr)
    return result.exit_code


def cmd_demo() -> int:
    """一键离线 demo，使用 examples/ 数据。"""
    print("🎬 PRD Sentry Demo - 离线模式")
    print("=" * 60)
    options = ReviewOptions(
        prd_url=str(ROOT_DIR / "examples" / "sample-prd.md"),
        config_path=str(DEFAULT_CONFIG),
        mode="full",
        post_comments=True,
        create_tasks=True,
        send_im=None,
        tech_spec_url=str(ROOT_DIR / "examples" / "sample-tech-spec.md"),
        test_case_url=str(ROOT_DIR / "examples" / "sample-test-cases.md"),
        examples_dir=str(ROOT_DIR / "examples" / "sample-historical"),
        bugs_file=str(ROOT_DIR / "examples" / "sample-bugs" / "bugs.json"),
        offline=True,
        execute=False,
        verbose=True,
        log=_logger(True),
    )
    result = review_prd(options)
    _write_outputs(result.data, "markdown", str(ROOT_DIR / "out"), verbose=True)
    print(f"\n⏱️  总耗时: {result.elapsed_seconds:.1f}s  · exit_code={result.exit_code}")
    return result.exit_code


def _write_outputs(result: dict, fmt: str, out_dir: str, verbose: bool) -> None:
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    title = result.get("prd", {}).get("title", "unknown")
    stem = title.replace(" ", "_").replace("/", "_")[:40]

    json_path = out_path / f"review-{stem}.json"
    json_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    if verbose:
        print(f"      JSON: {json_path}")

    if fmt == "markdown":
        md = render_markdown(result)
        md_path = out_path / f"review-{stem}.md"
        md_path.write_text(md, encoding="utf-8")
        if verbose:
            print(f"      Markdown: {md_path}")
            print("\n" + "=" * 60)
            print(md)


def _logger(verbose: bool):
    def log(msg: str):
        if verbose:
            print(msg, flush=True)
    return log


if __name__ == "__main__":
    sys.exit(main())
