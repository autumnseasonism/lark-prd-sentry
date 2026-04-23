<div align="center">

# 🛡️ Lark PRD Sentry

**让 AI Agent 替你审 PRD:挖边界、找漏洞、读历史教训**

_基于飞书 CLI 的 Agent-Native PRD 评审哨兵 —— Agent 自己做分析,skill 只负责采集数据与回写飞书_

[![Python 3.8+](https://img.shields.io/badge/python-3.8+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Lark CLI](https://img.shields.io/badge/lark--cli-powered-orange.svg)](https://open.feishu.cn)
[![Agent Native](https://img.shields.io/badge/agent--native-zero_LLM_overhead-purple.svg)](SKILL.md)
[![Tests](https://img.shields.io/badge/tests-offline_e2e_passing-brightgreen.svg)](scripts/local_test.py)

```bash
# 零配置体验 — 离线 demo,30 秒跑通
git clone https://github.com/autumnseasonism/lark-prd-sentry.git && cd lark-prd-sentry
python3 scripts/gather.py demo
```

[**⚡ 30 秒上手**](#-快速开始) ·
[**🏗️ 架构**](#️-架构) ·
[**🤖 为什么 Agent-Native**](#-为什么-agent-native) ·
[**📖 文档**](references/) ·
[**🎬 Demo**](DEMO.md)

</div>

---

## 💡 为什么做这个

每个产品经理每周都在写 PRD,每份 PRD 评审都面临同样的痛点:

- 📝 **PM 写完自己看不出漏洞** —— 评审会上被锤,返工
- 📞 **评审会 30 分钟读不完** —— 研发/测试抓不到关键风险
- 🔁 **历史踩过的坑反复复踩** —— 新 PM 不知道「这类功能过去漏过什么」
- 🔀 **PRD ↔ 技术方案 ↔ 测试用例对不上** —— 开发到一半才发现场景漏了

> 一次漏检的边界场景 = 一次 P1 故障 = 平均损失 **1–5 万元** + 一周返工。

**Lark PRD Sentry** 把 PRD 评审从「凭记忆 + 拍脑袋」升级成「AI Agent 结构化审查 + 读你们公司历史教训 + 把反馈精准挂回 PRD 原文段落」。

---

## 🎯 核心能力

<table>
<tr>
<td width="33%" valign="top">

### 🔥 历史教训注入
从同知识库相似历史 PRD 读**线上 Bug / 工单 / 复盘**,归纳共性类别,对照检查当前 PRD 是否规避。

> 外部 AI 工具做不到 —— 需要你们公司的真实历史数据。

</td>
<td width="33%" valign="top">

### 📐 10 维度结构化审查
场景 / 状态机 / 埋点 / 权限 / 性能 / 合规 / 依赖 / 降级 / 指标 / 多端。
每维度输出 ✅/⚠️/❌ + 置信度 + 原文锚点。YAML 可配置。

</td>
<td width="33%" valign="top">

### 🔀 跨文档一致性
PRD ↔ 技术方案 ↔ 测试用例 矛盾检测:
- 能力不匹配(PRD 要 1000 QPS,方案单机单库)
- 场景覆盖缺口
- 数据定义冲突

</td>
</tr>
<tr>
<td valign="top">

### 📝 评论精准锚定
AI 反馈**逐条挂到 PRD 原文段落**(不是生成独立 Word)。
`fuzzy match + block_id` 定位,失败降级为全局评论。

</td>
<td valign="top">

### 💬 评审会联动
Agent 编排:读日程 → 抽 PRD → 分析 → IM 卡片推参会人 → 高风险转待办 @ owner。

</td>
<td valign="top">

### 🚦 审批流卡点
Agent 根据 verdict 决定是否打回审批。
渲染 markdown 报告给 CI 或人类阅读。

</td>
</tr>
</table>

---

## 🤖 为什么 Agent-Native

**传统 AI 工具**:工具内部调一次 LLM → 返回结果 → 用户再用另一个 LLM Agent 处理 —— **两次 LLM,冗余浪费**。

**Lark PRD Sentry v2**:Agent 自己就是 LLM,不需要再套一层。

```
┌──────────────────────┐
│  Claude Code / Cursor│  ← 你 (agent)
│    (已经是 LLM)       │
└──────┬───────────────┘
       │ subprocess
       ▼
┌──────────────────────┐
│  scripts/gather.py   │  采集 PRD + 历史 + Bug,不调 LLM
│  → JSON + 3 prompts  │
└──────┬───────────────┘
       │ 你读 prompts,自己分析(就在你自己的上下文里)
       ▼
┌──────────────────────┐
│  scripts/write.py    │  把你的分析结果回写到飞书
│  comments / im-card  │
│  tasks / render      │
└──────────────────────┘
```

**收益**:
- ✅ 零 LLM API Key 管理(用 agent 自己的)
- ✅ 零 LLM 费用叠加
- ✅ 零厂商锁定
- ✅ 分析过程对用户透明(在 agent 自己的对话里)

---

## 🚀 快速开始

### 离线 Demo(零配置,30 秒)

```bash
git clone https://github.com/autumnseasonism/lark-prd-sentry.git
cd lark-prd-sentry
bash scripts/preflight.sh                       # 前置检查
python3 scripts/gather.py demo                   # 采集示例数据
```

`gather.py demo` 会输出一个完整的 JSON:10 维度配置、3 份历史 PRD、6 条 Bug、3 个填好数据的 prompt。拿这个 JSON 给你的 Claude Code / Cursor 看,让它完成分析。

### 真实飞书环境

```bash
# 1. 登录飞书
lark-cli auth login

# 2. 采集
python3 scripts/gather.py run \
  --prd-url       https://xxx.feishu.cn/docx/XXXXX \
  --tech-spec     https://xxx.feishu.cn/docx/YYYYY \
  --test-case     https://xxx.feishu.cn/docx/ZZZZZ \
  --related-wiki  <wiki-space-id>

# 3. Agent 读输出、做分析、按照 _agent_guide 调用 write.py 回写飞书
# (或把完整流程交给 Claude Code 等 agent,它会自动执行)
```

---

## 🏗️ 架构

```mermaid
graph LR
    A[Agent Claude/Cursor] -->|subprocess| B[gather.py]
    B --> C[prd_fetcher]
    B --> D[similar_prd_finder]
    B --> E[bug_fetcher]
    C --> F[结构化 JSON + 3 prompts]
    D --> F
    E --> F
    F -->|Agent 读取| A
    A -->|自己分析| G[ReviewResult]
    G -->|subprocess| H[write.py]
    H --> I[comment_anchor → 飞书评论]
    H --> J[im_card → 飞书 IM]
    H --> K[task_dispatcher → 飞书待办]
    H --> L[render → markdown]
```

**核心原则**:
- 每个模块**单一职责**:采集 / 写入 / 渲染,无 LLM 逻辑
- `gather.py` 与 `write.py` 解耦:中间的分析步由 Agent 负责
- 所有写入默认 `dry-run`,`--execute` 才落地
- 纯 Python stdlib,零 pip 依赖

详细架构 → [`references/architecture.md`](references/architecture.md)

---

## 📐 10 维度结构化审查

| # | 维度 | 关键检查点 |
|---|---|---|
| 1 | 🎯 用户场景完整性 | 主 / 异常 / 边界流程 |
| 2 | 🔄 状态机闭环 | 入口 / 出口 / 孤岛状态 |
| 3 | 📊 数据与埋点 | 埋点口径 / 数据链路 |
| 4 | 🔑 权限与角色矩阵 | 每角色可做动作 |
| 5 | ⚡ 性能与容量 | QPS / 并发 / 峰值假设 |
| 6 | 🔒 合规安全与隐私 | 敏感数据 / 审计日志 |
| 7 | 🔗 依赖与前置条件 | 上下游依赖 / 版本约束 |
| 8 | 🔙 回滚与降级 | 灰度 / 回滚 / 熔断 |
| 9 | 📈 成功指标 | SMART 检查 |
| 10 | 🌐 国际化与多端 | 多语言 / 多端一致 |

支持 YAML 自定义维度以适配各公司 PRD 模板 → [`references/dimensions-default.yaml`](references/dimensions-default.yaml)

---

## 🧪 测试

```bash
python3 scripts/local_test.py     # E2E 离线测试(覆盖 gather + write 全流程)
```

---

## 📁 目录结构

<details>
<summary><b>点击展开完整结构</b></summary>

```
lark-prd-sentry/
├── SKILL.md                             # Agent 调用入口
├── README.md                            # 你正在看的
├── DEMO.md                              # 3 分钟演示脚本
├── LICENSE                              # MIT
├── scripts/
│   ├── gather.py                ★       # 采集数据(不调 LLM)
│   ├── write.py                 ★       # 统一回写 dispatcher
│   ├── render.py                        # markdown 渲染
│   ├── lark_cli.py                      # lark-cli 封装
│   ├── yaml_lite.py                     # stdlib YAML 解析
│   ├── preflight.sh                     # 前置检查
│   ├── local_test.py                    # E2E 离线测试
│   ├── collectors/
│   │   ├── prd_fetcher.py
│   │   ├── similar_prd_finder.py
│   │   └── bug_fetcher.py
│   └── writers/
│       ├── comment_anchor.py    ★       # 评论锚定核心算法
│       ├── im_card.py
│       └── task_dispatcher.py
├── references/
│   ├── commands.md                      # 完整命令参数
│   ├── scopes.md                        # 飞书权限 scope
│   ├── architecture.md                  # 架构 / 数据流 / 设计决策
│   ├── dimensions-default.yaml          # 10 维度 + 阈值配置
│   ├── prompts/                         # 3 个 prompt 模板
│   └── output-schemas/
├── evals/
│   ├── evals.json                       # skill-creator 测试集
│   └── trigger-evals.json               # description 优化测试
└── examples/
    ├── sample-prd.md                    # demo 当前待审 PRD
    ├── sample-historical/                # 3 份历史 PRD
    ├── sample-bugs/bugs.json            # 6 条 Bug 记录
    ├── sample-tech-spec.md
    ├── sample-test-cases.md
    └── sample-meeting.json
```

</details>

---

## 🤝 贡献

欢迎 issue 和 PR!典型可贡献方向:

- 📐 新增审查维度 YAML 模板(面向特定行业 / 场景)
- 🎨 Prompt 优化(在 `references/prompts/` 调优)
- 🧪 扩充 `evals/` 测试用例

---

## 📄 License

[MIT](LICENSE) © 2026

<div align="center">

---

**如果这个项目对你有帮助,欢迎点亮 ⭐**

_Built with ❤️ for PMs who are tired of reviewing PRDs by hand_

</div>
