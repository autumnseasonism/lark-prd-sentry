"""
超简易 YAML 解析器 - stdlib only 备胎
仅支持：缩进 map、列表（- item）、scalar (string/int/float/bool/null)
- 优先用 PyYAML，失败则用此解析器
"""
from __future__ import annotations
import re


def load(text: str) -> dict:
    try:
        import yaml  # type: ignore
        return yaml.safe_load(text) or {}
    except ImportError:
        pass
    return _parse(text)


def _parse(text: str) -> dict:
    lines = []
    for raw in text.splitlines():
        stripped = raw.rstrip()
        if not stripped.strip() or stripped.strip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        content = stripped.strip()
        # 去除行尾注释（简化：只处理空格+#）
        m = re.search(r"\s+#[^\"']*$", content)
        if m:
            content = content[: m.start()]
        lines.append((indent, content))

    result, _ = _parse_block(lines, 0, 0)
    return result if isinstance(result, dict) else {}


def _parse_block(lines, start, base_indent):
    """从 start 行开始解析，返回 (parsed_object, next_index)。"""
    if start >= len(lines):
        return {}, start

    first_indent, first_content = lines[start]
    if first_content.startswith("- "):
        # 列表
        items = []
        i = start
        while i < len(lines):
            indent, content = lines[i]
            if indent < base_indent:
                break
            if indent != base_indent or not content.startswith("- "):
                break
            item_content = content[2:].strip()
            if ":" in item_content and not _is_quoted(item_content):
                # 列表项是个 map，第一个键是 item_content
                rest_lines = [(base_indent + 2, item_content)]
                j = i + 1
                while j < len(lines) and lines[j][0] > base_indent:
                    rest_lines.append(lines[j])
                    j += 1
                obj, _ = _parse_block(rest_lines, 0, base_indent + 2)
                items.append(obj)
                i = j
            else:
                items.append(_scalar(item_content))
                i += 1
        return items, i

    # Map
    obj: dict = {}
    i = start
    while i < len(lines):
        indent, content = lines[i]
        if indent < base_indent:
            break
        if indent != base_indent:
            i += 1
            continue
        if ":" not in content:
            i += 1
            continue

        key, _, value = content.partition(":")
        key = key.strip()
        value = value.strip()

        if value:
            obj[key] = _scalar(value)
            i += 1
        else:
            # 向下探一行决定是 map 还是 list
            j = i + 1
            while j < len(lines) and not lines[j][1]:
                j += 1
            if j >= len(lines) or lines[j][0] <= base_indent:
                obj[key] = None
                i += 1
            else:
                child, next_i = _parse_block(lines, j, lines[j][0])
                obj[key] = child
                i = next_i
    return obj, i


def _is_quoted(s: str) -> bool:
    return s.startswith(('"', "'")) and s.endswith(('"', "'"))


def _scalar(s: str):
    s = s.strip()
    if not s:
        return ""
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        return s[1:-1]
    lower = s.lower()
    if lower == "null" or lower == "~":
        return None
    if lower == "true":
        return True
    if lower == "false":
        return False
    try:
        if "." in s:
            return float(s)
        return int(s)
    except ValueError:
        return s
