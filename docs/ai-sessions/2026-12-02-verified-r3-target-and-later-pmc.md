# 校正 R3 停止门槛、发布专题检索与接续 PMC

用户可见原话“看不明白我的需求吗 建立一条流水线完成所有的数据的基础准备工作 持续的左右一个一直需要完成的目标”。执行既有 active 目标，承接已经运行的采集、准入、模型和发布队列。基线 `dae483a`。记录本轮可见操作及聚合结果，原件和模型请求内容留在本机。

- `scripts/run_r3_parallel_preparation.py` 改用边界检查后、全行重载且计数一致的发布包决定 20,000 条研究候选的终态。检查发布数据、报告、隔离文件的冻结绑定和证据实际行数。`scripts/run_continuous_data_preparation.py` 识别新终态证据，旧的只按模型原始数终止的标记无法跳过新工作者。R1 基线刚更新并等待复核结果合并时推迟新的统一快照，保留最新已合并产品可加载。
- 专题 R2 163 对全部完成。合并回放发布 `data/processed/r2-model-review-bundles/r2-focused-pmc-w011-20261123-01/`，861 个模型一致判定，72 道冻结问题中的 3 道有直接支持，35 道有部分或直接支持。单独跑 `PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/publish_unified_candidate_data.py verify --snapshot unified-candidates-790764da1d6859f809e0`，实测全量可加载。R1 454 条、R2 861 条、R3 1,751 条、R4 545 道含 143 道历史农药题，2,315 个来源族，来源族和精确问题的跨拆分冲突均为零。R3 快照 `r3-reviewed-auto-7` 对 1,768 条模型支持记录回放后隔离 17 条，保留 2,879 个可定位引用。
- 盘点第 12–16 波的 R1 源，依次回放 30 条绑定。冻结台账中的 37,470 条进入新队列的逐篇准入范围。统一入口启动进程 49018，在同一权利规则下逐篇核对原始许可、归属和原文定位。日志已确认第 12 波 13,727 条、第 13 波 536 条完成该步的处理扫描，最终准入以工作库为准。后续仍需合并该加段的审核回执和物理索引。
- 第 17 波实际获取 215 个元数据原件与 212 篇全文，初筛产物 `data/processed/pmc-continuation-screen/pmc-data-screen-20261117-01-w017/report.json` 有 2,712 条待语义复核和 577 条隔离；还留 784 个连接拒绝、1 个 HTTP 416 待逐对象回查。已进入第 18 波恢复。磁盘保护线继续沿用冻结配置。
- Codex 批处理真实发生工作区路由超时。无语料健康探针对同一模型和代理取得实际完成回执。确认 R3 无请求子进程，重新尝试时间仍在将来后，才在持久退避窗口中更换工作进程 3655 → 55637。保留原分包、回执和退避时间，统一入口最新版进程为 49016。切换前核对 R3 队列有 1,791 条支持、75,979 条待处理、2,289 条隔离。未调用 DeepSeek，累计保守费用仍为 0.982346 元。

全套测试 `NO_PROXY=localhost,127.0.0.1,::1 no_proxy=localhost,127.0.0.1,::1 PYTHONNOUSERSITE=1 PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests` 最新运行 1,086 项通过，日志 `data/interim/resume-preparation-20261202-01/_tests-release-target.log`。新增反例验证原始数已到目标但发布量不足、发布量声称与实际不符、证据快照超出本工作库及合格快照达到目标。保留实时原始数据登记的工作区修改。未启动学生训练。正式验收项和独立质量校准尚未完成。
