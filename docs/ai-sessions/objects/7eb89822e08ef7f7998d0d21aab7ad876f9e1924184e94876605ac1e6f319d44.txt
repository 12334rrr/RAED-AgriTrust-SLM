# AGRIS 全文批次接续与冻结拆分审计

延续用户启动的全量数据准备 active 目标。本轮在桌面更新中断后恢复，基线 `98cc320`，复查正式目标、现有工作者及已生成的真实证据。记录范围为本轮可见执行与回执，原文和逐条结果保留在本机。

- 启动第二批原件操作 `scripts/run_agris_pmc_originals.py --discovery agris-pmc-discovery-20261203-01 --run-id agris-pmc-originals-20261203-p02 --batch 2`。桌面重启后确认该批次实际结束并发布 295 条可加载的本地研究候选。两批一共覆盖已验证计划前 48 个 PMCID。新增 `scripts/run_agris_pmc_series.py`，验证这两批的冻结成员和真实报告后，从剩余 2,438 个官方 PMC 版本开始，按最多 120 个处理。每批目录、结果绑定和磁盘保护状态持久化。17:20（上海）第一批已有 61 份元数据验证通过，源端 MD5 不符的个案留在原采集日志。系列工作者 60207 实际运行。
- 采用 `scripts/extend_agris_pmc_split_audit.py --audit preparation-leakage-pmc-w016 --run-id agris-pmc-split-6a522e1ffd9f54e4e578 --batch agris-pmc-originals-20261203-p01 --batch agris-pmc-originals-20261203-p02`。复用只读冻结图的独立副本，按原规则逐案筛查正文、许可、跨度、安全和语言，再实算新增对应的词面边和全图拆分闭包。新增观察 586 条，其中 520 条过筛进入语义复核，66 条隔离。全图 1,229,375 条观察，排除 3,284 条。独立验证新 manifest 的全部输入与输出并重新打开排除与逐条决策文件。
- 对照扩展前后数据库，确认 1 条原基线观察新进入跨拆分排除表，另 6 条跨拆分观察来自新增批次隔离。对当前 `unified-candidates-c9b449ea3842f5c02e9d` 四类产品逐条查找受影响基线 ID 及来源族，均为零命中，证据在本轮审计目录 `_active-product-check.json`。现有统一包有 1,141 条 R1、861 条 R2、2,490 条 R3、545 道 R4 候选题（143 道历史农药题）。当前通用 PMC 队列仍在第 24 波，R3 的未校准模型支持行共 2,649。没有新增 DeepSeek 调用。
- `scripts/run_continuous_data_preparation.py` 接管系列批次，并在新批次和新主审计发布后安排相应版本的扩展审计。控制器更新到进程 61267，确认它识别了已完成的两批全局扩展审计与正在运行的系列工作。新增 520 条进入语义复核范围，后续需衔接按用途许可、独立校准、R1/R3 数量与交付门槛。

实际运行 `NO_PROXY=localhost,127.0.0.1,::1 no_proxy=localhost,127.0.0.1,::1 PYTHONNOUSERSITE=1 PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests`，1,093 项通过。新增回归覆盖词面边的幂等重放以及扩展后重新闭合旧有来源族。原始数据看板动态登记的工作区更新保留。
