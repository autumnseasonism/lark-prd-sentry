#!/usr/bin/env python3
"""
评审会联动 - 会前 N 小时自动触发 PRD 审查并推送参会人
用法：
  python3 scripts/pre_review.py --meeting <event-id> [--hours-before 2]
  python3 scripts/pre_review.py --offline-meeting examples/sample-meeting.json   # demo
"""
from __future__ import annotations
import argparse
import json
import re
import sys
import time
from datetime import datetime, timedelta, timezone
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

from core import ReviewOptions, review_prd, EXIT_BAD_ARGS, EXIT_FATAL
from render import render_markdown


def main() -> int:
    ap = argparse.ArgumentParser(prog="prd-sentry-prereview")
    ap.add_argument("--meeting", help="飞书日程 event_id")
    ap.add_argument("--offline-meeting", help="离线 demo 日程 JSON 路径")
    ap.add_argument("--hours-before", type=float, default=2.0)
    ap.add_argument("--notify-channel", help="显式指定推送 chat_id（默认从参会人派生）")
    ap.add_argument("--config", default=str(ROOT_DIR / "references" / "dimensions-default.yaml"))
    ap.add_argument("--execute", action="store_true")
    ap.add_argument("--wait", action="store_true", help="轮询到会前 N 小时再执行")
    ap.add_argument("--verbose", action="store_true", default=True)
    args = ap.parse_args()

    try:
        meeting = _fetch_meeting(args)
    except (FileNotFoundError, OSError, json.JSONDecodeError) as e:
        print(f"❌ 日程读取失败: {e}", file=sys.stderr)
        return EXIT_FATAL

    print(f"📅 会议：{meeting['summary']}")
    print(f"   开始：{meeting['start_time']}")
    print(f"   参会人：{len(meeting['attendees'])} 人")

    prd_url = _extract_prd_url(meeting)
    if not prd_url:
        print("❌ 会议描述/附件中未找到 PRD 链接", file=sys.stderr)
        return EXIT_FATAL
    tech_spec = _extract_link(meeting, r"技术方案[:：]\s*(\S+)")
    test_case = _extract_link(meeting, r"测试用例[:：]\s*(\S+)")
    print(f"   PRD: {prd_url}")
    if tech_spec:
        print(f"   技术方案: {tech_spec}")
    if test_case:
        print(f"   测试用例: {test_case}")

    if args.wait:
        _wait_until_trigger(meeting, args.hours_before)

    print("\n🚀 启动 PRD 审查...\n")

    options = ReviewOptions(
        prd_url=prd_url,
        config_path=args.config,
        mode="full",
        post_comments=True,
        create_tasks=True,
        send_im=args.notify_channel or meeting.get("chat_id"),
        tech_spec_url=tech_spec,
        test_case_url=test_case,
        examples_dir=str(ROOT_DIR / "examples" / "sample-historical") if args.offline_meeting else None,
        bugs_file=str(ROOT_DIR / "examples" / "sample-bugs" / "bugs.json") if args.offline_meeting else None,
        offline=bool(args.offline_meeting),
        execute=args.execute,
        verbose=args.verbose,
        log=(lambda m: print(m, flush=True)) if args.verbose else None,
    )
    result = review_prd(options)

    # 渲染 markdown 报告
    out_dir = ROOT_DIR / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    title = result.data.get("prd", {}).get("title", "unknown")
    stem = title.replace(" ", "_").replace("/", "_")[:40]
    md_path = out_dir / f"pre-review-{stem}.md"
    md_path.write_text(render_markdown(result.data), encoding="utf-8")

    print(f"\n✅ 预检完成。报告: {md_path}")
    print(f"⏱️  耗时 {result.elapsed_seconds:.1f}s  · exit_code={result.exit_code}")
    if result.degraded_modules:
        print(f"⚠️  降级模块: {', '.join(result.degraded_modules)}", file=sys.stderr)
    return result.exit_code


def _fetch_meeting(args) -> dict:
    if args.offline_meeting:
        p = Path(args.offline_meeting)
        if not p.is_absolute():
            p = Path.cwd() / p
        return json.loads(p.read_text(encoding="utf-8"))

    if not args.meeting:
        raise ValueError("必须提供 --meeting 或 --offline-meeting")

    from lark_cli import run
    event = run("calendar", "events", "get", "--event-id", args.meeting, timeout=30)
    return {
        "event_id": args.meeting,
        "summary": event.get("summary", ""),
        "start_time": event.get("start_time", {}).get("timestamp", ""),
        "end_time": event.get("end_time", {}).get("timestamp", ""),
        "description": event.get("description", ""),
        "attendees": event.get("attendees", []),
        "chat_id": event.get("chat_id", ""),
    }


def _extract_prd_url(meeting: dict) -> str | None:
    text = (meeting.get("description") or "") + "\n" + (meeting.get("summary") or "")
    m = re.search(r"(offline://\S+\.md)", text)
    if m:
        return m.group(1)
    m = re.search(r"PRD\s*链接?[:：]\s*(\S+)", text)
    if m:
        return m.group(1)
    m = re.search(r"(https?://\S+/(?:docx|docs)/[A-Za-z0-9]+)", text)
    if m:
        return m.group(1)
    return None


def _extract_link(meeting: dict, pattern: str) -> str | None:
    text = meeting.get("description") or ""
    m = re.search(pattern, text)
    return m.group(1) if m else None


def _wait_until_trigger(meeting: dict, hours_before: float) -> None:
    start = _parse_datetime(meeting.get("start_time", ""))
    if not start:
        print("⚠️ 无法解析会议时间，跳过 wait", file=sys.stderr)
        return
    trigger_at = start - timedelta(hours=hours_before)
    now = datetime.now(timezone.utc)
    if now >= trigger_at:
        print(f"⏰ 已到触发时间（会议 {start}，触发 {trigger_at}），立即执行")
        return
    wait_sec = (trigger_at - now).total_seconds()
    print(f"⏳ 等待 {wait_sec / 60:.1f} 分钟至 {trigger_at} 再触发")
    time.sleep(max(wait_sec, 0))


def _parse_datetime(s: str) -> datetime | None:
    if not s:
        return None
    try:
        if s.isdigit():
            return datetime.fromtimestamp(int(s), tz=timezone.utc)
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None


if __name__ == "__main__":
    sys.exit(main())
