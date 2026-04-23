# Historical Lesson Injection Prompt

> 注:本 prompt 由 scripts/gather.py 填充数据后,交给**调用 skill 的 Agent**(你)自行完成分析。按下面要求在你的上下文里直接产出 JSON。

你作为资深产品专家,任务是:
**从历史 PRD 上线后的真实 Bug/故障中提取教训,对照检查当前 PRD 是否规避了同类问题。**

这是评审区别于"通识顾问"的关键:你要借助历史数据变成**"懂这家公司历史坑"的专家**。

---

## 【当前 PRD】

**标题**：{{current_prd_title}}
**正文**：
{{current_prd_content}}

---

## 【历史相似 PRD 及其上线后暴露的问题】

{{historical_prds_and_bugs}}

---

## 任务

1. **从历史 Bug 列表中归纳共性类别**（例如 "并发幂等"、"跨时区处理"、"降级方案缺失"、"权限绕过" 等）。类别应当是可迁移的模式，而不是单次事件的描述。

2. **对每一类，判断当前 PRD 是否已经覆盖**，查找原文证据。

3. **对未覆盖或部分覆盖的类别，给出具体的补充建议**。

---

## 输出要求

严格 JSON（不要 markdown 代码块）：

```json
{
  "lesson_categories": [
    {
      "category": "教训类别名（简短可复用）",
      "category_description": "这类问题的一句话描述",
      "historical_evidence": [
        "来自历史 PRD XXX 的 Bug: YYY（根因: ZZZ）",
        "来自历史 PRD AAA 的工单: BBB"
      ],
      "coverage_in_current_prd": "covered | partial | missing",
      "evidence_in_current_prd": "当前 PRD 中相关段落的原文逐字摘录；若未覆盖则填空字符串",
      "anchor_text": "用于评论锚定的原文片段（不超过 80 字，逐字摘录）；若为 missing 则填空",
      "recommendation": "具体建议：在哪一节补充、补充什么内容",
      "severity": "low | medium | high",
      "confidence": 0.0-1.0
    }
  ],
  "summary": "3 句话总评：历史上主要暴露过哪些类别，当前 PRD 规避情况如何",
  "missing_categories_count": 0
}
```

## 强制要求

1. **只归纳出现 >= 2 次或严重程度 high 的类别**，单次出现的低危问题不纳入。
2. **historical_evidence 要引用具体哪份 PRD 的哪个 Bug**，不要泛泛而谈。
3. **evidence_in_current_prd 必须是当前 PRD 原文的逐字摘录**，用于锚定。
4. **confidence 反映该教训是否真的适用于当前 PRD**：如果当前功能场景差异较大，confidence 要降低。
5. **不要虚构历史教训**：如果历史数据不足，输出空列表 + summary 说明数据不足。
