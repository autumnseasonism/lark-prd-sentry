# PRD Sentry · 3 分钟 Demo 脚本

> 目标：向评委展示「历史教训注入」+「评论锚定」+「评审会联动」三大差异化能力。

## 准备

```bash
cd lark-prd-sentry
bash scripts/preflight.sh
# 如有 Claude API key：export ANTHROPIC_API_KEY=sk-ant-...
# 无 key 也可跑 offline mock 演示
```

---

## 🎬 Act 1 · 场景铺垫（30 秒）

> "假设我是产品经理小明，刚写完《积分商城退款功能 PRD v1》，下周二要开评审会。传统流程是我自己检查一遍、发群里、大家去看，会上发现问题再返工。"
>
> "但我们公司在飞书里有 3 份历史退款相关 PRD，上线后一共暴露过 6 个线上问题——这些教训，人工评审基本不会记住。PRD Sentry 能做到。"

展示三份文件：
- `examples/sample-prd.md` ← 当前待审 PRD
- `examples/sample-historical/` ← 3 份历史 PRD
- `examples/sample-bugs/bugs.json` ← 6 条对应 Bug 记录

---

## 🎬 Act 2 · 一条命令启动预检（1 分钟）

```bash
PRD_SENTRY_OFFLINE=1 python3 scripts/pre_review.py \
  --offline-meeting examples/sample-meeting.json
```

边演示边讲解输出：

```
📅 会议：积分商城退款功能 PRD 评审会
   开始：2026-04-23T14:00:00+08:00
   参会人：5 人
   PRD: offline://examples/sample-prd.md

[1/6] 读取 PRD: 27 blocks                    ← 按段落切成 block，为评论锚定做准备
[2/6] 结构化审查（10 维度）... score=56       ← 3 个维度严重缺失
[3/6] 检索历史相似 PRD... 3 份
[4/6] 读取关联 Bug... 6 条
      调用 LLM 做教训归纳与对照...            ← ★ 差异化护城河
      未覆盖类别数: 2
[5/6] 跨文档一致性校验... 2 处矛盾
[6/6] 后续动作（dry_run=True）
      评论锚定: 10 条 (matched=9)            ← ★ 9 条精准挂到原文段落
      待办创建: 3 条
      IM 推送: ok=True
```

**停在这里指着 matched=9 说**：
> "注意这个 9。我们不是生成一份 Word 报告扔给 PM，而是把每条 AI 反馈**精准挂到 PRD 原文对应段落**——PM 打开 PRD 就看到评论浮在问题句子上方。"

---

## 🎬 Act 3 · 看输出报告（1 分钟）

```bash
cat out/review-积分商城退款功能_PRD_v1.md | head -80
```

**亮点三连讲**：

### 1️⃣ 结构化审查表 — 一眼看哪些维度出了问题
```
| 数据与埋点 | ❌ missing | 20 | PRD 中完全未提及埋点和数据采集需求 |
| 回滚与降级 | ❌ missing | 25 | 未提及灰度发布和回滚方案 |
| 性能与容量 | ❌ missing | 30 | 无并发与性能指标说明 |
```

### 2️⃣ 历史教训注入 — 这是杀手锏
```
### ❌ 跨时区时间戳处理
- 历史依据：《会员退款 v2》上线后 P1 故障：东八区用户跨日边界触发提前过期（Bug-2024-0312）
- 当前 PRD 覆盖：missing
- 💡 建议：所有时间判断使用 UTC 存储...
```

> "这不是 AI 拍脑袋想的风险点，是**真实的历史事故**。PRD Sentry 自动从 Bug 表读到这条教训，发现当前 PRD 没覆盖，给出具体建议——这是外部 AI 工具做不到的。"

### 3️⃣ TOP 风险转待办
```
1. 🔴 PRD 中完全未提及埋点和数据采集需求 → @data_pm due=1d
2. 🔴 退款状态「审核中」无超时出口路径   → @tech_lead due=1d
3. 🔴 [历史教训未覆盖] 跨时区时间戳处理   → @pm due=1d
```

---

## 🎬 Act 4 · 回应评委质疑（30 秒）

### ❓ "为什么非飞书 CLI 不可？套壳 GPT 不行吗？"

> "能力 1（历史教训注入）依赖读**你们公司**的历史 PRD 和 Bug 数据——这些全在飞书知识库和多维表里。评论要精准挂到**飞书文档**的原文 block。参会人推送要走**飞书 IM**。待办分派到**飞书任务**。审批卡点走**飞书审批流**。这 5 个 API 的编排闭环，换任何其他平台都做不出。"

### ❓ "AI 会不会瞎给反馈？"

> "三层防噪：
> 1. Prompt 要求输出 confidence，只有 ≥0.7 才自动评论
> 2. 每个问题必须给出 PRD 原文逐字摘录，AI 瞎编就锚不上
> 3. 所有写入默认 dry-run，PM 预览后才执行"

### ❓ "能落地推广吗？"

> "完全基于 lark-cli 现有能力、0 新底层需求、纯 Python stdlib。
> 一份配置文件适配不同公司 PRD 模板。
> 单份 PRD 审查约 10 秒，成本约 0.1 元 LLM 费用，
> 换避免一次 P2 故障，ROI 至少百倍。"

---

## 附：数据流图

```
日程触发 ──┐
PM 手动 ───┼─▶ 读 PRD (docx)      ───▶ 结构化审查 ──┐
审批回调 ──┘    搜历史 PRD (wiki)   ──▶ 历史对照 ────┼──▶ 评论锚定 (docx comment)
                读 Bug 表 (base)    ──▶ 跨文档校验 ─┘    IM 推送 (im card)
                读技术方案 / 测试用例                    待办分派 (task)
                                                        审批打回 (approval)
```

---

**End**：现场按需追问具体模块实现细节。
