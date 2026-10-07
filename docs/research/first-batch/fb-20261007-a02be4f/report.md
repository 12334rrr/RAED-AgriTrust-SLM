# 首批数据清洗报告 fb-20261007-a02be4f （全量）

- 生成时间：2026-10-07T16:19:02+00:00; seed=42; chunker=fb-sentence-v1
- 抽样总量：20000（AGRIS 10,000 计划 / Mxode 8,000 / 网页 1,500 / 基准QA 500）

## 分来源状态（互斥终态）

| 来源 | content_candidate | needs_review | rejected |
|---|---:|---:|---:|
| agris_ods | 2081 | 3112 | 4807 |
| benchmark_qa | 233 | 108 | 159 |
| crawled_html | 883 | 22 | 595 |
| mxode | 3376 | 0 | 4624 |

守恒校验：输入 20000 = 终态之和 20000 → 通过

## 汇总计数器

```json
{
 "sampled_total": 20000,
 "parse_ok": 20000,
 "emitted_chunks": 10304,
 "out_of_scope": 9962,
 "retained_records": 16650,
 "agriculture_candidate": 6573,
 "exact_or_norm_duplicate": 104,
 "too_short": 525,
 "title_only_stub": 2586,
 "placeholder": 54,
 "non_zh_en_language": 120,
 "empty_or_broken": 65,
 "needs_review": 11
}
```

## 正式用途放行（权利 × 质量 × 证据交集）

```json
{
 "formal_counts": {
  "formal_download": 2314,
  "formal_index": 0,
  "formal_train": 0,
  "formal_distill": 2081,
  "formal_redistribute": 0,
  "formal_external_teacher": 0
 },
 "blocked_axes": {
  "quality": 13427,
  "rights": 6340,
  "null": 233
 }
}
```

正式放行为 0 或很小不代表清洗失败：AGRIS 许可明确（CC-BY-4.0）但台账治理签认未完成；
Mxode/网页权利 unknown；基准QA按配置仅限开发与补充评测。

## 评测泄漏审查

```json
{
 "eval_items": 500,
 "unique_queries": 498,
 "hallucination_dims": {
  "safety": 100,
  "knowledge": 200,
  "factual": 100,
  "citation": 100
 },
 "pesticide_safety": 100,
 "letter_only_standard_answers": 0,
 "letter_answer_ids": [],
 "positive_in_support": 400,
 "positive_in_kb": 100,
 "positive_missing": 0,
 "missing_ids": [],
 "support_entries": 398,
 "support_missing_text": 0,
 "expert_verified_field": "not_present_by_design (pending expert review)",
 "facts_accuracy": "not_measured",
 "grounding_rate": "not_measured"
}
```

## 全量潜力量级预估（有边界，非验收值）

- Mxode：以本批 8,000 行的通过率 × 927,864 行总体估计（去重前潜力量）；
- AGRIS：以本批 10,000 条（按提供文件分层）通过率 × 4,349,040 估计；
- 网页：以 1,500 条通过率 × 唯一快照总数估计；
- 首批内去重率不能外推为全量全局去重率。