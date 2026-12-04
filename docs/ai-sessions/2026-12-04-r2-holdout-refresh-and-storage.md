# R2 留出来源接续、真实盲审与采集空间恢复

## 用户任务与依据

继续用户设为活跃的全量数据准备目标。基线 `90e44c8`。本轮优先补 R2 缺证、继续交付可加载的统一包，并从冻结历史产物释放磁盘空间。记录范围限于可见任务及实际操作证据，原文和逐条模型回执留在本机。

## 数据与运行证据

- 以上一版冻结缺口和第 24 波全局拆分审计为输入，实跑 `scripts/run_r2_later_pmc_review.py --run-id r2-preparation-leakage-pmc-w024 --audit-run preparation-leakage-pmc-w024 --previous r2-focused-pmc-w011-20261123-01 --pipeline-run data-preparation-pipeline-20261118-03`。仅取第 12–24 波通过原件、用途和训练边界检查的留出来源，并排除过去配对中相同的归一化原文。物理索引 dev 6,229 段、test 6,305 段，分别新增 49 与 105 个配对。独立复核 104 项输入、15 项输出、全部 154 对的旧池去重和 43 个问题的来源族无重配。仍有 10 道普通缺证题本轮未找到新配对。
- 154 对均通过逐篇原件和 CC BY 4.0 审查。真实 Codex 两轮盲审全部完成，24 对一致为部分支持，128 对一致为无支持，2 对分歧隔离。按第 24 波全局审计重放历史和新增回执，完整重载 1,013 条判定、926 段证据和 72 道题。39 道有部分或直接支持，3 道有直接支持。新版缺口清单保留 69 道无直接证据的题，其中 16 道为农药题。未生成正式金标或 Hit@5。无新增 DeepSeek 费用。
- 统一入口跟随最新冻结拆分和当前缺口快照，调用新审核阶段，并以实际状态登记作为完成信号。已运行的工作者续跑。R3 自动发布第 13 版，3,250 条模型候选经过边界校验后留下 3,221 条，另 29 条隔离。实跑 `scripts/publish_unified_candidate_data.py verify --snapshot unified-candidates-6a65ff30bbe4c59bff2f`，实载 R1 1,854 条、R2 1,013 条、R3 3,221 条、R4 545 道，其中 143 道历史农药题。4,110 个来源族，精确问题和来源族跨拆分冲突均为零。
- 普通 PMC 第 25 波已完成机器筛查，2,161 条进入待语义候选，另 578 条隔离。磁盘保护线一度又暂停 PMC 第 26 波和 AGRIS 第 7 批。用 `ditto --hfsCompression --noclone` 对 `global-agris-normalized-20261025-01` 的 192 个冻结 JSONL 分片逐文件保留权限、原修改时间和字节，释放 24,033,263,616 字节。压缩前后独立重组 30,106,677,476 字节，完整 SHA-256 与原冻结导出 `d9cf2b3a9acb758d5f7e4a6987e18dec8451698eae23cf5768c3cac3eea1c3b5` 一致。两条采集均续跑并新增通过校验的元数据。操作与报告见 `data/interim/resume-preparation-20261202-01/_compact_completed_agris_shards.py` 与 `_storage-agris-export-dec04.log`。

## 验证与续跑

全量单元测试 1,098 项通过。首次全量回归中，监督器旧测试夹具读取了真实磁盘等待状态。将夹具与工作区的运行文件隔离后全量重跑通过。命令为 `NO_PROXY=localhost,127.0.0.1,::1 no_proxy=localhost,127.0.0.1,::1 PYTHONNOUSERSITE=1 PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests`。运行记录和测试日志在 `data/interim/data-preparation-pipeline-20261118-03/`。全量目标继续，正式数据资格、独立检索测试和接地率仍待实测。
