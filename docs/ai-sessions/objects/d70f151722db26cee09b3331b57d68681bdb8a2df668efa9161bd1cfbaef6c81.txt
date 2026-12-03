# PMC 第 17–24 波审计与采集中断续跑

## 请求和工作范围

继续用户的统一全量数据准备目标与持续运行要求。基线 `57a089b`。接续原件、许可、拆分、去重、模型复核及可加载发布。本记录包含可见工作摘要和本机验证结果。

## 执行证据

- 统一入口自动完成 `preparation-leakage-pmc-w024` 及其源清单。全局拆分审计覆盖 1,317,264 个观测，标记 1,397 个跨拆分冲突和 2,087 个保留来源族冲突。R1 源清单去重后留下 908,839 条待质量复核候选，较前一次增加 71,592 条。按数量距百万至少还差 91,161 条。报告见 `data/processed/r1-source-inventory/preparation-leakage-pmc-w024/report.json`。第 17–24 波通过原文及许可准入的 70,925 条进入该波段的订阅模型审核队列。实查已有 49 条模型支持及 119 条隔离，仍在工作。
- 普通 PMC 第 25 波和 AGRIS 第 3 批同时受原有的 80 GiB 空间保护暂停。以原有 `ditto --hfsCompression --noclone` 方式压缩冻结产物，包括 16 个送审索引分片及 90 个候选历史文件。确保 SHA-256、字节数、原始修改时间、文件权限和属主一致后，以原路径替换。实测共节省 7,475,978,240 字节，重载核对旧送审索引的 1,011,524 个成员。过程及用量见 `data/interim/resume-preparation-20261202-01/_storage-{expert-index,frozen-text,frozen-batch}-dec03.log`。磁盘门槛沿用原值。
- 原普通 PMC 进程 3784 从第 25 波恢复，实查已有 111 份通过校验的元数据。AGRIS 首次运行因磁盘保护终止 87 个元数据与 18 个全文对象，另有 5 个 HTTP 416 终止。保留原有尝试和回执后，新增独立重试批次 `agris-pmc-series-20261203-01-w003-r001`。新旧 `_members.json` 逐字节一致，旧回执与原版本表的三项绑定均通过。新工作进程 83120 已实际收到及核验 45 份元数据，另有 6 份未通过且 69 份待取。重试批次的已发布结果纳入原统一拆分和恢复流程。
- 统一监督入口换为进程 83121，原普通 PMC 采集和 R3 工作继续运行。新监督入口从持有实际运行锁的进程取得等待原因，忽略旧锁周期的状态，只汇总当前池的计数及磁盘门槛等字段。两条下载均已走出磁盘等待。
- 实跑 `scripts/publish_unified_candidate_data.py verify --snapshot unified-candidates-d5f7c495c91ee4edb026`。实测加载 1,411 条 R1、861 条 R2、2,728 条 R3 和 545 道 R4 候选，其中 143 道为历史农药题。3,515 个来源族。精确问题和来源族跨拆分冲突均为零。正式资格仍待验证。无新增 DeepSeek 费用。

## 回归与续跑

全量单元测试 1,097 项通过。命令为 `NO_PROXY=localhost,127.0.0.1,::1 no_proxy=localhost,127.0.0.1,::1 PYTHONNOUSERSITE=1 PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests`。日志为 `data/interim/resume-preparation-20261202-01/_tests-live-wait-status.log`。统一状态见 `data/interim/data-preparation-pipeline-20261118-03/_supervisor-status.json`。后续从第 25 波普通 PMC 和第 3 批 AGRIS 接续，语义及全项目数据资格仍在处理。
