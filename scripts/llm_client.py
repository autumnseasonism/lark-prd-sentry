"""
LLM Client — 多 Agent 应用统一通道
支持：
  - anthropic      Claude (native API)
  - openai         OpenAI / Azure OpenAI (兼容模式)
  - deepseek       DeepSeek
  - qwen           通义千问 (DashScope 兼容模式)
  - moonshot       月之暗面 Kimi
  - zhipu          智谱 GLM
  - doubao         字节豆包 (火山方舟)
  - minimax        MiniMax
  - baichuan       百川
  - yi             零一万物
  - hunyuan        腾讯混元
  - ollama         本地 Ollama
  - vllm           本地 vLLM / LMDeploy (OpenAI 兼容)
  - lark-ai        飞书原生 AI (经 lark-cli 调用)
  - custom         完全自定义 base_url

核心设计：除 anthropic 与 lark-ai 外，其他均走 OpenAI-compatible Chat Completions 协议。
"""
from __future__ import annotations
import json
import os
import re
import sys
import time
import urllib.request
import urllib.error
from pathlib import Path
from typing import Any

_THIS_DIR = Path(__file__).resolve().parent
_DEFAULT_MOCK_FILE = _THIS_DIR.parent / "examples" / "mock-responses.json"


# ============================================================
# Provider 预设
# ============================================================

# style: "anthropic" | "openai" | "lark-cli"
PROVIDERS: dict[str, dict] = {
    # Anthropic 原生
    "anthropic": {
        "style": "anthropic",
        "base_url": "https://api.anthropic.com/v1",
        "api_key_env": "ANTHROPIC_API_KEY",
        "default_model": "claude-opus-4-5-20251101",
        "default_fallback": "claude-sonnet-4-5-20250929",
        "extra_headers": {"anthropic-version": "2023-06-01"},
    },
    # OpenAI 官方
    "openai": {
        "style": "openai",
        "base_url": "https://api.openai.com/v1",
        "api_key_env": "OPENAI_API_KEY",
        "default_model": "gpt-4o",
        "default_fallback": "gpt-4o-mini",
    },
    # Azure OpenAI（需 deployment_name 作为 model）
    "azure": {
        "style": "openai",
        "base_url": "",  # 必填：https://<resource>.openai.azure.com/openai/deployments/<deployment>
        "api_key_env": "AZURE_OPENAI_API_KEY",
        "default_model": "",
        "api_key_header": "api-key",
        "extra_query": {"api-version": "2024-08-01-preview"},
    },
    # 国产厂商（均为 OpenAI 兼容）
    "deepseek": {
        "style": "openai",
        "base_url": "https://api.deepseek.com/v1",
        "api_key_env": "DEEPSEEK_API_KEY",
        "default_model": "deepseek-chat",
        "default_fallback": "deepseek-reasoner",
    },
    "qwen": {
        "style": "openai",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "api_key_env": "DASHSCOPE_API_KEY",
        "default_model": "qwen-max",
        "default_fallback": "qwen-plus",
    },
    "moonshot": {
        "style": "openai",
        "base_url": "https://api.moonshot.cn/v1",
        "api_key_env": "MOONSHOT_API_KEY",
        "default_model": "moonshot-v1-32k",
        "default_fallback": "moonshot-v1-8k",
    },
    "zhipu": {
        "style": "openai",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "api_key_env": "ZHIPUAI_API_KEY",
        "default_model": "glm-4-plus",
        "default_fallback": "glm-4-flash",
    },
    "doubao": {
        "style": "openai",
        "base_url": "https://ark.cn-beijing.volces.com/api/v3",
        "api_key_env": "ARK_API_KEY",
        "default_model": "",  # 火山需填 endpoint_id (ep-xxx)
        "default_fallback": "",
    },
    "minimax": {
        "style": "openai",
        "base_url": "https://api.minimax.chat/v1",
        "api_key_env": "MINIMAX_API_KEY",
        "default_model": "abab6.5s-chat",
    },
    "baichuan": {
        "style": "openai",
        "base_url": "https://api.baichuan-ai.com/v1",
        "api_key_env": "BAICHUAN_API_KEY",
        "default_model": "Baichuan4",
    },
    "yi": {
        "style": "openai",
        "base_url": "https://api.lingyiwanwu.com/v1",
        "api_key_env": "YI_API_KEY",
        "default_model": "yi-large",
    },
    "hunyuan": {
        "style": "openai",
        "base_url": "https://api.hunyuan.cloud.tencent.com/v1",
        "api_key_env": "HUNYUAN_API_KEY",
        "default_model": "hunyuan-pro",
    },
    # 本地 / 自托管
    "ollama": {
        "style": "openai",
        "base_url": "http://localhost:11434/v1",
        "api_key_env": "OLLAMA_API_KEY",  # 可不设，传任意值
        "default_model": "qwen2.5:14b",
        "api_key_default": "ollama",  # 无 key 时默认值
    },
    "vllm": {
        "style": "openai",
        "base_url": "http://localhost:8000/v1",
        "api_key_env": "VLLM_API_KEY",
        "default_model": "",
        "api_key_default": "EMPTY",
    },
    # 飞书原生 AI（经 lark-cli 走 OpenAPI）
    "lark-ai": {
        "style": "lark-cli",
        "default_model": "lark-ai",
    },
    # 完全自定义
    "custom": {
        "style": "openai",
        "base_url": "",
        "api_key_env": "LLM_API_KEY",
        "default_model": "",
    },
}


