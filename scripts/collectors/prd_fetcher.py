"""
PRD Fetcher - 读取 PRD 正文和 block 结构
- online: 通过 lark-cli docs docx 获取
- offline: 读本地 markdown 文件，模拟 block 结构
"""
from __future__ import annotations
import hashlib
import os
import re
from pathlib import Path


def fetch(source: str, offline: bool = False) -> dict:
    """
    source: 线上为 feishu docx URL 或 doc_id，离线为文件路径或 offline://xxx
    返回：
    {
      "doc_id": str,
      "title": str,
      "content": str,           # 拼接后的纯文本
      "blocks": [               # 每个 block 有 id + text，用于评论锚定
        {"block_id": "xxx", "text": "..."}
      ],
      "word_count": int,
      "source": "online" | "offline"
    }
    """
    if not source:
        raise ValueError("PRD 来源不能为空")
    is_url = source.startswith(("http://", "https://"))
    if not is_url and (
        offline
        or source.startswith(("offline://", "file://"))
        or source.endswith((".md", ".txt", ".markdown"))
    ):
        return _fetch_offline(source)
    if not is_url and not offline:
        # 非 URL 且未显式 offline → 尝试判断路径是否存在
        try:
            if Path(source).exists():
                return _fetch_offline(source)
        except OSError:
            pass
    return _fetch_online(source)


def _fetch_offline(source: str) -> dict:
    path = source.replace("offline://", "").replace("file://", "")
    p = Path(path)
    if not p.is_absolute():
        # 相对路径基于当前工作目录
        p = Path.cwd() / p
    if not p.exists():
        raise FileNotFoundError(f"PRD 文件不存在: {p}")

    raw = p.read_text(encoding="utf-8")
    title = _extract_title(raw) or p.stem
    blocks = _markdown_to_blocks(raw)
    full_text = "\n".join(b["text"] for b in blocks)
    return {
        "doc_id": f"mock_{hashlib.md5(path.encode()).hexdigest()[:12]}",
        "title": title,
        "content": full_text,
        "blocks": blocks,
        "word_count": len(full_text),
        "source": "offline",
        "path": str(p),
    }


def _fetch_online(source: str) -> dict:
    from lark_cli import run

    doc_id = _extract_doc_id(source)
    # 1. 获取正文（markdown 形式）
    content_resp = run("docs", "docx", "+get-content", doc_id, timeout=60)
    content = content_resp.get("content", "") if isinstance(content_resp, dict) else str(content_resp)

    # 2. 获取 block 列表用于评论锚定
    blocks_resp = run("api", "GET", f"/open-apis/docx/v1/documents/{doc_id}/blocks", timeout=60)
    items = blocks_resp.get("items", []) if isinstance(blocks_resp, dict) else []
    blocks = []
    for b in items:
        text = _extract_block_text(b)
        if text:
            blocks.append({"block_id": b.get("block_id"), "text": text})

    # 3. 获取标题
    meta_resp = run("api", "GET", f"/open-apis/docx/v1/documents/{doc_id}", timeout=30)
    title = (
        meta_resp.get("document", {}).get("title")
        if isinstance(meta_resp, dict)
        else doc_id
    ) or doc_id

    return {
        "doc_id": doc_id,
        "title": title,
        "content": content,
        "blocks": blocks,
        "word_count": len(content),
        "source": "online",
    }


def _extract_doc_id(url_or_id: str) -> str:
    m = re.search(r"/(docx|docs)/([A-Za-z0-9]+)", url_or_id)
    if m:
        return m.group(2)
    return url_or_id


def _extract_title(markdown: str) -> str | None:
    for line in markdown.splitlines():
        line = line.strip()
        if line.startswith("# "):
            return line[2:].strip()
    return None


def _markdown_to_blocks(markdown: str) -> list[dict]:
    """
    将 markdown 按段落切成 blocks，生成稳定的 mock block_id。
    - 空行分段
    - 标题、列表项各自成块
    """
    blocks = []
    for idx, chunk in enumerate(_split_paragraphs(markdown)):
        text = chunk.strip()
        if not text:
            continue
        bid = f"block_{idx:04d}_{hashlib.md5(text.encode('utf-8')).hexdigest()[:8]}"
        blocks.append({"block_id": bid, "text": text})
    return blocks


def _split_paragraphs(text: str) -> list[str]:
    paras: list[str] = []
    buf: list[str] = []
    for line in text.splitlines():
        if line.strip() == "":
            if buf:
                paras.append("\n".join(buf))
                buf = []
        else:
            # 标题与列表项单独成块
            stripped = line.lstrip()
            if stripped.startswith(("#", "- ", "* ", "> ")) or re.match(r"^\d+\.\s", stripped):
                if buf:
                    paras.append("\n".join(buf))
                    buf = []
                paras.append(line)
            else:
                buf.append(line)
    if buf:
        paras.append("\n".join(buf))
    return paras


def _extract_block_text(block: dict) -> str:
    """从飞书 block 结构中提取纯文本。"""
    if not isinstance(block, dict):
        return ""
    for key in ("text", "heading1", "heading2", "heading3", "heading4", "bullet", "ordered"):
        v = block.get(key)
        if isinstance(v, dict):
            elements = v.get("elements", [])
            parts = []
            for el in elements:
                if isinstance(el, dict):
                    tr = el.get("text_run", {})
                    if tr.get("content"):
                        parts.append(tr["content"])
            if parts:
                return "".join(parts)
    return ""


if __name__ == "__main__":
    import json as _json
    import sys as _sys

    source = _sys.argv[1] if len(_sys.argv) > 1 else "examples/sample-prd.md"
    result = fetch(source, offline=True)
    print(_json.dumps(
        {**result, "blocks": result["blocks"][:3], "_blocks_total": len(result["blocks"])},
        ensure_ascii=False,
        indent=2,
    ))
