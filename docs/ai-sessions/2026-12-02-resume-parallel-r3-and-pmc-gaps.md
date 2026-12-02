# 重启后恢复统一流水线、R3 并行与 PMC 缺波

继续执行用户要求的完整数据准备目标。上一轮有进展，完成官方 R2 程序包、专题补证启动和 R4 终态发布。基线 `dc7ab9e`，目标仍为 active。核对课题要求、项目规则、历史冻结版本和本机进程。记录范围为本轮可见工作与实际证据。

- 12 月 2 日检查时统一控制器和工作进程均未存活，作业状态停留在 11 月 23 日。系统报告当地 12 月 2 日 11:00 启动。只对公开域名做连接探针，ChatGPT 根站与 PMC S3 均返回 HTTP 200。项目卷实际空余 85,421,056,000 字节，低于采集冻结的 80 GiB 保护线。
- 对既有只读资格索引 16 个分片执行无损 APFS 压缩。逐文件核对原字节哈希、时间和显示权限，保持原路径。共减少物理占用 2,834,681,856 字节，操作后实测 88,249,311,232 字节空余，高于原保护线。脚本和日志位于 `data/interim/resume-preparation-20261202-01/`，源文档和数据清单保持可读。
- 实查 PMC 第 17–41 波均为零数据转移的资源阻塞，顺序许可工作者因此无法消费之后的波次。新增并启动 `scripts/recover_pmc_disk_gaps.py` 使用原 PMC 计划与租约，归档原对象状态和退出回执，仅对零传输的磁盘阻塞项恢复队列，原 HTTP 尝试仍在数据库。第 17 波实际重新排队 1,000 个对象并得到新 HTTP 200。低于磁盘保护线时等待可用空间。旧的第 13 和 14 波仍可能存在未完成对象，后续按已冻结范围处理。
- 新增并启动 `scripts/run_r3_parallel_preparation.py`，复用原模型、双轮提示、源证据和同一个 SQLite 工作库。相互排斥的分包持久化，逐包提交、跨包问题去重、失败回执留存。首次两个包共推进 48 条，支持数从 1,717 到 1,731。第一包复用 11 月 23 日已有成功的生成回执，新复核请求 05:19:39 开始，05:20:26 结束。第二包的生成 05:19:39 至 05:21:36，与第一包复核实际重叠约 47 秒。使用 Codex 订阅，新产生 DeepSeek 费用为零。
- 实际运行 `scripts/publish_codex_preparation_v2.py --run-id codex-preparation-20261117-01 --snapshot codex-preparation-20261202-01` 及 `scripts/publish_r3_boundary_checked_candidates.py --source-snapshot codex-preparation-20261202-01 --snapshot r3-boundary-20261202-01`。1,731 条模型支持记录回放，边界和格式筛查隔离 16 条，保留 1,715 条研究候选，以及 2,821 个字面引用。随后 `scripts/publish_unified_candidate_data.py verify --snapshot unified-candidates-7da68cb1b74c085a7378` 退出 0，四类全量加载计数 425、702、1,715、545，2,243 个来源族，经核来源族与规范化问题未发生跨拆分冲突。
- 统一入口已经重新在后台执行，R2 专题盲审从 72 对恢复到至少 96 对，R1、采集恢复与 R3 均有真实进程。第 16 波的 R1 冻结台账有 837,247 条待语义审核候选，距百万候选尚差 162,753 条。数字不含正式资格。整体验收仍待 R1/R3 数量与实质质量、R2 正式命中、R3 独立接地率及 R4 金标。

测试命令 `NO_PROXY=localhost,127.0.0.1,::1 no_proxy=localhost,127.0.0.1,::1 PYTHONNOUSERSITE=1 PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests` 实跑 1,085 项通过。新增测试覆盖分包恢复不重复分配、并发包串行提交时题目唯一、磁盘阻塞恢复保留已发生的 HTTP 尝试。原件、回执、设备压缩日志均留在本机。
