---
name: lark-prd-sentry
version: 1.1.0
description: "Use this skill whenever a user wants AI help evaluating, stress-testing, or pre-flighting a PRD / 需求文档 / 产品需求 / spec — whether the input is a 飞书 docx link, an uploaded .md/.docx, or inline text. Covers intents like: \"审一下 / review / 检查 / 看看 有没有漏洞 / 边界场景 / 状态机 / 埋点 / 权限 / 降级 / 合规 / 异常流程\"; new PMs asking \"以前踩过什么坑 / 历史教训 / 类似功能出过啥问题 / 我是新人写第一份 PRD\"; pre-review meeting automation (会前 N 小时预检、推高风险给参会人、日程/评审会联动); PRD ↔ 技术方案 ↔ 测试用例 一致性比对; writing findings back as 飞书文档评论 / IM 卡片 / 待办 / 审批打回; and requests to see a demo / offline preview / 离线试跑 of the tool itself (even without an API key). Trigger even if keywords \"sentry\" or \"lark-prd-sentry\" are absent — the deciding signal is \"PRD + 让 AI 找问题/踩过的坑/会前预检/回写飞书\". Do NOT trigger for: writing a brand-new PRD from scratch, code review, 历史文档归档去重, 业务复盘, 多维表字段清理, 会议纪要整理. Works in two modes: (1) Agent-native — the invoking agent does the analysis itself using gather.py; (2) Standalone CLI — script calls an external LLM (Claude / OpenAI / DeepSeek / 通义千问 / Kimi / 智谱 GLM / 豆包 / Ollama / 飞书 AI 等 16 种)."
metadata:
  requires:
    bins: ["lark-cli", "python3"]
---

# Lark PRD Sentry — PRD 评审哨兵

## AI 调用指引(★ 先读这里)

本 skill 支持 **两种执行模式**,请根据你的身份选择:

### 🤖 模式 A · Agent-Native(**Claude Code / Cursor 等 Agent 调用时的推荐流程**)

你已经是 LLM 了 —— 不需要让脚本再去调外部 LLM。正确流程:

```bash
# 1. 采集数据(读 PRD + 找相似历史 + 读 Bug + 加载 prompts)
python3 scripts/gather.py run --prd-url <user-provided-url-or-path>

# 离线 demo(用 examples/)
python3 scripts/gather.py demo
```

`gather.py` 输出 JSON,包含:
- `prd` — 正文 + blocks(用于评论锚定)
- `historical_prds` + `bugs_by_prd` — 相似历史 PRD 及其线上 Bug
- `tech_spec` / `test_case` — 跨文档数据(可选)
- `dimensions` — 10 审查维度配置
- `prompts.structural / historical / cross_doc` — **3 个填好数据的 prompt**,直接用

**拿到数据后你要做的**:
1. 读 `prompts.structural` → 按它的 JSON schema 做 10 维度审查(你自己分析,不要调 LLM)
2. 读 `prompts.historical`(非 null 时)→ 做历史教训对照
3. 读 `prompts.cross_doc`(非 null 时)→ 做跨文档一致性检查
4. 合成 ReviewResult(verdict + top_risks)
5. 按用户意图调用 writers:
   - `from writers.comment_anchor import anchor_findings` → 评论锚定 PRD 原文段落
   - `from writers.im_card import build_card, send` → 推 IM 卡片
   - `from writers.task_dispatcher import dispatch_tasks` → 建待办 @ owner
6. `from render import render_markdown` → 生成 markdown 报告给用户

**关键原则**:
- `anchor_text` 必须是 PRD 原文逐字片段,否则评论挂不上去
- 只有 `confidence ≥ 0.7` 的问题才回写评论/待办,避免污染文档
- 默认 dry-run,除非用户明确要求 `--execute`

### 🔧 模式 B · Standalone CLI(无 Agent,由 PM/CI 直接跑)

用户自己在终端跑、接入 CI、审批流 webhook 场景下,走这条路。
脚本内置 LLM 客户端,会自动调用用户配置的 Provider(默认 OpenAI 兼容):

```bash
python3 scripts/check.py run --prd-url <url> [options]
python3 scripts/check.py demo                             # 离线
python3 scripts/pre_review.py --meeting <event-id>        # 评审会联动
```

需要 `OPENAI_API_KEY`(或 `DEEPSEEK_API_KEY` / `ANTHROPIC_API_KEY` 等,取决于配置的 provider)。

## 这个 skill 做什么

把 PRD 评审从「开会前 PM 独自硬扛 + 会上才发现漏洞」变成:
- 📐 **10 维度结构化审查**(场景/状态机/埋点/权限/性能/合规/依赖/降级/指标/多端)
- 🔥 **历史教训注入**:读同类历史 PRD 的上线后 Bug,指出「这类功能过去踩过什么坑,当前 PRD 是否规避」
- 🔀 **跨文档一致性**:PRD ↔ 技术方案 ↔ 测试用例 矛盾检测
- 📝 **评论锚定**:把问题精准挂到 PRD 原文段落(而不是生成独立 Word 报告)
- 💬 **评审会联动**:会前 2h 自动推 IM 卡片、生成待办 @ owner

## 快速开始

```bash
# 前置检查
bash scripts/preflight.sh

# 离线 demo(无需任何 key)
PRD_SENTRY_OFFLINE=1 python3 scripts/check.py demo         # CLI 模式
python3 scripts/gather.py demo                              # Agent-native 模式

# 真实飞书环境(standalone CLI)
lark-cli auth login
export OPENAI_API_KEY=sk-...            # 默认 OpenAI 兼容;其他 provider 见 references/providers.md
python3 scripts/check.py run --prd-url <url> --post-comments --create-tasks --execute
```

## 退出码(CI / 审批流集成)

| Code | 含义 |
|---|---|
| 0 | PASS |
| 1 | 致命错误 |
| 2 | 参数错误 / 未登录 |
| 3 | BLOCKED,审批流应打回 |
| 4 | 部分模块降级 |

## 深入文档

| 需求 | 去看 |
|---|---|
| 完整命令参数、CI 集成示例 | [`references/commands.md`](references/commands.md) |
| 飞书 scope 权限速查、降级策略 | [`references/scopes.md`](references/scopes.md) |
| 架构、目录结构、关键设计 | [`references/architecture.md`](references/architecture.md) |
| 16 种 LLM Provider 配置详解 | [`references/providers.md`](references/providers.md) |
| 10 审查维度定义、阈值、回写规则 | [`references/dimensions-default.yaml`](references/dimensions-default.yaml) |
| Prompt 模板(结构化/历史/跨文档) | [`references/prompts/`](references/prompts/) |
| 3 分钟演示脚本 | [`DEMO.md`](DEMO.md) |

## 关键设计(为什么是这样)

- **双模式**:Agent 调用时 agent 自己分析(零冗余 LLM 调用);CLI 独立跑时走内置 LLM 客户端
- **历史教训注入** 是护城河:需要读**你们公司**的历史 PRD 和 Bug 库 —— 外部工具做不到
- **评论锚定** 让 AI 反馈嵌入协同文档 workflow,PM 打开 PRD 就看到评论浮在问题句子上方
- **dry-run 默认** 避免 AI 噪声污染真实文档,信心足够高(置信度 ≥ 0.7)才回写
- **纯 Python stdlib + 自包含**,单仓拷出可独立运行
- **默认 OpenAI 兼容协议**,16 LLM provider 一行切换,免绑定任何厂商
