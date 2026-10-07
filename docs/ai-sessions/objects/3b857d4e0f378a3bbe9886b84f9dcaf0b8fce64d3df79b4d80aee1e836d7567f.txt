# 数据条数复查

检查时间：2026-10-07 14:59，Asia/Shanghai。结论：**数据数量和质量仍不满足课题验收要求。** 本次先观察到知识库正在重建，随后等到构建统计更新，再逐行计数和执行现有审计器；最终文件稳定，知识库行数与build_stats一致。

| 数据 | 文件或来源 | 当前实际条数 | 说明 |
|---|---|---:|---|
| 知识库候选 | data/kb/knowledge_base.jsonl | 138,073 | 目标≥1,000,000，候选数量差861,927；尚不能计为全部有效片段 |
| 统一问答池 | data/interim/official-qa-pool.jsonl | 24,325 | 原始基准归一化池，不等于通过蒸馏过滤的训练集 |
| 评测集 | data/eval/evaluation_set.jsonl | 500 | safety100、knowledge200、factual100、citation100 |
| 评测正例 | data/eval/eval_support.jsonl | 400 | 派生于评测题QA；不能混入正式独立检索评测的索引 |
| 教师改写题 | data/interim/generated-questions.jsonl | 100 | 基准衍生评测题，不等于合格蒸馏训练样本 |
| 教师小批测试 | data/interim/generated-test3.jsonl | 3 | 调试产物，不与前述100条直接累计验收 |
| 原始Mxode | data/raw/external/mxode-chinese-qa-afaf.parquet | 927,864 | 原始QA行数，不是有效知识片段数 |

这些数据存在派生、包含或重叠关系，不能相加作为项目总数据量。JSONL逐行解析均未发现非法JSON；这只证明可读取，不证明农业事实正确。

## 知识库构成与数量变化

| 来源 | 候选行 |
|---|---:|
| 爬取网页 | 25,753 |
| AgriEval开放问答 | 2,042 |
| LIVED | 193 |
| Mxode | 110,085 |
| 合计 | 138,073 |

前次审计为325,950条，此轮重建更改了垃圾过滤并重新执行去重，数量下降。不能继续把旧962,295或325,950作为当前文件条数；也不能据数量下降推断语义质量已经合格。

Mxode列映射错误仍存在：实际Parquet列是id/prompt/response，构建脚本仍回退到前两列。当前110,085条Mxode的“问题”是随机ID；20条原始row抽查全部确认“问=id，答=prompt”，真正response未成为回答。应先修正为prompt/response，再评价数据质量，而不是扩大垃圾正则来排除原本可用的原始行。

所有候选仍缺source_id、source_family、doc_id、source_hash、row_sha256及split。136个独立来源全部quarantine，逐用途授权放行数为0。因此目前可以证明按仓库要求正式合格的R1片段数为0；这不表示磁盘上没有农业资料。

## 评测与蒸馏是否达标

- 评测500行、标记safety100行在数量上达到门槛，但只有497个归一化不同问题，存在3条重复。
- 引用匹配已有改善：100条citation标准答案全部与当前positive_id文本相符，上次的100条引用漂移已修复。
- 冻结R4校验仍失败，第一条缺item_id；全部缺上下文、专家依据、来源族、split等契约字段。专家复核0条，带pesticide_case的安全题0条。
- 400条正例仍为评测QA文本；97个不同测试问题在知识库QA中也能匹配，正式检索评测仍有泄漏问题。
- 288条单字母标准答案未保留选项；需恢复题目完整语义。
- 教师改写100条没有正式三重过滤与专家校准证据，不能计作课题≥20,000条训练样本。当前能证明已满足R3要求的训练样本为0，接地率≥90%及真实Hit@5≥85%均未建立验收测量。

本次未修改构建代码、删除数据或调用外部API。先修字段映射、接入来源放行和独立评测，再按有效片段与合格训练样本统计达标情况。

## 证据与复查方式

逐行计数及时间、文件hash见 `2026-10-07-data-counts-recheck.json`；详细字段/授权/引用审计见 `2026-10-07-data-counts-recheck.audit.json`。

```powershell
python scripts/audit_data_readiness.py --out docs/research/新的审计文件名.json
```

数据仍可能由其他开发进程更新；本报告是上述检查时刻的完成快照。重建未完成时必须同时检查文件是否持续变化、build_stats是否晚于知识库以及条数是否一致，不把部分写入量当成最终输出。