class LLMError(Exception):
    pass


class LLMClient:
    """
    统一入口：根据配置选 provider，暴露 call_json(prompt) 返回 dict。
    """

    def __init__(
        self,
        provider: str = "anthropic",
        model: str | None = None,
        model_fallback: str | None = None,
        base_url: str | None = None,
        api_key: str | None = None,
        api_key_env: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 4096,
        extra_headers: dict | None = None,
        extra_query: dict | None = None,
        json_mode: bool = True,
        offline_mode: bool = False,
        verbose: bool = False,
        timeout: int = 120,
    ):
        if provider not in PROVIDERS:
            raise LLMError(f"未知 provider: {provider}。可选: {list(PROVIDERS.keys())}")

        preset = PROVIDERS[provider]
        self.provider = provider
        self.style = preset["style"]
        self.base_url = (base_url or preset.get("base_url", "")).rstrip("/")
        self.model = model or preset.get("default_model", "")
        self.model_fallback = model_fallback or preset.get("default_fallback") or self.model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.json_mode = json_mode
        self.timeout = timeout
        self.verbose = verbose

        # API Key 解析优先级：显式 api_key > api_key_env 读取 > 预设 env > 预设 default
        env_name = api_key_env or preset.get("api_key_env", "")
        self.api_key = (
            api_key
            or (os.getenv(env_name) if env_name else None)
            or preset.get("api_key_default")
            or ""
        )

        self.extra_headers = {**(preset.get("extra_headers") or {}), **(extra_headers or {})}
        self.extra_query = {**(preset.get("extra_query") or {}), **(extra_query or {})}
        self.api_key_header = preset.get("api_key_header", "")

        # offline 检测：显式开启 / 环境变量 / style 要求 key 但缺失
        self.offline_mode = offline_mode or os.getenv("PRD_SENTRY_OFFLINE") == "1"
        if not self.offline_mode and self.style != "lark-cli" and not self.api_key:
            print(
                f"[llm] ⚠️  provider={provider} 的 API Key 未设置（{env_name}），"
                "自动切换到 offline mock。设置环境变量后可调用真实服务。",
                file=sys.stderr,
            )
            self.offline_mode = True

        if self.verbose and not self.offline_mode:
            print(
                f"[llm] 已装载 provider={provider} style={self.style} "
                f"model={self.model} base_url={self.base_url or '(default)'}",
                file=sys.stderr,
            )

    # ---------- 外部调用 ----------

    def call_json(self, prompt: str, system: str | None = None, retries: int = 2) -> dict:
        last_err = None
        cur_prompt = prompt
        for attempt in range(retries + 1):
            try:
                text = self._call(cur_prompt, system=system)
                return self._parse_json(text)
            except (json.JSONDecodeError, LLMError) as e:
                last_err = e
                if self.verbose:
                    print(f"[llm] attempt {attempt + 1} failed: {e}", file=sys.stderr)
                if attempt < retries:
                    cur_prompt = (
                        prompt
                        + "\n\n⚠️ 上一次输出不是合法 JSON。请只输出 JSON 对象，"
                        "不要有任何 markdown 包裹或解释性文字。"
                    )
                    time.sleep(1.2 ** (attempt + 1))
        raise LLMError(f"LLM JSON 调用失败（重试 {retries} 次）: {last_err}")

    def call_text(self, prompt: str, system: str | None = None) -> str:
        return self._call(prompt, system=system)

    # ---------- 分发 ----------

    def _call(self, prompt: str, system: str | None = None) -> str:
        if self.offline_mode:
            return self._mock(prompt)
        if self.style == "anthropic":
            return self._call_anthropic(prompt, system=system, model=self.model)
        if self.style == "openai":
            return self._call_openai(prompt, system=system, model=self.model)
        if self.style == "lark-cli":
            return self._call_lark_ai(prompt, system=system)
        raise LLMError(f"未知 style: {self.style}")

    # ---------- Anthropic ----------

    def _call_anthropic(self, prompt: str, system: str | None, model: str) -> str:
        url = f"{self.base_url}/messages"
        body: dict = {
            "model": model,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system:
            body["system"] = system

        headers = {
            "x-api-key": self.api_key,
            "content-type": "application/json",
            **self.extra_headers,
        }
        try:
            data = self._http_json(url, body, headers)
        except _HTTPStatus as e:
            if e.status in (429, 500, 502, 503, 529) and model == self.model:
                if self.verbose:
                    print(f"[llm] anthropic {e.status} → fallback {self.model_fallback}", file=sys.stderr)
                return self._call_anthropic(prompt, system=system, model=self.model_fallback)
            raise LLMError(f"Anthropic API HTTP {e.status}: {e.body[:500]}")
        return "".join(
            b.get("text", "") for b in data.get("content", []) if b.get("type") == "text"
        )

    # ---------- OpenAI-compatible ----------

    def _call_openai(self, prompt: str, system: str | None, model: str) -> str:
        url = f"{self.base_url}/chat/completions"
        if self.extra_query:
            qs = "&".join(f"{k}={v}" for k, v in self.extra_query.items())
            url += ("&" if "?" in url else "?") + qs

        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        body: dict = {
            "model": model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        if self.json_mode:
            # 绝大多数 OpenAI 兼容服务支持 response_format
            body["response_format"] = {"type": "json_object"}

        key_header = self.api_key_header or "Authorization"
        key_value = self.api_key if key_header.lower() == "api-key" else f"Bearer {self.api_key}"
        headers = {
            key_header: key_value,
            "content-type": "application/json",
            **self.extra_headers,
        }
        try:
            data = self._http_json(url, body, headers)
        except _HTTPStatus as e:
            # 部分 provider 不支持 json_mode → 去掉重试一次
            if e.status in (400, 422) and body.get("response_format"):
                if self.verbose:
                    print(
                        f"[llm] {self.provider} {e.status} with response_format → retry without it",
                        file=sys.stderr,
                    )
                body.pop("response_format", None)
                data = self._http_json(url, body, headers)
            elif e.status in (429, 500, 502, 503) and model == self.model and self.model_fallback != model:
                if self.verbose:
                    print(f"[llm] {self.provider} {e.status} → fallback {self.model_fallback}", file=sys.stderr)
                return self._call_openai(prompt, system=system, model=self.model_fallback)
            else:
                raise LLMError(f"{self.provider} API HTTP {e.status}: {e.body[:500]}")

        choices = data.get("choices", [])
        if not choices:
            raise LLMError(f"{self.provider} 返回无 choices: {data}")
        msg = choices[0].get("message", {})
        content = msg.get("content", "")
        if isinstance(content, list):  # 某些 provider 返回分段内容
            content = "".join(c.get("text", "") if isinstance(c, dict) else str(c) for c in content)
        return content

    # ---------- 飞书原生 AI ----------

    def _call_lark_ai(self, prompt: str, system: str | None) -> str:
        """
        经由 lark-cli 调用飞书 AI 能力。
        占位实现：不同企业的 AI 接入点不同，这里用 lark-cli api 裸调通用路径。
        真实接入时替换为企业内部 AI OpenAPI。
        """
        try:
            from lark_cli import run
        except ImportError:
            raise LLMError("lark_cli 模块不可用，无法走 lark-ai")

        # 此处假设飞书租户已开通"飞书智能伙伴"或自建 AI 应用，
        # 实际路径需要替换为企业的 AI OpenAPI endpoint。
        payload = {
            "model": self.model or "lark-ai",
            "messages": [
                {"role": "system", "content": system or ""},
                {"role": "user", "content": prompt},
            ],
            "temperature": self.temperature,
        }
        try:
            resp = run(
                "api", "POST", "/open-apis/aily/v1/sessions/messages",
                "--data", json.dumps(payload, ensure_ascii=False),
                timeout=self.timeout,
            )
        except Exception as e:
            raise LLMError(f"飞书 AI 调用失败（需替换为企业实际接入点）: {e}")

        # 不同 AI 接入返回结构不同，尝试常见几种
        if isinstance(resp, dict):
            for key in ("content", "message", "text", "output"):
                if key in resp:
                    v = resp[key]
                    if isinstance(v, str):
                        return v
                    if isinstance(v, dict) and "content" in v:
                        return v["content"]
        return json.dumps(resp, ensure_ascii=False)

    # ---------- HTTP helpers ----------

    def _http_json(self, url: str, body: dict, headers: dict) -> dict:
        req = urllib.request.Request(
            url,
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8")
            return json.loads(raw)
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="ignore")
            raise _HTTPStatus(e.code, err_body)
        except urllib.error.URLError as e:
            raise LLMError(f"HTTP URL 错误: {e}")

    @staticmethod
    def _parse_json(text: str) -> dict:
        text = text.strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*", "", text)
            text = re.sub(r"\s*```\s*$", "", text)
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end == -1:
            raise json.JSONDecodeError("未找到 JSON 对象", text, 0)
        return json.loads(text[start : end + 1])

    # ---------- Mock / Offline ----------

    def _mock(self, prompt: str) -> str:
        """
        离线 mock 响应。按关键词路由到 mock 文件中的不同类型。
        Mock 数据默认来自 examples/mock-responses.json（仅覆盖 sample-prd.md 演示）。
        真实 PRD 评审请设置 LLM API Key 走真实模型。
        自定义 mock：环境变量 PRD_SENTRY_MOCK_FILE=/path/to/your-mock.json
        """
        mock_data = _load_mock_data()
        routes = mock_data.get("_route_by_keywords", {})

        for mock_key, keywords in routes.items():
            if any(k in prompt for k in keywords):
                payload = mock_data.get(mock_key)
                if payload is not None:
                    return json.dumps(payload, ensure_ascii=False)

        fallback = mock_data.get("_fallback", {
            "error": "no mock matched",
            "prompt_preview": prompt[:200],
        })
        return json.dumps(fallback, ensure_ascii=False)


class _HTTPStatus(Exception):
    def __init__(self, status: int, body: str):
        self.status = status
        self.body = body
        super().__init__(f"HTTP {status}")


# ============================================================
# Factory — 从 config 构造
# ============================================================

def from_config(config: dict, offline_mode: bool = False, verbose: bool = False) -> LLMClient:
    """
    从 YAML/dict 配置构造 LLMClient。支持旧字段名兼容。
    """
    # 兼容老配置字段名
    provider = config.get("provider") or config.get("primary") or "anthropic"
    model = config.get("model") or config.get("model_primary")
    model_fallback = config.get("model_fallback")

    return LLMClient(
        provider=provider,
        model=model,
        model_fallback=model_fallback,
        base_url=config.get("base_url"),
        api_key=config.get("api_key"),
        api_key_env=config.get("api_key_env"),
        temperature=config.get("temperature", 0.2),
        max_tokens=config.get("max_tokens", 4096),
        extra_headers=config.get("extra_headers"),
        extra_query=config.get("extra_query"),
        json_mode=config.get("json_mode", True),
        offline_mode=offline_mode,
        verbose=verbose,
        timeout=config.get("timeout", 120),
    )


# ============================================================
# Mock 响应加载器（从 JSON 文件）
# ============================================================

_MOCK_CACHE: dict[str, dict] = {}


def _load_mock_data() -> dict:
    """
    加载 mock 响应 JSON。优先级：
      1. PRD_SENTRY_MOCK_FILE 环境变量
      2. examples/mock-responses.json（默认）
    """
    path = os.getenv("PRD_SENTRY_MOCK_FILE") or str(_DEFAULT_MOCK_FILE)
    if path in _MOCK_CACHE:
        return _MOCK_CACHE[path]
    try:
        p = Path(path)
        if p.exists():
            data = json.loads(p.read_text(encoding="utf-8"))
            _MOCK_CACHE[path] = data
            return data
    except (json.JSONDecodeError, OSError) as e:
        print(f"[llm] ⚠️  读取 mock 文件 {path} 失败: {e}", file=sys.stderr)
    # 最终兜底
    fallback = {
        "_route_by_keywords": {},
        "_fallback": {
            "error": "mock file not found",
            "path_tried": path,
        },
    }
    _MOCK_CACHE[path] = fallback
    return fallback



# ============================================================
# CLI：快速测试不同 provider 的连通性
# ============================================================

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="LLM Client 测试")
    parser.add_argument("--provider", default="anthropic", choices=list(PROVIDERS.keys()))
    parser.add_argument("--model", default=None)
    parser.add_argument("--base-url", default=None)
    parser.add_argument("--prompt", default="用 JSON 输出：{\"greeting\":\"你好\"}，仅 JSON。")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()

    client = LLMClient(
        provider=args.provider,
        model=args.model,
        base_url=args.base_url,
        offline_mode=args.offline,
        verbose=True,
    )
    try:
        result = client.call_json(args.prompt)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except LLMError as e:
        print(f"❌ {e}", file=sys.stderr)
        sys.exit(1)
