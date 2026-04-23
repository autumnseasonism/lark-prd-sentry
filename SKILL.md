---
name: lark-prd-sentry
version: 2.0.0
description: "Use this skill whenever a user wants AI help evaluating, stress-testing, or pre-flighting a PRD / 需求文档 / 产品需求 / spec — whether the input is a 飞书 docx link, an uploaded .md/.docx, or inline text. Covers intents like: \"审一下 / review / 检查 / 看看 有没有漏洞 / 边界场景 / 状态机 / 埋点 / 权限 / 降级 / 合规 / 异常流程\"; new PMs asking \"以前踩过什么坑 / 历史教训 / 类似功能出过啥问题 / 我是新人写第一份 PRD\"; pre-review meeting automation (会前 N 小时预检、推高风险给参会人、日程/评审会联动); PRD ↔ 技术方案 ↔ 测试用例 一致性比对; writing findings back as 飞书文档评论 / IM 卡片 / 待办 / 审批打回; and requests to see a demo / offline preview / 离线试跑 of the tool itself. Trigger even if keywords \"sentry\" or \"lark-prd-sentry\" are absent — the deciding signal is \"PRD + 让 AI 找问题/踩过的坑/会前预检/回写飞书\". Do NOT trigger for: writing a brand-new PRD from scratch, code review, 历史文档归档去重, 业务复盘, 多维表字段清理, 会议纪要整理. This is an agent-native skill — the calling agent (Claude Code / Cursor / etc.) performs the analysis itself; no external LLM is invoked."
metadata:
  requires:
    bins: ["lark-cli", "python3"]
---

# Lark PRD Sentry — PRD 评审哨兵

**纯 Agent-Native Skill**:你(调用本 skill 的 AI Agent)本身就是 LLM,本 skill 不再内置任何 LLM 客户端——你**自己做分析**,脚本只负责**采集数据 + 回写飞书**。

## 调用指引(必读)

### 完整流程(3 步)

```
┌────────────┐    ┌─────────────────┐    ┌────────────┐
│ 1. gather  │───▶│ 2. 你分析(LLM) │───▶│  3. write  │
└────────────┘    └─────────────────┘    └────────────┘
  采集 PRD           按 prompts 产出       评论 / 待办 / IM
  + 历史 + bug        JSON 结果            markdown 报告
```

### 步骤 1:采集数据

```bash
# 真实场景
python3 scripts/gather.py run --prd-url <url-or-path> \
  [--tech-spec <url>] [--test-case <url>] \
  [--related-wiki <space-id>]

# 离线 demo(用 examples/)
python3 scripts/gather.py demo
```

输出 JSON 到 stdout,包含:
- `prd` — 标题 + 正文 + blocks(每个 block 有 id,用于评论精准锚定)
- `historical_prds` · `bugs_by_prd` — 相似历史 PRD + 关联线上 Bug
- `tech_spec` · `test_case` — 跨文档数据(可选)
- `dimensions` · `thresholds` — 10 维度审查配置
- `prompts.structural` · `prompts.historical` · `prompts.cross_doc` — **3 个填好数据的 prompt**,直接用
- `_agent_guide` — 给你的分步指南

### 步骤 2:你自己分析

读 `prompts.structural`,按它要求的 JSON schema 输出 10 维度审查结果。
同理处理 `historical` / `cross_doc`(如果非 null)。
合成完整 `ReviewResult`(参考 [`references/output-schemas/review-result.schema.json`](references/output-schemas/review-result.schema.json)),决定 `verdict`(pass / needs_revision / blocked),提取 `top_risks`。

**关键要求**:
- `anchor_text` 必须是 PRD 原文**逐字摘录**,否则下一步评论挂不上去
- `confidence` ≥ 0.7 的问题才值得回写,低于此阈值丢弃

### 步骤 3:回写飞书

用 `scripts/write.py` 的 4 个子命令(默认 `dry_run`,加 `--execute` 才真落地):

```bash
# 评论锚定到 PRD 原文段落
python3 scripts/write.py comments --prd prd.json --findings findings.json [--execute]

# 推 IM 交互卡片
python3 scripts/write.py im-card --prd prd.json --result result.json \
  --receive-id <chat_id> [--execute]

# TOP 风险转飞书待办
python3 scripts/write.py tasks --risks top-risks.json --prd-url <url> [--execute]

# 生成 markdown 报告(不写飞书)
python3 scripts/write.py render --result result.json --out out/report.md
```

文件路径可用 `-` 从 stdin 读,方便串联。

## 本 Skill 解决什么

把 PRD 评审从「开会前 PM 独自硬扛 + 会上才发现漏洞」变成:
- 📐 **10 维度结构化审查**(场景/状态机/埋点/权限/性能/合规/依赖/降级/指标/多端)
- 🔥 **历史教训注入**:读同类历史 PRD 的上线后 Bug,指出「这类功能过去踩过什么坑,当前 PRD 是否规避」—— 这是外部 AI 工具做不到的护城河
- 🔀 **跨文档一致性**:PRD ↔ 技术方案 ↔ 测试用例 矛盾检测
- 📝 **评论精准锚定**:问题挂到 PRD 原文段落(不是生成独立 Word)
- 💬 **评审会联动**:通过 Agent 编排日历 → gather → 分析 → IM 推送 + 待办

## 快速开始

```bash
bash scripts/preflight.sh                      # 前置检查
python3 scripts/gather.py demo                  # 离线 demo
```

## 深入文档

| 需求 | 去看 |
|---|---|
| 完整命令参数、CI 集成示例 | [`references/commands.md`](references/commands.md) |
| 飞书 scope 权限速查、降级策略 | [`references/scopes.md`](references/scopes.md) |
| 架构、数据流、关键设计 | [`references/architecture.md`](references/architecture.md) |
| 10 审查维度定义、阈值 | [`references/dimensions-default.yaml`](references/dimensions-default.yaml) |
| Prompt 模板(结构化/历史/跨文档) | [`references/prompts/`](references/prompts/) |
| ReviewResult JSON Schema | [`references/output-schemas/review-result.schema.json`](references/output-schemas/review-result.schema.json) |
| 3 分钟演示脚本 | [`DEMO.md`](DEMO.md) |

## 关键设计

- **Agent-Native**:Agent 自己是 LLM,不必让脚本再调一层 —— 零冗余 LLM 成本、零 API Key 管理
- **历史教训注入**:读**你们公司**的历史 PRD 和 Bug 库 —— 外部工具不可复刻
- **评论锚定**:AI 反馈挂到 PRD 原文段落,嵌入协同文档 workflow
- **dry-run 默认**:避免 AI 噪声污染真实文档,confidence ≥ 0.7 才回写
- **纯 Python stdlib + 自包含**:单仓拷出可独立运行,零 pip 依赖
