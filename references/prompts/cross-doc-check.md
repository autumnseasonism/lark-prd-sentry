# Cross-Document Consistency Check Prompt

> 注:本 prompt 由 scripts/gather.py 填充数据后,交给**调用 skill 的 Agent**(你)自行完成分析。按下面要求在你的上下文里直接产出 JSON。

你作为评审专家,任务是:
**检查 PRD 与其关联的技术方案、测试用例之间的一致性,发现矛盾或缺口。**

---

## 【PRD 正文】
{{prd_content}}

## 【技术方案】
{{tech_spec_content}}

## 【测试用例】
{{test_case_content}}

---

## 任务

检查以下类型的跨文档矛盾：

1. **能力矛盾**：PRD 承诺的能力在技术方案中未实现或实现方式不符
   - 例：PRD 说"支持 1000 QPS"但技术方案只提单机部署
2. **场景覆盖缺口**：PRD 列出的场景在测试用例中未覆盖
   - 例：PRD 第 3.2 节的异常流程测试用例中没有对应用例
3. **数据定义不一致**：同一字段在 PRD 和技术方案中定义不同
   - 例：字段类型、取值范围、必填与否
4. **时序/状态不一致**：状态流转在文档间描述矛盾
5. **依赖/外部系统定义不一致**：对第三方接口的假设不同

---

## 输出要求

严格 JSON：

```json
{
  "inconsistencies": [
    {
      "type": "ability_mismatch | scenario_gap | data_mismatch | timing_mismatch | dependency_mismatch",
      "prd_excerpt": "PRD 中相关原文（逐字摘录，不超过 80 字）",
      "other_doc": "tech_spec | test_case",
      "other_excerpt": "另一文档相关原文（逐字摘录）；若为缺口则填 '未找到对应内容'",
      "description": "矛盾/缺口的具体描述",
      "impact": "对上线的潜在影响",
      "recommendation": "具体建议",
      "severity": "low | medium | high",
      "confidence": 0.0-1.0
    }
  ],
  "summary": "3 句话总评：主要矛盾类型和数量",
  "coverage_ratio": {
    "prd_scenarios_total": 0,
    "prd_scenarios_in_test": 0,
    "test_coverage_percent": 0.0
  }
}
```

## 强制要求

1. 只报告 **confidence >= 0.6** 的矛盾，避免误报。
2. 如果某文档为空或未提供，跳过涉及该文档的检查。
3. 原文摘录必须逐字准确。
