<div align="center">

# 🛡️ Lark PRD Sentry

**让 AI 替你审 PRD:挖边界、找漏洞、读历史教训**

_基于飞书 CLI 的智能 PRD 评审哨兵,把 PRD 评审从「开会前 PM 独自硬扛」升级为「AI 预检 + 历史教训注入 + 评论精准锚定」_

[![Python 3.8+](https://img.shields.io/badge/python-3.8+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Lark CLI](https://img.shields.io/badge/lark--cli-powered-orange.svg)](https://open.feishu.cn)
[![LLM Providers](https://img.shields.io/badge/LLM-16_providers-purple.svg)](references/providers.md)
[![Tests](https://img.shields.io/badge/tests-26%2F26_passing-brightgreen.svg)](scripts/local_test.py)

```bash
# 零配置体验 — 30 秒跑通完整 demo
git clone https://github.com/autumnseasonism/lark-prd-sentry.git && cd lark-prd-sentry
PRD_SENTRY_OFFLINE=1 python3 scripts/check.py demo
```

[**⚡ 30 秒上手**](#-快速开始) ·
[**🏗️ 架构**](#️-架构) ·
[**🤖 LLM 支持**](#-支持-16-种-llm-provider) ·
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

**Lark PRD Sentry** 把 PRD 评审从「凭记忆 + 拍脑袋」升级成「AI 结构化审查 + 读你们公司历史教训 + 把反馈精准挂回 PRD 原文段落」。

---

## 🎯 核心能力

<table>
<tr>
<td width="33%" valign="top">

### 🔥 历史教训注入
从同知识库相似历史 PRD 读**线上 Bug / 工单 / 复盘**,归纳共性类别,对照检查当前 PRD 是否规避。

> 这是外部 AI 工具做不到的 — 它需要你们公司的真实历史数据。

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
- 场景覆盖缺口(PRD 提到,测试没写)
- 数据定义冲突

</td>
</tr>
<tr>
<td valign="top">

### 📝 评论精准锚定
AI 反馈**逐条挂到 PRD 原文段落**(不是生成独立 Word)。
`fuzzy match + block_id` 实现跨 docx 块精准定位,失败自动降级为全局评论。

</td>
<td valign="top">

### 💬 评审会联动
`pre_review.py --meeting <event-id>` 一条命令:
1. 从日程读 PRD/技术方案/测试用例
2. 会前 2h 跑完审查
3. 推送 IM 卡片给所有参会人
4. 高风险转待办 @ owner

</td>
<td valign="top">

### 🚦 审批流卡点
严重缺失 → 审批自动打回。
退出码规范 `pass=0 / blocked=3 / degraded=4`,直接给 CI / 审批流对接。

</td>
</tr>
</table>

---

## 🚀 快速开始

### 离线 Demo(零配置,30 秒)

无需飞书账号、无需 API Key,就能看到完整效果:

```bash
git clone https://github.com/autumnseasonism/lark-prd-sentry.git
cd lark-prd-sentry
bash scripts/preflight.sh                               # 前置检查
PRD_SENTRY_OFFLINE=1 python3 scripts/check.py demo      # 运行 demo
```

预期输出:
- ✅ 10 维度审查(3 个严重缺失)
- ✅ 归纳 4 类历史教训(2 类当前未覆盖)
- ✅ 检测 2 处跨文档矛盾
- ✅ 生成 10 条评论(9 条精准锚定到原文 block)
- ✅ 生成 3 条待办 · 推送 IM 卡片
- ⏱️ 耗时 < 1s(离线 mock 模式)

报告输出到 `out/review-*.md` 和 `out/review-*.json`。

### 两种执行模式

| 模式 | 适用场景 | 是否调外部 LLM | 入口脚本 |
|---|---|---|---|
| 🤖 **Agent-Native** | 由 Claude Code / Cursor 等 Agent 调用 | ❌ 不调(Agent 自己就是 LLM,避免冗余) | `scripts/gather.py` |
| 🔧 **Standalone CLI** | PM 自己终端 / CI / 审批流 webhook | ✅ 调(内置 16 provider 统一通道) | `scripts/check.py` · `scripts/pre_review.py` |

### Agent-Native(推荐给 Agent 使用者)

Agent 直接拿数据、自己分析,零冗余 LLM 调用:

```bash
python3 scripts/gather.py run --prd-url <url>    # 输出结构化 JSON + 3 个 prompt
python3 scripts/gather.py demo                    # 离线 demo
```

Agent 读取 JSON 后,按内嵌的 `_agent_guide` 自己完成分析 → 调 `writers/` 模块落地。

### Standalone CLI(PM 自己跑 / CI / 审批流)

```bash
# 1. 登录飞书 + 配置 LLM(默认 OpenAI 兼容协议)
lark-cli auth login
export OPENAI_API_KEY=sk-...                 # 或 DEEPSEEK / QWEN / ANTHROPIC 等
                                              # 自定义网关? 在 prd-sentry.yaml 里改 base_url

# 2. 单次审查
python3 scripts/check.py run \
  --prd-url       https://xxx.feishu.cn/docx/XXXXX \
  --tech-spec     https://xxx.feishu.cn/docx/YYYYY \
  --test-case     https://xxx.feishu.cn/docx/ZZZZZ \
  --related-wiki  <wiki-space-id> \
  --related-base  <bug-base-url> \
  --post-comments --create-tasks --send-im <chat-id> \
  --execute

# 3. 评审会联动(会前 2 小时自动预检)
python3 scripts/pre_review.py \
  --meeting <event-id> --hours-before 2 --execute
```

---

## 🏗️ 架构

```mermaid
graph LR
    A[CLI 手动] --> D[prd_fetcher]
    B[日历触发] --> D
    C[审批 webhook] --> D
    D --> E[similar_prd_finder]
    D --> F[bug_fetcher]
    E --> G{AI 推理}
    F --> G
    D --> G
    G --> H[10 维度审查]
    G --> I[历史教训对照]
    G --> J[跨文档矛盾]
    H --> K[comment_anchor]
    I --> K
    J --> K
    K --> L[飞书文档评论]
    H --> M[im_card]
    I --> M
    M --> N[飞书 IM 卡片]
    H --> O[task_dispatcher]
    O --> P[飞书待办 @owner]
```

**核心设计**:
- `review_prd(options) -> result` 纯函数主流程,CLI / 日历联动 / 审批 webhook 都调它
- 每个模块可独立熔断,失败只返回 `exit_code=4`,不影响其他部分产出
- 所有写入默认 `dry-run`,`--execute` 才真实落地
- 纯 Python stdlib,零 pip 依赖,单仓拷出可独立运行

详细架构 → [`references/architecture.md`](references/architecture.md)

---

## 🤖 支持 16 种 LLM Provider

**一行配置切换模型**。除 Anthropic 与 lark-ai 外,其余均走 OpenAI 兼容协议:

<table>
<tr>
<td>

**🌏 海外**
- `anthropic` (Claude)
- `openai` (GPT)
- `azure` (Azure OpenAI)

</td>
<td>

**🇨🇳 国产主流**
- `deepseek` (DeepSeek)
- `qwen` (通义千问)
- `moonshot` (Kimi)
- `zhipu` (智谱 GLM)
- `doubao` (豆包)

</td>
<td>

**🧩 更多**
- `minimax` `yi` `baichuan`
- `hunyuan` (腾讯混元)

</td>
<td>

**🏠 本地 / 自托管**
- `ollama`
- `vllm`
- `custom` (任意 OpenAI 兼容)
- `lark-ai` (飞书原生)

</td>
</tr>
</table>

切换示例:

```yaml
# prd-sentry.yaml — 改这一行就换模型
llm:
  provider: deepseek          # 或 anthropic / qwen / moonshot / ...
  model: deepseek-chat
```

详解与选型建议 → [`references/providers.md`](references/providers.md)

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

## ⚙️ 退出码规范(给 CI / 审批流用)

| Code | 含义 | 典型处理 |
|:---:|---|---|
| 🟢 **0** | PASS | 放行 |
| 🔴 **1** | 致命错误 | CI 失败,人工介入 |
| 🟡 **2** | 参数错误 / 未登录 | 提示用法 |
| 🛑 **3** | BLOCKED(verdict) | **审批流自动打回** |
| 🟠 **4** | 部分模块降级 | 产出可用,人工复核 |

CI 集成示例:

```bash
python3 scripts/check.py run --prd-url "$PRD" --mode quick
EXIT=$?
if [ $EXIT -eq 3 ]; then
  echo "::error::PRD 严重缺失,评审打回"
  exit 1
fi
```

---

## 🧪 测试

```bash
python3 scripts/local_test.py     # E2E 离线测试(26 cases,全离线,零依赖)
python3 scripts/llm_test.py       # 16 provider 结构检查 + mock 覆盖
python3 scripts/llm_test.py --live --provider deepseek  # 真实 API 连通性
```

所有测试均通过。CI 可直接接入。

---

## 📁 目录结构

<details>
<summary><b>点击展开完整结构</b></summary>

```
lark-prd-sentry/
├── SKILL.md                             # Claude Code Skill 入口
├── README.md                            # 你正在看的
├── DEMO.md                              # 3 分钟演示脚本
├── LICENSE                              # MIT
├── prd-sentry.yaml.example              # 配置样例(10 种 provider)
├── scripts/
│   ├── gather.py                ★       # Agent-native 数据采集(不调 LLM)
│   ├── check.py                 ★       # CLI 入口(薄包装)
│   ├── pre_review.py            ★       # 评审会联动
│   ├── core.py                  ★       # review_prd() 纯函数主流程(standalone)
│   ├── render.py                        # markdown 渲染
│   ├── llm_client.py                    # 16 种 LLM provider 统一通道
│   ├── lark_cli.py                      # lark-cli 封装
│   ├── yaml_lite.py                     # stdlib YAML 解析
│   ├── preflight.sh                     # 前置检查
│   ├── local_test.py · llm_test.py      # 测试
│   ├── collectors/
│   │   ├── prd_fetcher.py
│   │   ├── similar_prd_finder.py
│   │   └── bug_fetcher.py
│   ├── reviewers/
│   │   ├── structural.py
│   │   ├── historical.py        ★       # 历史教训注入(护城河)
│   │   └── cross_doc.py
│   └── writers/
│       ├── comment_anchor.py    ★       # 评论锚定到 block
│       ├── im_card.py
│       └── task_dispatcher.py
├── references/
│   ├── commands.md                      # 完整命令参数
│   ├── scopes.md                        # 飞书权限 scope
│   ├── architecture.md                  # 架构 / 数据流 / 设计决策
│   ├── providers.md                     # 16 LLM provider 详解
│   ├── dimensions-default.yaml          # 10 维度 + 阈值配置
│   ├── prompts/                         # 3 个 prompt 模板
│   └── output-schemas/
├── evals/
│   ├── evals.json                       # skill-creator 规范测试集
│   └── trigger-evals.json               # description 优化测试
└── examples/
    ├── sample-prd.md                    # demo 当前待审 PRD
    ├── sample-historical/                # 3 份历史 PRD
    ├── sample-bugs/bugs.json            # 6 条 Bug 记录
    ├── sample-tech-spec.md
    ├── sample-test-cases.md
    ├── sample-meeting.json              # 评审会日程
    └── mock-responses.json              # 离线 LLM mock
```

</details>

---

## 🎬 示例输出

<details>
<summary><b>Demo 跑完会得到一份什么样的报告?</b>(点击展开)</summary>

```markdown
# PRD 评审哨兵报告

- **文档**:积分商城退款功能 PRD v1
- **结论**:🛑 **BLOCKED**
- **建议**:严重缺失 3 项 / 历史教训未覆盖 2 项 / 跨文档高风险 1 处

## 一、结构化审查(56/100)

| 维度 | 状态 | 得分 | 主要问题 |
|---|---|---|---|
| 数据与埋点 | ❌ missing | 20 | PRD 中完全未提及埋点和数据采集需求 |
| 回滚与降级 | ❌ missing | 25 | 未提及灰度发布和回滚方案 |
| 性能与容量 | ❌ missing | 30 | 无并发与性能指标说明 |
| 状态机闭环 | ⚠️ weak | 65 | 退款状态「审核中」无超时出口路径 |
| ... (共 10 维度)

## 二、历史教训注入

### ❌ 跨时区时间戳处理
- 历史依据:《会员退款 v2》上线后 P1 故障:东八区用户跨日边界触发提前过期
- 当前 PRD 覆盖:**missing**
- 💡 建议:所有时间判断使用 UTC 存储,展示时按用户时区转换

### 🟡 并发退款幂等性
- 历史依据:《会员退款 v2》:客户端重试导致一笔订单退款两次,资损 1.2 万元
- 当前 PRD 覆盖:**partial**
- 💡 建议:补充幂等键设计,网关超时重试不重复扣款

## 三、跨文档一致性

- 🔴 **ability_mismatch**: PRD 要求 1000 单/分钟,但技术方案单实例单库
- 🟡 **scenario_gap**: PRD 部分退款场景在测试用例中没有对应用例

## 四、TOP 风险点(建议转为待办)

1. 🔴 PRD 中完全未提及埋点和数据采集需求 → @data_pm (due 1d)
2. 🔴 退款状态「审核中」无超时出口路径 → @tech_lead (due 1d)
3. 🔴 [历史教训未覆盖] 跨时区时间戳处理 → @pm (due 1d)
```

</details>

---

## 🤝 贡献

欢迎 issue 和 PR!典型可贡献方向:

- 🌐 新增 LLM provider(在 `scripts/llm_client.py` 的 `PROVIDERS` 字典加一行即可)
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
