#!/usr/bin/env python3
"""
Write.py - Agent 回写 Dispatcher

Agent 完成分析后,用此脚本把结果写回飞书:
- 评论锚定到 PRD 原文段落
- 推送 IM 交互卡片
- 生成飞书待办 @ owner
- 渲染 markdown 报告

用法:
  # 评论锚定(PRD 数据 + findings JSON)
  python3 scripts/write.py comments \\
    --prd <prd.json> \\
    --findings <findings.json> \\
    [--confidence-threshold 0.7] [--max 10] [--execute]

  # 推 IM 卡片(PRD + 完整 review_result)
  python3 scripts/write.py im-card \\
    --prd <prd.json> \\
    --result <review-result.json> \\
    --receive-id <chat-id-or-open-id> \\
    [--execute]

  # 创建待办(top_risks)
  python3 scripts/write.py tasks \\
    --risks <top-risks.json> \\
    --prd-url <url> \\
    [--rules <assignee-rules.json>] \\
    [--execute]

  # 渲染 markdown 报告
  python3 scripts/write.py render \\
    --result <review-result.json> \\
    --out <path.md>

约定:
- 所有命令默认 dry_run,只有传 --execute 才真实写入飞书
- 输入 JSON 文件支持从 stdin 读(传 - 作为文件路径)
- 输出结果 JSON 打印到 stdout

退出码:
  0 成功 / 2 参数错误 / 1 写入失败
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        sys.stderr.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        pass

from writers.comment_anchor import anchor_findings
from writers.im_card import build_card, send as im_send
from writers.task_dispatcher import dispatch_tasks
from render import render_markdown


EXIT_OK = 0
EXIT_FATAL = 1
EXIT_BAD_ARGS = 2


def _read_json(path_or_dash: str) -> object:
    if path_or_dash == "-":
        return json.loads(sys.stdin.read())
    p = Path(path_or_dash)
    if not p.is_absolute():
        p = Path.cwd() / p
    if not p.exists():
        raise FileNotFoundError(f"找不到输入文件: {p}")
    return json.loads(p.read_text(encoding="utf-8"))


def _emit_json(obj: object) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def cmd_comments(args: argparse.Namespace) -> int:
    try:
        prd = _read_json(args.prd)
        findings = _read_json(args.findings)
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(f"❌ 输入错误: {e}", file=sys.stderr)
        return EXIT_BAD_ARGS

    if not isinstance(findings, list):
        print("❌ --findings 必须是 list of {issue, anchor_text, suggestion, confidence, severity}",
              file=sys.stderr)
        return EXIT_BAD_ARGS

    results = anchor_findings(
        prd=prd,
        findings=findings,
        confidence_threshold=args.confidence_threshold,
        max_comments=args.max,
        dry_run=not args.execute,
    )
    _emit_json({
        "action": "comments",
        "count": len(results),
        "matched": sum(1 for r in results if r.get("status") == "matched"),
        "dry_run": not args.execute,
        "items": results,
    })
    return EXIT_OK


def cmd_im_card(args: argparse.Namespace) -> int:
    try:
        prd = _read_json(args.prd)
        result = _read_json(args.result)
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(f"❌ 输入错误: {e}", file=sys.stderr)
        return EXIT_BAD_ARGS

    card = build_card(prd, result)
    if args.only_build:
        _emit_json({"action": "im-card", "card": card, "pushed": False})
        return EXIT_OK

    if not args.receive_id:
        print("❌ 发送需要 --receive-id(或加 --only-build 只构建卡片)", file=sys.stderr)
        return EXIT_BAD_ARGS

    push = im_send(card, args.receive_id, receive_id_type=args.receive_id_type, dry_run=not args.execute)
    _emit_json({
        "action": "im-card",
        "receive_id": args.receive_id,
        "dry_run": not args.execute,
        "card": card,
        "push": push,
    })
    return EXIT_OK if push.get("ok") else EXIT_FATAL


def cmd_tasks(args: argparse.Namespace) -> int:
    try:
        risks = _read_json(args.risks)
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(f"❌ 输入错误: {e}", file=sys.stderr)
        return EXIT_BAD_ARGS

    if not isinstance(risks, list):
        print("❌ --risks 必须是 list of top risks", file=sys.stderr)
        return EXIT_BAD_ARGS

    rules = None
    if args.rules:
        try:
            rules = _read_json(args.rules)
        except (FileNotFoundError, json.JSONDecodeError) as e:
            print(f"❌ 规则文件错误: {e}", file=sys.stderr)
            return EXIT_BAD_ARGS

    tasks = dispatch_tasks(
        top_risks=risks,
        assignee_rules=rules,
        default_assignee=args.default_assignee,
        prd_url=args.prd_url or "",
        dry_run=not args.execute,
    )
    _emit_json({
        "action": "tasks",
        "count": len(tasks),
        "dry_run": not args.execute,
        "items": tasks,
    })
    return EXIT_OK


def cmd_render(args: argparse.Namespace) -> int:
    try:
        result = _read_json(args.result)
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(f"❌ 输入错误: {e}", file=sys.stderr)
        return EXIT_BAD_ARGS

    md = render_markdown(result)
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(md, encoding="utf-8")
        print(f"✅ 写入 {out_path}", file=sys.stderr)
    else:
        print(md)
    return EXIT_OK


def main() -> int:
    parser = argparse.ArgumentParser(prog="write", description="Agent 回写 dispatcher")
    sub = parser.add_subparsers(dest="command")

    p_com = sub.add_parser("comments", help="评论锚定到 PRD 段落")
    p_com.add_argument("--prd", required=True, help="PRD JSON(gather.py 输出)路径,- 代表 stdin")
    p_com.add_argument("--findings", required=True, help="findings JSON 文件,- 代表 stdin")
    p_com.add_argument("--confidence-threshold", type=float, default=0.7)
    p_com.add_argument("--max", type=int, default=10)
    p_com.add_argument("--execute", action="store_true", help="关闭 dry-run,真实写入飞书")
    p_com.set_defaults(func=cmd_comments)

    p_im = sub.add_parser("im-card", help="构建 + 推送 飞书交互卡片")
    p_im.add_argument("--prd", required=True)
    p_im.add_argument("--result", required=True, help="完整 ReviewResult JSON")
    p_im.add_argument("--receive-id", default=None)
    p_im.add_argument("--receive-id-type", default="chat_id",
                      choices=["chat_id", "open_id", "user_id", "union_id", "email"])
    p_im.add_argument("--only-build", action="store_true", help="只构建 card 不推送")
    p_im.add_argument("--execute", action="store_true")
    p_im.set_defaults(func=cmd_im_card)

    p_task = sub.add_parser("tasks", help="创建飞书待办")
    p_task.add_argument("--risks", required=True, help="top_risks JSON list 文件")
    p_task.add_argument("--prd-url", default=None, help="PRD URL(写入任务描述)")
    p_task.add_argument("--rules", default=None, help="assignee_rules JSON 文件")
    p_task.add_argument("--default-assignee", default=None, help="缺省受理人 open_id")
    p_task.add_argument("--execute", action="store_true")
    p_task.set_defaults(func=cmd_tasks)

    p_ren = sub.add_parser("render", help="渲染 markdown 报告")
    p_ren.add_argument("--result", required=True, help="ReviewResult JSON 路径")
    p_ren.add_argument("--out", default=None, help="输出 md 文件路径(不填则打印到 stdout)")
    p_ren.set_defaults(func=cmd_render)

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        return EXIT_BAD_ARGS
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
