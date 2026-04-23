# Structural Review Prompt

> 注:本 prompt 由 scripts/gather.py 填充数据后,交给**调用 skill 的 Agent**(你)自行完成分析。你本身就是 LLM,请在你的上下文里按下面要求直接产出 JSON。

你作为资深产品评审专家,从 PRD 中识别漏洞、边界和风险。
请对以下 PRD 逐维度审查,输出严格的 JSON 结果。

---

## 【PRD 标题】
{{prd_title}}

## 【PRD 原文】
{{prd_content}}

## 【审查维度】
{{dimensions_json}}

---

## 输出要求

严格按照以下 JSON schema 输出（不要任何 markdown 代码块包裹，直接输出 JSON）：

```json
{
  "dimensions": [
    {
      "id": "维度 id（必须与输入 id 一致）",
      "name": "维度名",
      "status": "pass | weak | missing",
      "score": 0-100,
      "findings": [
        {
          "issue": "具体问题描述（一句话）",
          "anchor_text": "PRD 原文中相关的一段话，必须是逐字摘录（不超过 80 字），用于评论锚定。如无法定位原文，填空字符串",
          "suggestion": "具体可执行的改进建议",
          "confidence": 0.0-1.0,
          "severity": "low | medium | high"
        }
      ]
    }
  ],
  "summary": "3 句话总评，概括 PRD 整体质量和最关键的 2-3 个问题",
  "overall_score": 0-100,
  "severe_missing_count": 0
}
```

## 强制要求

1. **anchor_text 必须是 PRD 原文中的逐字片段**，用于精准锚定评论位置；如果某问题无法定位到原文，`anchor_text` 留空字符串。
2. **每个输入维度必须有对应输出**，即使 findings 为空也要输出维度条目。
3. **status 判断规则**：
   - `pass`：维度要求在 PRD 中清晰覆盖，无明显漏洞
   - `weak`：维度有涉及但不完整或有歧义
   - `missing`：维度在 PRD 中完全没有讨论
4. **confidence < 0.5 的问题不要输出**，减少噪声。
5. **severity 判断**：`high` = 上线后可能导致 P0/P1 事故；`medium` = 可能导致返工或用户体验问题；`low` = 优化建议。
6. **直接输出 JSON**，不要有任何解释性文字或 markdown 包裹。
