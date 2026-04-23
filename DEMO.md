# PRD Sentry · 3 分钟 Demo 脚本

> **目标**:向评委展示 Agent-Native 审查流程 + 「历史教训注入」+「评论锚定」三大差异化能力。

## 准备

```bash
cd lark-prd-sentry
bash scripts/preflight.sh
```

---

## 🎬 Act 1 · 场景铺垫(30 秒)

> "假设我是产品经理小明,刚写完《积分商城退款功能 PRD v1》,下周二要开评审会。传统流程是 PM 自己检查一遍、发群里、大家开会再发现问题。"
>
> "但我们公司在飞书里有 3 份历史退款相关 PRD,上线后一共暴露过 6 个线上问题 —— 这些教训,人工评审基本不会记住。Agent + PRD Sentry 能做到。"

展示三份预置数据:
- `examples/sample-prd.md` ← 当前待审 PRD
- `examples/sample-historical/` ← 3 份历史 PRD
- `examples/sample-bugs/bugs.json` ← 6 条对应 Bug 记录

---

## 🎬 Act 2 · Agent 采集数据(30 秒)

```bash
python3 scripts/gather.py demo
```

现场讲解输出结构:

```json
{
  "prd": { "title": "积分商城退款功能 PRD v1", "blocks": [...27 个 block],
           "content": "..." },
  "historical_prds": [ 3 份相似 PRD ],
  "bugs_by_prd": { "会员退款-v2": [3条], "订单取消退款-v1.5": [2条], "商家后台退款-v3": [1条] },
  "tech_spec": {...},
  "test_case": {...},
  "dimensions": [ 10 个维度定义 ],
  "prompts": {
    "structural": "...带 schema 的结构化审查 prompt...",
    "historical": "...历史教训对照 prompt...",
    "cross_doc":  "...跨文档一致性 prompt..."
  },
  "_agent_guide": "...给 Agent 的 3 步指南..."
}
```

**关键讲解**:`prompts` 是**填好数据的 3 个 prompt**,Agent 直接读它们就能做分析 —— 不需要再调外部 LLM。

---

## 🎬 Act 3 · Agent 自己分析(1 分钟)

> "接下来这一步 —— Agent(Claude Code / Cursor / ChatGPT Plus 的 Agent 模式)读取上面那个 JSON,在自己的上下文里完成分析。"

展示 Agent 会产出类似这样的 `ReviewResult`(你可以现场手动构造一份示例 JSON 演示):

```json
{
  "structural": {
    "overall_score": 56,
    "severe_missing_count": 3,
    "dimensions": [
      {
        "id": "data_and_tracking",
        "status": "missing",
        "findings": [{
          "issue": "PRD 中完全未提及埋点和数据采集需求",
          "anchor_text": "",
          "confidence": 0.95, "severity": "high"
        }]
      },
      ...
    ]
  },
  "historical": {
    "lesson_categories": [
      {
        "category": "跨时区时间戳处理",
        "historical_evidence": [
          "《会员退款 v2》上线后 P1 故障:东八区用户跨日边界触发提前过期(Bug-2024-0312)"
        ],
        "coverage_in_current_prd": "missing",
        "anchor_text": "系统需在 24 小时内完成审核",
        "severity": "high", "confidence": 0.9
      }
    ]
  },
  "overall": { "verdict": "blocked", "top_risks": [...] }
}
```

**停在这里指着「跨时区时间戳处理」说**:
> "这是杀手锏 —— Agent 从历史 Bug 数据里真的提炼出了教训,不是通用风险。外部 AI 做不到这一步,因为它读不到你们公司的 Bug 库。"

---

## 🎬 Act 4 · Agent 回写飞书(1 分钟)

Agent 保存 `prd.json` / `findings.json` / `result.json` 后,调用 CLI:

