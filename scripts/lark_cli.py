"""
lark-cli 薄封装：subprocess 调用 + 响应剥壳 + 错误处理
"""
from __future__ import annotations
import json
import shutil
import subprocess
import sys
from typing import Any


class LarkCliError(Exception):
    pass


def is_available() -> bool:
    return shutil.which("lark-cli") is not None


def run(*args: str, timeout: int = 60) -> dict[str, Any]:
    """
    执行 lark-cli 命令，返回 data 部分。
    原生 API 返回 {code, data, msg}，shortcut 返回 {ok, data, meta}，统一剥壳。
    """
    if not is_available():
        raise LarkCliError("lark-cli 未安装，执行 `npm install -g @larksuite/cli`")
    cmd = ["lark-cli", *args]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
        )
    except subprocess.TimeoutExpired:
        raise LarkCliError(f"命令超时 (>{timeout}s): {' '.join(cmd)}")

    if proc.returncode != 0:
        raise LarkCliError(
            f"lark-cli 执行失败 (exit={proc.returncode}):\n"
            f"  cmd: {' '.join(cmd)}\n"
            f"  stderr: {proc.stderr.strip()[:500]}"
        )

    stdout = proc.stdout.strip()
    if not stdout:
        return {}
    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError:
        # 部分命令可能输出非 JSON 提示，原样返回
        return {"_raw": stdout}
    return _unwrap(payload)


def _unwrap(payload: Any) -> Any:
    """统一剥壳：{code, data, msg} / {ok, data, meta} / 裸 list"""
    if isinstance(payload, dict):
        if "data" in payload and ("code" in payload or "ok" in payload):
            return payload["data"]
    return payload
