# 持续目标与统一控制器

用户原话：“看不明白我的需求吗 建立一条流水线完成所有的数据的基础准备工作 持续的左右一个一直需要完成的目标”。澄清为明确要求创建并持续追踪完整数据准备目标，不再由用户反复说继续。目标工具实测原goal=null，随后create_goal成功返回active，完整目标含所有数据基础准备、现有授权、模型辅助范围和不做训练/部署。未设置预算、未标complete或blocked。

重读共享政策、requirements、会话归档协议、README、architecture和11-16执行计划。原有活写登记清单和来源波3–5产物保留，未纳入本次小步暂存。新增18阶段SQLite/JSON总控、幂等工作者接续和R1逐篇授权知识原文语义审核；复用现有后台进程，不创建桌面定时自动化、不发消息或公开资料。详细范围、实际入口、当前工程未完成项及真实终点见docs/data/continuous-preparation-pipeline.zh-CN.md。

实际执行：get_goal→null，create_goal→active；run_data_preparation_pipeline.py --once先发现七列表用了八占位，修复后定向3项通过，02实测一次调度成功；冻结稳定代码，独立后台Popen启动03，PID66928为启动检查点，OS进程复核存活。其后_status及_worker-observation证明统一租约观察运行。R1运行器真实装载302963条/原661771条；8040主许可未解决、350768本轮外发范围未确立，保持隔离。已进入实际模型生成阶段，未宣称302963已经通过语义审核。原始原文/许可、模型输入和回执、SQLite均留本地。

验证：全套1064通过后，新增知识审核4反例，全套1068项在13.666秒通过；日志data/interim/data-preparation-pipeline-20261118-03/_tests.log。检查实际R1 inputs/status/回执pending和CLI进程，未将pending当成功。当前总状态full_data_preparation_complete=false，18阶段中仍列10个未完成产品。没有仅凭8个旧批次终态完成目标。后续目标自动执行应优先继续真实工程/数据闭环，不止汇报状态。

本轮不新增收费API，不重置50元。归档前基线629b8e6；尚未完成的R1/R2/R3/R4、去重拆分、索引和最终包保留在持续目标中。按协议新session归档后verify-all，凭据形状/暂存路径/根目录检查，并提交推送配置SSH远端，结果以实测为准。记录仅可见交互及执行摘要，不含隐式思维链或客户端完整历史声明。