```bash
# 评论精准挂到 PRD 原文段落(matched=9/10)
python3 scripts/write.py comments --prd prd.json --findings findings.json

# 推 IM 卡片给评审群
python3 scripts/write.py im-card --prd prd.json --result result.json \
  --receive-id oc_prd_review_group

# 3 条高风险转飞书待办
python3 scripts/write.py tasks --risks top-risks.json --prd-url offline://sample

# 生成 markdown 报告
python3 scripts/write.py render --result result.json --out out/report.md
```

默认 `dry_run`,展示预览效果。现场打开 `out/report.md`:

```markdown
# PRD 评审哨兵报告
- 文档:积分商城退款功能 PRD v1
- 结论:🛑 BLOCKED
- 建议:严重缺失 3 项 / 历史教训未覆盖 2 项 / 跨文档高风险 1 处

## 一、结构化审查(56/100)
| 维度 | 状态 | 得分 | 主要问题 |
| 数据与埋点 | ❌ missing | 20 | PRD 完全未提及埋点 |
...
```

---

## 🎬 Act 5 · 回应评委质疑(30 秒)

### ❓ "为什么非飞书 CLI 不可?"

> "能力 1(历史教训)依赖读**你们公司**的历史 PRD 和 Bug 库 —— 这些全在飞书知识库和多维表里。评论要精准挂到**飞书文档**的原文 block。参会人推送要走**飞书 IM**。待办分派到**飞书任务**。这 5 个飞书 API 的编排闭环,换任何其他平台都做不出。"

### ❓ "为什么不像传统 AI 工具那样内置 LLM?"

> "因为**调用者本身就是 Agent**(Claude Code 等),它就是个强 LLM。我们脚本再调一次外部 LLM 就是冗余 —— 额外 API Key / 额外费用 / 额外延迟 / 分析过程用户看不见。Agent-native 架构下,分析在 Agent 自己的对话里做,PM 看得到、可追问、可调整。"

### ❓ "AI 会不会瞎给反馈?"

> "三层防噪:
> 1. Agent 按 prompt 强制输出 confidence,只有 ≥ 0.7 才回写
> 2. 每个问题必须给出 PRD 原文逐字摘录,Agent 瞎编就锚不上
> 3. 所有写入默认 dry-run,用户预览后才 --execute"

---

**End**:现场按需追问具体模块实现细节。

---

## 🔗 附录 · Agent 如何实现「评审会联动」

v2 移除了 `pre_review.py`,因为它的编排逻辑本来就该由 Agent 负责。
下面是 Agent 拿 `examples/sample-meeting.json`(或真实日程)做联动的典型流程:

```bash
# 1. 读日程(真实场景用 lark-cli calendar events get,demo 场景直接读 JSON)
cat examples/sample-meeting.json | jq '.description'
# → 里面有 "PRD 链接: offline://examples/sample-prd.md
#         技术方案: offline://examples/sample-tech-spec.md
#         测试用例: offline://examples/sample-test-cases.md"

# 2. Agent 解析出 3 个链接,调 gather.py
python3 scripts/gather.py run \
  --prd-url   offline://examples/sample-prd.md \
  --tech-spec offline://examples/sample-tech-spec.md \
  --test-case offline://examples/sample-test-cases.md \
  --examples-dir examples/sample-historical \
  --bugs-file    examples/sample-bugs/bugs.json \
  --offline > bundle.json

# 3. Agent 自己读 bundle.json 做分析,产出 result.json

# 4. 推 IM 卡片给参会群(sample-meeting.json 里的 chat_id)
python3 scripts/write.py im-card --prd prd.json --result result.json \
  --receive-id oc_prd_review_group

# 5. 高风险转待办(assignee 从参会人里派生)
python3 scripts/write.py tasks --risks top-risks.json \
  --prd-url offline://examples/sample-prd.md
```

时间触发(会前 N 小时自动跑)由 Agent 所在的 host(cron / Airflow / IDE agent 的 schedule 能力)负责,不再是 skill 的职责。
