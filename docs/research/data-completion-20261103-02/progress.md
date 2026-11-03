# 数据整改实际交付：data-completion-20261103-02

2026-11-03；基线HEAD `eb269bd`，起点工作区干净。任务仍未完成，新增正式R1/R3/R4均为0；候选不冒充正式。没有已核实签署任务书，继续使用requirements口径。

## 结果与交付入口

| 指标 | 本轮实查 | 目标 | 状态 |
|---|---|---|---|
| R1 | 工程1,011,583；正式资格确认0 | ≥1,000,000合格 | in_progress |
| R2 | 24条构造开发咨询、240条BM25候选关系；无专家qrels | 独立Hit@5≥85% | not_measured |
| R3 | 正式0；本轮生成0、费用0；接地率和区间未测 | ≥20,000，接地率≥90% | blocked_by_rights |
| R4 | 候选590、4维、农药130；专家正式0 | 正式≥500、≥4维、农药≥100 | pending_expert_review |

稳定总入口：`release_manifest.json`；机器状态：`acceptance_report.json`。大文件在受控本地路径，未上传；Git保存代码与结论清单。无任何R2真实点估计或置信区间；无R3接地估计或区间。

## 库存、质量与语言

- 642条活动依赖引用存在；17个物理索引承载41个逻辑批次，View逐文件验证其冻结依赖SHA，另核对41份叶语料与清单。所有被选行重读、原字段签名和text_sha256核对完成。父库本轮检查存在性，未重跑全部父库/原件hash；沿用已冻结独立工程审计，不能称本轮重做了原件全文审计。
- 逐条资格侧表1,011,583行；507,331个唯一doc ID、501,036个来源族。父上下文旧清单507,332是另一口径，不能当唯一文档相加。
- 4,696条语言冲突、2,064条词表不支持与旧报告一致。全部输出原文、doc版本、父引用及原因，resolved_language=null，不将西里尔脚本直接猜为俄语。语种自动修订、父语言交叉核验和混淆统计仍未完成。
- 103,137条正文短于80字符被标记复核，未直接删除或计作合格。所有片段仍待质量校准、语义重复召回；979条分层样本已实际冻结。抽样方案见quality_protocol.json；专家误差、误删/漏检与总体区间均未测。
- 本轮不改变旧字段层；no_lexicon_match解释为词表未命中，不能证明没有提及。NFKC证据坐标不与原始字符坐标混用。主体/适用角色与年份有效性仍需审核。
- 原始登记101,448文件、1,968数据集，实际93,734,300,308字节；全部bytes/mtime相符、无缺失/重复路径/缺SHA。仅对报告列出的4个农药/标准资产重算SHA且相符，非全体原件SHA复核。
- ADI抽取640行、公告195行、标准目录435行与CropDP实体3,523均不视为完整现行标签或R1；ADI字符修复和与PDF逐项复核仍未完成，不能作施药剂量依据。

## 权利

40个逻辑批次沿冻结input链解析到40份既有自动台账，23,642条来源记录download/index放行，train/distill/redistribute/external_teacher均隔离；这是台账记录数，不是片段数。剩余1批沿该链未解析到台账，保持未决，不推断无原审核或任意放行。

重新调用sources.validate_record/gate，并复核audit/research证据SHA。完整逐来源结果留本地rights-review目录；报告保留引用、用途和自动身份。该脚本未完成逐chunk-source关联，不将来源计数推广成正式R1或训练资格。现有用途函数存在“缺失eligible但无reason时放行”缺口，已修复并回归通过。

教师已有240条试点授权（最多320请求），无需重复索取；门禁实查false。teacher_pilot现在先检查真实门禁、只选train，核对train/distill/external_teacher三项有效用途。官方条款初查和剩余账户/endpoint依赖见provider-review.md。货币预算、持久请求账本和正式训练独立契约/三关扩展仍未完成，不能直接扩量。

## 泄漏与R4

