# 合并两批 PMC 复核原文与实际索引

承接用户持续完成全部数据准备的要求和 active 目标，执行基线 `9a71c95`。本轮记录为可见工作与证据摘要，未导出整个聊天。仓库原始数据登记的实时变更保留在工作区。

- 用现有精确原文和模型回执验证复核结果。新增 `scripts/publish_r1_pmc_multiqueue.py`，合并多个不相交的 PMC 队列和已核对的基线。每条复核记录按当前冻结台账核对身份、许可和拆分，回放两轮模型回执，核算各队列输入与实际输出。跨队列去重，建物理索引并实测。冻结原有单队列发布脚本保留供历史快照核验。
- 统一入口由 49016 更新至 75115 后自动发布 `data/processed/r1-reviewed-reference/r1-pmc-multiqueue-46c07196d0124ad75df9/`。401 条基线、59 条第 1–11 波结果、6 条第 12–16 波结果，共 466 条来自 461 个来源族。逐项核对 188 个输入和 8 个输出绑定，全部通过。索引重载和三次实际检索通过。
- 入口自动封存 `unified-candidates-515327f2e34b471a8325`。实跑 `PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/publish_unified_candidate_data.py verify --snapshot unified-candidates-515327f2e34b471a8325`，读回 R1 466、R2 861、R3 1,751、R4 545，农药历史候选 143。2,327 个来源族。规范化问题与来源族的跨拆分冲突均为零。仍待正式独立标签和完整数据交付。
- 移除第 16 波之后只能人工登记的限制。统一入口以已绑定的新审计台账为依据，将波段计划原子保存后加入复核与合并发布。复核区间连续且不重叠，重启及旧审计指针重现时沿用既有分配。真实环境最新审计仍到第 16 波，更晚区间用针对回归的测试核验，未据此增加任何数据计数。加载新分派逻辑后确认进程 82358 持有真实控制器租约并更新状态。重启输出有一次锁元信息写入期间读到空文件的瞬态，检查实际进程和后续状态确认启动成功。保留原采集及模型工作者。
- 15:31 上海时间的实际状态显示第 18 波已有 394 个已验证元数据对象，仍在采集。PMC 第 1–11 波队列已继续增长至 65 条支持，第 12–16 波队列至 9 条支持，部分增量在下一发布检查点合并。R3 恢复计划内请求，记录 1,791 条模型支持。新增 DeepSeek 调用为零。

全套测试 `NO_PROXY=localhost,127.0.0.1,::1 no_proxy=localhost,127.0.0.1,::1 PYTHONNOUSERSITE=1 PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests` 通过 1,089 项。新增针对后续队列首个结果触发合并、重叠和越审计范围拒绝、增量审计和重启保留分配的覆盖。完整数据准备仍 active。R1 放大采集与语义复核、AGRIS 等存量的本地质量和授权分类、R3 数量与独立校准及 R2/R4 正式证据仍需继续。
