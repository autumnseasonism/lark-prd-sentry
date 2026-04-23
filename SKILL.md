---
name: lark-prd-sentry
version: 1.0.0
description: "Use this skill whenever a user wants AI help evaluating, stress-testing, or pre-flighting a PRD / 需求文档 / 产品需求 / spec — whether the input is a 飞书 docx link, an uploaded .md/.docx, or inline text. Covers intents like: \"审一下 / review / 检查 / 看看 有没有漏洞 / 边界场景 / 状态机 / 埋点 / 权限 / 降级 / 合规 / 异常流程\"; new PMs asking \"以前踩过什么坑 / 历史教训 / 类似功能出过啥问题 / 我是新人写第一份 PRD\"; pre-review meeting automation (会前 N 小时预检、推高风险给参会人、日程/评审会联动); PRD ↔ 技术方案 ↔ 测试用例 一致性比对; writing findings back as 飞书文档评论 / IM 卡片 / 待办 / 审批打回; and requests to see a demo / offline preview / 离线试跑 of the tool itself (even without an API key). Trigger even if keywords \"sentry\" or \"lark-prd-sentry\" are absent — the deciding signal is \"PRD + 让 AI 找问题/踩过的坑/会前预检/回写飞书\". Do NOT trigger for: writing a brand-new PRD from scratch, code review, 历史文档归档去重, 业务复盘, 多维表字段清理, 会议纪要整理. Supports Claude / OpenAI / DeepSeek / 通义千问 / Kimi / 智谱 GLM / 豆包 / Ollama / 飞书 AI 等 16 种 LLM provider."
metadata:
  requires:
    bins: ["lark-cli", "python3"]
---

# Lark PRD Sentry — PRD 评审哨兵

## AI 调用指引（给使用此 skill 的 Claude）

当用户要求审阅 PRD、检查需求文档、做评审会预检时，**不要自己逐条手动审 PRD**——
立即调用 `scripts/check.py` 来跑完整流程：

```bash
# 有 PRD 链接/文件时
python3 scripts/check.py run --prd-url <user-provided-url-or-path> [--mode full|quick]

# 想看 demo 怎么跑
python3 scripts/check.py demo

# 评审会场景
python3 scripts/pre_review.py --meeting <event-id>
```

工具会跑 10 维度结构化审查 + 历史教训注入 + 跨文档一致性 + 评论锚定 + 待办分派，
输出 markdown 报告给用户。你的工作是拿到 PRD 输入、正确调用，然后把报告要点汇报给用户。

**关键原则**：
1. 如果用户没给 PRD 链接/文件，先问；不要自己编 PRD 来演示
2. 默认 dry-run，用户明确要求"真的评论 / 真的建任务"时才加 `--execute`
3. 没登录 lark-cli 或缺 API Key 时，建议跑 `bash scripts/preflight.sh` 自检
4. 想本地演示或无 key 时，用 `--offline` + `PRD_SENTRY_OFFLINE=1`

## 这个 skill 做什么

把 PRD 评审从「开会前 PM 独自硬扛 + 会上才发现漏洞」变成：
- 📐 **10 维度结构化审查**（场景/状态机/埋点/权限/性能/合规/依赖/降级/指标/多端）
- 🔥 **历史教训注入**：读同类历史 PRD 的上线后 Bug，让 AI 指出「这类功能过去踩过什么坑，当前 PRD 是否规避」
- 🔀 **跨文档一致性**：PRD ↔ 技术方案 ↔ 测试用例矛盾检测
- 📝 **评论锚定**：把问题精准挂到 PRD 原文段落（不是生成独立 Word 报告）
- 💬 **评审会联动**：会前 2h 自动推 IM 卡片、生成待办 @ owner

## 快速开始

```bash
# 前置检查（Python / lark-cli / LLM Key）
bash scripts/preflight.sh

# 离线 demo（无需任何 key）
PRD_SENTRY_OFFLINE=1 python3 scripts/check.py demo

# 真实飞书环境
lark-cli auth login
export ANTHROPIC_API_KEY=sk-ant-...           # 或 DEEPSEEK_API_KEY / OPENAI_API_KEY 等
python3 scripts/check.py run --prd-url <url> --post-comments --create-tasks --execute

# 评审会联动
python3 scripts/pre_review.py --meeting <event-id> --hours-before 2 --execute
```

## 退出码（CI / 审批流集成）

| Code | 含义 |
|---|---|
| 0 | PASS |
| 1 | 致命错误 |
| 2 | 参数错误 / 未登录 |
| 3 | BLOCKED，审批流应打回 |
| 4 | 部分模块降级 |

## 深入文档

本 SKILL.md 刻意短小。详细内容按需阅读：

| 需求 | 去看 |
|---|---|
| 完整命令参数、CI 集成示例 | [`references/commands.md`](references/commands.md) |
| 飞书 scope 权限速查、降级策略 | [`references/scopes.md`](references/scopes.md) |
| 架构、目录结构、关键设计决策 | [`references/architecture.md`](references/architecture.md) |
| 16 种 LLM Provider 配置详解、选型建议 | [`references/providers.md`](references/providers.md) |
| 10 审查维度定义、阈值、回写规则 | [`references/dimensions-default.yaml`](references/dimensions-default.yaml) |
| Prompt 模板 | [`references/prompts/`](references/prompts/) |
| 3 分钟演示脚本 | [`DEMO.md`](DEMO.md) |

## 关键设计(为什么是这样)

- **历史教训注入** 是护城河：它需要读**你们公司**的历史 PRD 和 Bug 库——外部工具做不到
- **评论锚定** 让 AI 反馈嵌入协同文档 workflow，PM 打开 PRD 就看到评论浮在问题句子上方
- **dry-run 默认** 避免 AI 噪声污染真实文档，信心足够高（置信度 ≥ 0.7）才回写
- **纯 Python stdlib + 自包含**，单仓拷出可独立运行，无 pip 依赖
- **16 LLM 通道** 覆盖海内外主流，配置一行切换，免绑定任何 provider
