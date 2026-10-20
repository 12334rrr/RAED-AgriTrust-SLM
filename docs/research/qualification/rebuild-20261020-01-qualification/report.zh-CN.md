# 候选数据资格审核报告（rebuild-20261020-01-qualification）

审核截至：2026-10-09（Asia/Shanghai）。基线：`rebuild-20261020-01-full`（dataset_manifest sha256 a9f57fe615382607…，本轮已内联复核 19 个文件，其余按审计哈希绑定）。

## 权利研究

- 覆盖来源 138 个；其中完成自动查证 138 个，未能访问 10 个，缺研究记录 0 个。
- 判定为 yes 的用途数：{"download": 90, "index": 45, "train": 27, "distill": 27, "redistribute": 31, "external_teacher": 20}。全部为**机器研究结论**，逐来源待人工确认；未确认前 status 保持 rights_review，六项用途全部不放行。
- 数据集映射补齐：Mxode 新增候选来源，映射后 Mxode -> disc-mxode-chinese-qa-afaf。

## 记录映射与资格重算

- recmap 覆盖 1,103,392 条；无 source_id 0 条；歧义 0 条。
- 资格 sidecar 重算 1,103,392 行，与基线结论不同 937,830 行，任一用途 eligible 0 行（预期为 0：权利研究未获人工确认，质量与证据门禁仍要求真实专家）。

## 专家审核包

- 队列行数：{"pesticide_safety": 100, "qa_fact_evidence": 200, "quality_recheck": 100, "quality_strata": 625, "r4_dimensions": 500}；roster 为空，导入器拒收一切结果直至真实名单建立。
- 1,076 条基线分层待审包已重 keyed 到新包结构；R4 500 题全部进入维度标注队列。

## 正式出口

- 全部 formal 文件 0 行；loader 预期阻断已实测（空语料/空评测集按原 guard 失败）。
- 本轮不产生 R1/R2/R3/R4 达标；readiness 见 readiness-report.md。

## 限制

- 机器权利研究≠法律意见≠人工批准；条款冲突、NC 范围、第三方全文边界逐条记录在 ledger research_open_questions。
- 资格 sidecar 只重算权利派生原因码；quality/evidence/benchmark/three-filters 原样保留。
- 未测量指标保持 not_measured：接地率、事实准确率、专家一致率、近重复全局召回、R2 检索指标。
