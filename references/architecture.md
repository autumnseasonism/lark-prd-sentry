# Architecture

## Agent-Native 数据流

```
┌──────────────────────────┐
│   Agent(Claude / Cursor) │  ← 调用方,自己是 LLM
└────────────┬─────────────┘
             │
             │ subprocess: python3 scripts/gather.py run --prd-url X
             ▼
┌──────────────────────────┐
│      gather.py (纯采集)   │
│   ├─ prd_fetcher         │
│   ├─ similar_prd_finder  │
│   └─ bug_fetcher         │
└────────────┬─────────────┘
             │ JSON: prd + historical + bugs + 3 prompts
             ▼
┌──────────────────────────┐
│  Agent 在自己上下文里分析 │  ← 关键:不再调外部 LLM
│  (读 prompts,输出 JSON)  │
└────────────┬─────────────┘
             │ findings.json / result.json / top-risks.json
             ▼
┌──────────────────────────┐
│      write.py (回写)      │
│   ├─ comments (锚定)     │
│   ├─ im-card             │
│   ├─ tasks               │
│   └─ render              │
└────────────┬─────────────┘
             │
             ▼
       飞书文档评论 / IM / 待办 / 报告
```

**关键**:中间的"分析"步**完全在 Agent 的上下文里完成**,skill 本身不调 LLM。

## 目录结构

```
lark-prd-sentry/
├── SKILL.md                             # Agent 调用入口
├── README.md
├── DEMO.md                              # 3 分钟演示
├── LICENSE                              # MIT
├── scripts/
│   ├── gather.py              ★        # 数据采集,不调 LLM
│   ├── write.py               ★        # 回写 dispatcher(4 子命令)
│   ├── render.py                       # markdown 渲染
│   ├── lark_cli.py                     # lark-cli subprocess 封装
│   ├── yaml_lite.py                    # PyYAML 优雅降级
│   ├── local_test.py                   # E2E 离线测试
│   ├── preflight.sh                    # 前置检查
│   ├── collectors/
│   │   ├── prd_fetcher.py              # 读 PRD 正文 + blocks
│   │   ├── similar_prd_finder.py       # 历史 PRD 检索
│   │   └── bug_fetcher.py              # Bug 多维表读取
│   └── writers/
│       ├── comment_anchor.py  ★        # 评论锚定核心算法
│       ├── im_card.py                  # 飞书交互卡片构建
│       └── task_dispatcher.py          # 待办分派
├── references/
│   ├── commands.md                     # 完整命令参数
│   ├── scopes.md                       # 飞书 scope 速查
│   ├── architecture.md                 # 本文件
│   ├── dimensions-default.yaml         # 10 维度 + 阈值
│   ├── prompts/                        # 3 个 prompt 模板
│   └── output-schemas/
├── evals/
│   ├── evals.json
│   └── trigger-evals.json
└── examples/
    ├── sample-prd.md
    ├── sample-historical/
    ├── sample-bugs/bugs.json
    ├── sample-tech-spec.md
    ├── sample-test-cases.md
    └── sample-meeting.json
```

## 关键设计决策

### 1. 零 LLM 内置 = Agent-Native

Agent 调用 skill 时,调用方本身就是强 LLM。让 skill 再调外部 LLM 会导致:
- 冗余 API Key 管理
- 冗余成本
- 分析过程对用户不透明

v2 删掉 LLM 客户端,脚本只做两件事:**采集** + **回写**。

### 2. `gather.py` 输出的 3 个 prompt 已填好数据

Agent 不需要自己拼 prompt —— `prompts.structural` / `prompts.historical` / `prompts.cross_doc` 已经是立即可用的完整 prompt。Agent 读取后按 prompt 里的 JSON schema 产出结果即可。

### 3. 评论锚定算法

AI 返回 `anchor_text`(要求 PRD 原文逐字摘录)→ `comment_anchor.py` 做 fuzzy match:
1. 先尝试子串匹配(精确率高)
2. 再 `difflib.SequenceMatcher.ratio()` 算相似度(阈值 0.4)
3. 匹配失败降级为全局评论,文本中引用原始锚点

把 AI 反馈嵌入协同文档的关键 —— 比生成独立 Word 报告体验好 10 倍。

### 4. write.py 统一 CLI

4 个子命令覆盖所有回写场景:`comments` / `im-card` / `tasks` / `render`。
路径支持 `-`(stdin),方便 agent 用 subprocess 串联。
默认 `dry_run`,`--execute` 才落地。

### 5. 退出码规范

**gather.py**:
- `0` 成功
- `1` 采集失败(GatherError)
- `2` 参数错误 / 文件不存在

**write.py**:
- `0` 成功(含 dry-run)
- `1` 写入失败
- `2` 参数错误

Agent 可以根据退出码决定后续动作。

### 6. 纯 stdlib 依赖

所有 Python 脚本只用 stdlib(json / urllib / argparse / pathlib / difflib 等),零 pip 依赖。单仓拷出可独立运行。YAML 解析优先用 PyYAML,无则降级到 `yaml_lite.py`。
