# Architecture

## 数据流

```
用户触发                   数据采集                  AI 推理              结果落地
┌────────┐   ┌──────────────────┐   ┌──────────┐    ┌────────────────────┐
│CLI 手动│──▶│ prd_fetcher      │──▶│ structural ─▶│ 10 维度结果        │──▶│ comment_anchor    │
│日历触发│   │ similar_prd_finder│   │ historical─▶│ 历史教训对照       │   │ im_card          │
│审批 hook│  │ bug_fetcher      │   │ cross_doc ──▶│ 跨文档矛盾         │   │ task_dispatcher  │
└────────┘   └──────────────────┘   └──────────┘    └────────────────────┘    └───────────────────┘
```

每一步独立、可熔断、可断点续跑。任一模块失败只会让 `exit_code=4`，其他部分照常产出。

## 目录结构

```
lark-prd-sentry/
├── SKILL.md                             # 触发 + 指引（短,<150 行）
├── README.md                            # 用户向总览
├── DEMO.md                              # 3 分钟 demo 脚本
├── prd-sentry.yaml.example              # 配置样例（10 种 provider）
├── LICENSE
├── scripts/
│   ├── core.py                          # ★ review_prd() 主流程
│   ├── render.py                        # markdown / summary 渲染
│   ├── check.py                         # CLI 入口（薄包装）
│   ├── pre_review.py                    # 评审会联动（调 core.review_prd）
│   ├── llm_client.py                    # 16 provider 统一 LLM 通道
│   ├── lark_cli.py                      # lark-cli subprocess 封装
│   ├── yaml_lite.py                     # PyYAML 优雅降级
│   ├── local_test.py                    # E2E 离线测试
│   ├── llm_test.py                      # LLM provider 连通性测试
│   ├── preflight.sh                     # 前置检查 + API Key 探测
│   ├── collectors/
│   │   ├── prd_fetcher.py               # 读 PRD 正文 + blocks
│   │   ├── similar_prd_finder.py        # 历史 PRD 检索（keyword Jaccard）
│   │   └── bug_fetcher.py               # Bug 多维表读取
│   ├── reviewers/
│   │   ├── structural.py                # 10 维度审查
│   │   ├── historical.py                # 历史教训注入（核心差异化）
│   │   └── cross_doc.py                 # 跨文档一致性
│   └── writers/
│       ├── comment_anchor.py            # AI 反馈锚定到 PRD block_id
│       ├── im_card.py                   # 飞书交互卡片
│       └── task_dispatcher.py           # 待办分派
├── references/
│   ├── commands.md                      # 完整命令规格
│   ├── scopes.md                        # 飞书权限 scope 速查
│   ├── architecture.md                  # 本文件
│   ├── providers.md                     # 16 种 LLM provider 详解
│   ├── dimensions-default.yaml          # 10 维度 + 阈值配置
│   ├── prompts/
│   │   ├── structural-review.md
│   │   ├── historical-lesson.md
│   │   └── cross-doc-check.md
│   └── output-schemas/
│       └── review-result.schema.json
├── examples/
│   ├── sample-prd.md                    # 当前待审 PRD（demo）
│   ├── sample-historical/                # 3 份历史 PRD
│   ├── sample-bugs/bugs.json            # 6 条 Bug 记录
│   ├── sample-tech-spec.md              # 技术方案
│   ├── sample-test-cases.md             # 测试用例
│   ├── sample-meeting.json              # 评审会日程
│   └── mock-responses.json              # 离线 LLM mock 响应（仅 demo）
└── evals/
    └── evals.json                       # 触发/功能测试集（skill-creator 规范）
```

## 关键设计决策

### 1. 核心流程纯函数 `review_prd(opts) -> ReviewResult`

所有调用入口（CLI / 日历联动 / 审批 webhook / 未来 Claude Code agent）都拼 `ReviewOptions` 调这个函数。好处：
- CLI 改参数名不会影响日历联动
- 审查逻辑有单一入口，容易做单元测试
- 可嵌入到其他 Python 代码（作为 SDK）

### 2. Mock 数据隔离

`llm_client.py` 离线 mock 不再硬编码，改为从 `examples/mock-responses.json` 加载。`PRD_SENTRY_MOCK_FILE` 环境变量可指向自定义 mock 文件。真实 PRD 审查请设 LLM API Key。

### 3. 评论锚定

AI 返回 `anchor_text`（必须是 PRD 原文逐字摘录）→ `comment_anchor.py` 做 fuzzy match：
1. 先尝试子串匹配（精确率高）
2. 再 `difflib.SequenceMatcher.ratio()` 算相似度（阈值 0.4）
3. 匹配失败降级为全局评论，文本中引用原始锚点

这是把 AI 反馈嵌入协同文档的关键——比生成独立 Word 报告体验好 10 倍。

### 4. 16 种 LLM Provider 统一抽象

除 Anthropic 与 lark-ai 外，均走 OpenAI 兼容 Chat Completions 协议。`llm_client.PROVIDERS` 是预设表，新增 provider 只需加一行。切换一行配置即可换模型。

详见 `references/providers.md`。

### 5. 退出码规范

| Code | 含义 | 调用方动作 |
|---|---|---|
| 0 | pass | 放行 |
| 1 | 致命错误 | 报错退出 |
| 2 | 参数错误 | 提示用法 |
| 3 | blocked | 审批打回 / CI 失败 |
| 4 | 部分降级 | 人工复核 |

### 6. 所有写入默认 dry-run

`--execute` 标志才真实写入飞书。配合 `confidence_threshold=0.7` 阈值，避免 AI 噪声骚扰。