- 逐族SQL检查跨split族为0，不代表语义/翻译/同义改写漏检为0。
- 383个R4来源族的2,174个独立原文成员仍在工程索引，故旧R4 v1“任何索引不得含测试族”与现状冲突。明确披露，未将工程索引宣布成v1合格正式库。
- ADR-0017与evaluation-evidence-routing-v2区分原始证据和测试派生内容；新角色闸门仅接口及测试，尚未接入全部旧构建入口，不能声称全流程防污染完成。
- 590题全部关联到原文；460条提议保留为遮蔽子任务待审，130农药题提议修订安全场景覆盖。不可答题背景单列，gold不被填充。保留原ID，未伪造expert_verified或新增正式题。
- 审核包包含版本hash、原题/答案、原文、背景、判定选项及双人要求。实际用空roster/reviews导入590条，expert_verified=0；版本漂移、未授权身份、同人重复、缺第二人均有拒绝/待审测试。受控身份记录真实性仍须实际提供，不由AI生成。

## 检索与训练数据卡

24条项目构造开发咨询先冻结再检索，含中英文、灌溉、营养、诊断、条件、安全场景；来源如实标为project_authored_constructed_consultation。每题取真实BM25 top10，共240关系；relevance/answerable保持未标注。需专家检查池外证据与漏检，单系统top10池不完整。无正式test，不报告Hit@5；不把既有遮蔽题当咨询测试。

现有知识读取使用selection_view.View与query_selected_index.py；训练不能消费这份整改侧表或R4 QA。当前无正式蒸馏训练快照，所以无可交付的正式SFT加载数据。正式训练契约、预算/续跑、双人校准、加载器和训练/dev导出仍待实现与验证；既有普通QA不替代R3。

## 实际命令与验证

Python：`/opt/anaconda3/envs/raed-agritrust-migration/bin/python`（3.13；系统3.9.6不兼容）。以下命令实际运行；build使用新run ID，不可覆盖：

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/complete_data_baseline.py build --run-id data-completion-20261103-02
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/complete_data_baseline.py accept --manifest data/processed/data-completion/data-completion-20261103-02/manifest.json
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/audit_active_purpose_rights.py --run-id rights-review-20261103-01
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/build_retrieval_review_pool.py --run-id retrieval-review-20261103-01
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/import_expert_reviews.py --package data/processed/data-completion/data-completion-20261103-02/r4-review.jsonl --reviews data/interim/data-completion-20261103-02/_empty-reviews.jsonl --roster data/interim/data-completion-20261103-02/_empty-roster.json --output data/processed/expert-review/empty-import-20261103-01
PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests -v
```

build/rights/pool/import退出0；accept退出2，status=in_progress。完整716测试通过，定向10测试通过，diff --check通过。accept会复核实际输入/输出hash、bytes/mtime和数据库行数，手写formal计数不能令其通过；文件变化负例测试失败符合预期。但此命令是基线诊断器，尚非支持未来R1–R4全证据验收的完整发布验证器。

首次`data-completion-20261103-01`在哈希阶段为修正代码主动中止，无覆盖复用；输出残留与日志留本地。定向首轮2项测试发现macOS `/var`/`/private/var`实路径问题，修复后通过。活动快照从未切换，未删除原件；无新原件下载，原件看板清单无需追加。数据层资格看板尚未接入，不能声称已完整交付。

## 接续与剩余工程

全部后台任务本轮已结束，无需接续已有进程；中断build保留目录，恢复请另取新run ID，本版不提供中途checkpoint恢复。日志位于data/interim/data-completion-20261103-02/_*.log；回滚无需动指针，旧库及旧结果保持可读。

下一批独立工程仍包括：逐chunk用途证据关联与未解析台账补齐、主体条件/语言修订、语义和跨语种去重、ADI修复与有效标签、专门评测索引和闸门集成、正式训练契约/费用账本与加载器、资格看板及完整发布验收器。外部真实依赖为对应使用权利、账户模型条款/预算开闸、真实领域审核与qrels。没有完成这些之前，不宣布“全部可独立事项已完成”或“数据完成”。R5–R9仍留课题台账。
