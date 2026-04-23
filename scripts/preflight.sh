#!/usr/bin/env bash
# PRD Sentry 前置检查(Agent-Native 版)
# 本 skill 是 agent-native,不需要任何 LLM API Key —— Agent 自己就是 LLM。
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

# 2. Python stdlib 自检
if $PY -c "import json, urllib.request, argparse, pathlib, subprocess, difflib" 2>/dev/null; then
  green "✅ Python stdlib 模块齐全"
else
  red "❌ Python stdlib 缺失"
  exit 1
fi

# 3. Skill 文件完整性
MISSING=0
for f in SKILL.md \
         scripts/gather.py scripts/write.py scripts/render.py \
         scripts/lark_cli.py scripts/yaml_lite.py \
         scripts/collectors/prd_fetcher.py \
         scripts/collectors/similar_prd_finder.py \
         scripts/collectors/bug_fetcher.py \
         scripts/writers/comment_anchor.py \
         scripts/writers/im_card.py \
         scripts/writers/task_dispatcher.py \
         references/dimensions-default.yaml \
         references/prompts/structural-review.md \
         references/prompts/historical-lesson.md \
         references/prompts/cross-doc-check.md \
         examples/sample-prd.md \
         examples/sample-bugs/bugs.json; do
  if [[ ! -f "$ROOT_DIR/$f" ]]; then
    red "❌ 缺少文件: $f"
    MISSING=1
  fi
done
if [[ "$MISSING" -eq 0 ]]; then
  green "✅ Skill 文件完整"
else
  exit 1
fi

# 4. lark-cli(真实飞书环境需要,离线模式可跳过)
if command -v lark-cli >/dev/null 2>&1; then
  green "✅ lark-cli: $(lark-cli --version 2>/dev/null || echo unknown)"
  if lark-cli auth status 2>/dev/null | grep -qiE "logged in|已登录|authenticated|user_id"; then
    green "✅ lark-cli 已登录"
  else
    yellow "⚠️  lark-cli 未登录 — 运行: lark-cli auth login(真实飞书环境需要)"
  fi
else
  yellow "⚠️  lark-cli 未安装 — 可运行 'npm install -g @larksuite/cli'"
  yellow "    离线 demo 不需要 lark-cli"
fi

echo ""
green "🎉 检查完成。试一下:"
echo "   $PY $ROOT_DIR/scripts/gather.py demo     # 离线采集 demo"
echo "   $PY $ROOT_DIR/scripts/local_test.py      # E2E 测试"
echo ""
bold "📖 Agent-Native 流程提醒:"
echo "   1. gather.py 采集数据 + 填好 3 个 prompt(不调 LLM)"
echo "   2. 你(Agent)自己按 prompt 做分析"
echo "   3. write.py 把分析结果回写到飞书"
