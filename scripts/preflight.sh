#!/usr/bin/env bash
# PRD Sentry 前置检查
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(dirname "$SCRIPT_DIR")"

green()  { printf "\033[32m%s\033[0m\n" "$*"; }
yellow() { printf "\033[33m%s\033[0m\n" "$*"; }
red()    { printf "\033[31m%s\033[0m\n" "$*"; }
bold()   { printf "\033[1m%s\033[0m\n" "$*"; }

bold "🩺 PRD Sentry 前置检查"
echo "======================"

# 1. Python 3.8+
PY=""
for cmd in python3 python; do
  if command -v "$cmd" >/dev/null 2>&1; then
    V="$($cmd --version 2>&1 | awk '{print $2}')"
    MAJOR="$(echo "$V" | cut -d. -f1)"
    MINOR="$(echo "$V" | cut -d. -f2)"
    if [[ "$MAJOR" -ge 3 && "$MINOR" -ge 8 ]]; then
      PY="$cmd"
      green "✅ $cmd: $V"
      break
    fi
  fi
done
if [[ -z "$PY" ]]; then
  red "❌ 需要 Python 3.8+"
  exit 1
fi

# 2. Python 模块自检
if $PY -c "import json, urllib.request, argparse, pathlib" 2>/dev/null; then
  green "✅ Python stdlib 模块齐全"
else
  red "❌ Python stdlib 缺失"
  exit 1
fi

# 3. Skill 文件完整性
MISSING=0
for f in SKILL.md scripts/check.py scripts/pre_review.py scripts/llm_client.py \
         references/dimensions-default.yaml \
         references/prompts/structural-review.md \
         references/prompts/historical-lesson.md \
         references/prompts/cross-doc-check.md \
         examples/sample-prd.md examples/sample-bugs/bugs.json; do
  if [[ -f "$ROOT_DIR/$f" ]]; then
    :
  else
    red "❌ 缺少文件: $f"
    MISSING=1
  fi
done
if [[ "$MISSING" -eq 0 ]]; then
  green "✅ Skill 文件完整"
else
  exit 1
fi

# 4. lark-cli（离线模式可跳过）
if command -v lark-cli >/dev/null 2>&1; then
  green "✅ lark-cli: $(lark-cli --version 2>/dev/null || echo unknown)"
  if lark-cli auth status 2>/dev/null | grep -qiE "logged in|已登录|authenticated|user_id"; then
    green "✅ lark-cli 已登录"
  else
    yellow "⚠️  lark-cli 未登录 — 运行: lark-cli auth login"
  fi
else
  yellow "⚠️  lark-cli 未安装 — 可运行 'npm install -g @larksuite/cli'"
  yellow "    或使用 --offline 模式跑 demo"
fi

# 5. LLM API Key 检测
echo ""
bold "🔑 LLM Provider 可用性检测"
declare -a FOUND
for entry in \
    "ANTHROPIC_API_KEY:Claude (anthropic)" \
    "OPENAI_API_KEY:OpenAI GPT (openai)" \
    "DEEPSEEK_API_KEY:DeepSeek (deepseek)" \
    "DASHSCOPE_API_KEY:通义千问 (qwen)" \
    "MOONSHOT_API_KEY:Kimi (moonshot)" \
    "ZHIPUAI_API_KEY:智谱 GLM (zhipu)" \
    "ARK_API_KEY:豆包 (doubao)" \
    "MINIMAX_API_KEY:MiniMax (minimax)" \
    "YI_API_KEY:零一万物 (yi)" \
    "BAICHUAN_API_KEY:百川 (baichuan)" \
    "HUNYUAN_API_KEY:腾讯混元 (hunyuan)" \
    "LLM_API_KEY:自定义 (custom)"; do
  ENV_NAME="${entry%%:*}"
  DESC="${entry#*:}"
  if [[ -n "${!ENV_NAME:-}" ]]; then
    green "✅ $DESC"
    FOUND+=("$DESC")
  fi
done
if [[ ${#FOUND[@]} -eq 0 ]]; then
  yellow "⚠️  未检测到任何 LLM API Key — 会自动用 offline mock 模式跑 demo"
  yellow "    真实调用需设置任一环境变量，或使用本地 Ollama (ollama 无需 key)"
fi

# 6. Ollama 本地检测
if curl -s --max-time 2 http://localhost:11434/v1/models >/dev/null 2>&1; then
  green "✅ 检测到本地 Ollama (http://localhost:11434) — 可用 provider: ollama"
fi

echo ""
green "🎉 检查完成。试一下："
echo "   $PY $ROOT_DIR/scripts/check.py demo"
echo "   $PY $ROOT_DIR/scripts/local_test.py"
echo "   $PY $ROOT_DIR/scripts/llm_test.py  # 测试 LLM provider 连通性"
