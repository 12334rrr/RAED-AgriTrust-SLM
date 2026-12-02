# AGRIS 全部原件重放、DOI 分流及 PMC 第 21 波恢复

延续用户关于持续完成全部数据准备的可见要求和现有 active 目标。范围为本轮实际执行和证据摘要，未导出聊天完整历史。基线 `399717e`，原始数据看板实时登记的工作区修改保留。

- 复核 [FAO ODS 专门页](https://www.fao.org/agris/agris-ods)、[一般下载页](https://www.fao.org/agris/download)、[使用政策](https://agris.fao.org/use_policy/en)及[提供者字段说明](https://aims.fao.org/news/how-submit-data-agris-instructions-data-providers)。ODS 专门页和使用政策列 CC BY 4.0，一般下载页列 CC BY 3.0 IGO。按 ADR-0007 沿用逐 XML 包的明确版本、字段和用途，未授予新的外发或训练权限，全文另需核对。
- `scripts/replay_r1_agris_sources.py --inventory preparation-leakage-pmc-w016 --run-id agris-replay-20261203-01` 完成实跑。核对现有逐用途记录、冻结文本及 588 个原 XML 包。289,066 条全部检读，276,648 条进入本地研究索引语义待审，12,418 条隔离，重新打开 SQLite 与发现队列验证通过。隔离原因包括 11,247 次个体许可例外或不明、15 次摘要上下文不足、170 次拆分冲突、1,033 次条件冲突，同一行可有多原因。通过记录中继承 `en` 276,569 条、`zh` 79 条。独立核验 617 个输入、3 个输出绑定全部通过，原文、受控逐条台账和 DOI 保留本机。
- 实跑 `scripts/reconcile_agris_doi_discovery.py --replay agris-replay-20261203-01 --audit preparation-leakage-pmc-w016 --run-id agris-doi-preparation-leakage-pmc-w016`。103,042 个唯一 DOI 与冻结来源和 dev/test 隔离边界合并，266 个对应本地 PMC 待审候选，102,776 个列入公开全文元数据发现清单。当前冻结观察中无此输入集合的评测交集，报告的 DOI 路由和清单全量重载通过。没有查询外部题录或获取新关联全文。
- PMC 第 21 波一度因原 80 GiB 磁盘保护线等待。本机以历史恢复脚本无损压缩第 1–20 波冻结索引的 232 个分片，保留字节数、原始校验和、权限与修改时间，实际释放 3,405,475,840 字节，操作后记录空余 87,561,375,744 字节。工作日志 `data/interim/resume-preparation-20261202-01/_storage-pmc-dec03.log`。第 21 波从等待恢复采集，00:24 核查已有 253 个元数据对象，工作进程 3784 存活。
- 统一入口已加载两条 AGRIS 分支，进程 75074 实际识别两个发布结果。R3 进程 55637 保持运行，00:23 检查已有 2,143 条模型支持。实际重跑 `scripts/publish_unified_candidate_data.py verify --snapshot unified-candidates-37192f63d00df7dced60`，全量加载 R1 660、R2 861、R3 1,981、R4 545（含 143 道历史农药候选），2,637 个来源族，规范化问题及来源族跨拆分冲突均为零。R1 AGRIS 本地检查数量与四类已发布候选各自有明确范围，未混计。无新增 DeepSeek 费用。

`NO_PROXY=localhost,127.0.0.1,::1 no_proxy=localhost,127.0.0.1,::1 PYTHONNOUSERSITE=1 PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests` 最新通过 1,090 项。后续仍需逐篇找到并核对可获授权的全文，同时推进已在运行的模型复核、拆分和发布。正式数据验收仍在进行。
