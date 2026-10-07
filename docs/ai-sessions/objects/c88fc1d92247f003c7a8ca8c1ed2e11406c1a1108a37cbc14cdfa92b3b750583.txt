# 会话记录：2026-10-07 首批 20,000 条实际处理（run_id: fb-20261007-a02be4f）

## 用户可见需求（原话）

> 用户提交《现有农业数据首批清洗 规范化及可用量测量提示词》全文，要求"进行实现"："不能只给方案或示例命令……最终用实测数据回答可用数量"。

## 执行摘要

- 代码：scripts/process_first_batch.py（inventory/sample/process/report 四阶段 CLI，--dry-run/--limit/--resume）+ scripts/fb_lib.py + tests/test_first_batch_rules.py（14 项规则回归测试全过）。
- run_id=fb-20261007-a02be4f（Git SHA a02be4f）；seed=42；产物 data/quarantine/first-batch/fb-20261007-a02be4f/（COMPLETED 已写）。
- 校准 500 → 修复 4 类规则问题（web source_url/fetched_at 必填、AGRIS 纯题录单独标记、多语种转 needs_review、强领域词单命中即可判域内）→ 全量 20,000 处理 5m23s，守恒校验 20,000=终态之和 通过。

## 实测结果

| 来源 | n | content_candidate | needs_review | rejected | chunks |
|---|---:|---:|---:|---:|---:|
| AGRIS | 10,000 | 2,081 (20.8%) | 3,112（title_only 2,586/非中英 120/…） | 4,807 | 4,200 |
| Mxode | 8,000 | 3,376 (42.2%) | 0 | 4,624 | 3,378 |
| 网页 | 1,500 | 883 (58.9%) | 22 | 595 | 2,485 |
| 基准QA | 500 | 233 (46.6%) | 108 | 159 | 241 |
| 合计 | 20,000 | **6,573** | 3,242 | 10,185 | 10,304 |

- 正式放行（权利×质量×证据交集）：download 2,314 / distill 2,081 / index 0 / train 0 / redistribute 0 / external_teacher 0；blocked：quality 13,427、rights 6,340。
- 评测审计：500 题（498 唯一）、4 维、农药安全 100、字母答案 0、positive_id 500/500 可解析（support 400 + KB 100）、专家依据 pending；facts_accuracy/grounding_rate = not_measured。
- 修复记录：Mxode 列错位（旧"64万乱码"主因是"问=id、答=prompt"解析事故）；占位符正则两版误杀（英文长词/Covid-19/调查编号）；KB 重建后 ID 漂移导致评测-索引失配（确立 KB→eval→index 顺序）；多 GB 文件流式读取。

## 全量潜力量级（有边界外推，非验收值）

- AGRIS：20.8% × 4,349,040 ≈ 90 万候选记录（≈180 万 chunk，去重前）
- Mxode：42.2% × 927,864 ≈ 39 万候选
- 网页：58.9% × 8,203 ≈ 4,832
- 合计潜在 ≈ 135 万候选记录 / ≈220 万 chunk（去重前）；首批内重复率 0.5% 不能外推全局

## 下一步

1. 人工治理签认 AGRIS index/train/redistribute 放行（ 许可 CC-BY-4.0 已核验）→ formal_index 即可解锁 ~42 万/批比例
2. needs_review 3,242 条复核包（title_only 2,586 优先决定弃留）
3. 门禁开启后教师三重过滤蒸馏
