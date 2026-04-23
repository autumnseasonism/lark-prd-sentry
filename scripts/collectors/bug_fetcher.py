"""
Bug Fetcher - 从 Bug 多维表读取每份历史 PRD 对应的线上问题
- online: lark-cli base +records
- offline: 读 examples/sample-bugs/bugs.json
"""
from __future__ import annotations
import json
import sys
from pathlib import Path


def fetch_bugs_for_prds(
    historical_prds: list[dict],
    offline: bool = False,
    offline_file: str | None = None,
    app_token: str = "",
    table_id: str = "",
    linked_prd_field: str = "关联 PRD",
) -> dict[str, list[dict]]:
    """
    返回：{prd_title: [bug_record, ...]}
    """
    if offline or offline_file:
        return _fetch_offline(historical_prds, offline_file or "examples/sample-bugs/bugs.json")
    return _fetch_online(historical_prds, app_token, table_id, linked_prd_field)


def _fetch_offline(historical_prds: list[dict], offline_file: str) -> dict[str, list[dict]]:
    path = Path(offline_file)
    if not path.is_absolute():
        path = Path.cwd() / path
    if not path.exists():
        print(f"[bugs] 文件不存在: {path}", file=sys.stderr)
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    all_records = data.get("records", [])

    result: dict[str, list[dict]] = {}
    for prd in historical_prds:
        title = prd.get("title", "")
        matched = [
            r
            for r in all_records
            if _matches_prd(r.get("linked_prd", ""), title)
        ]
        result[title] = matched
    return result


def _fetch_online(
    historical_prds: list[dict],
    app_token: str,
    table_id: str,
    linked_prd_field: str,
) -> dict[str, list[dict]]:
    from lark_cli import run

    if not app_token or not table_id:
        print("[bugs] 未配置 Bug 多维表 app_token/table_id，跳过", file=sys.stderr)
        return {}

    try:
        resp = run(
            "base", "+records",
            "--app-token", app_token,
            "--table-id", table_id,
            "--page-all",
            timeout=120,
        )
        items = resp.get("items", []) if isinstance(resp, dict) else resp if isinstance(resp, list) else []
    except Exception as e:
        print(f"[bugs] 多维表读取失败: {e}", file=sys.stderr)
        return {}

    result: dict[str, list[dict]] = {}
    for prd in historical_prds:
        title = prd.get("title", "")
        matched = []
        for item in items:
            fields = item.get("fields", {}) if isinstance(item, dict) else {}
            linked = fields.get(linked_prd_field, "")
            if _matches_prd(str(linked), title):
                matched.append({
                    "bug_id": fields.get("bug_id") or item.get("record_id"),
                    "title": fields.get("标题", ""),
                    "level": fields.get("级别", ""),
                    "root_cause": fields.get("根因", ""),
                    "status": fields.get("状态", ""),
                    "loss_estimate": fields.get("损失估算", ""),
                })
        result[title] = matched
    return result


def _matches_prd(linked_value: str, prd_title: str) -> bool:
    """模糊匹配 PRD 标题（支持部分匹配和去除版本号）。"""
    def normalize(s: str) -> str:
        return s.replace(" ", "").lower()
    lv = normalize(linked_value)
    pt = normalize(prd_title)
    return bool(lv) and (lv in pt or pt in lv or _core_keywords_match(lv, pt))


def _core_keywords_match(a: str, b: str) -> bool:
    """去除版本号后核心词匹配。"""
    import re
    core_a = re.sub(r"[-_]?v?\d+(\.\d+)*$", "", a)
    core_b = re.sub(r"[-_]?v?\d+(\.\d+)*$", "", b)
    return bool(core_a) and (core_a in core_b or core_b in core_a)


if __name__ == "__main__":
    hist = [
        {"title": "会员退款-v2"},
        {"title": "订单取消退款-v1.5"},
        {"title": "商家后台退款-v3"},
    ]
    result = fetch_bugs_for_prds(hist, offline=True)
    for title, bugs in result.items():
        print(f"\n{title}: {len(bugs)} 条")
        for b in bugs:
            print(f"  - [{b['level']}] {b['title']}")
