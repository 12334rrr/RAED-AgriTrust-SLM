# 统一流水线接管、检索留出证据和 PMC 缺波恢复

用户可见请求原话为“看不明白我的需求吗 建立一条流水线完成所有的数据的基础准备工作 持续的左右一个一直需要完成的目标”。用户再次将目标设为 active。交付范围继续覆盖所有本机来源、原件与许可、清洗与拆分、R1–R4、数据卡和实际加载。前一轮有进展，已经形成可搜索的 R1 与统一候选包。本轮以 Git 39efd1e 起步，复读项目共享规则、课题要求、整改入口和会话归档协议，留存的是可见交互与核验范围内的证据。

- 本地前九波全局审计实际完成。1,164,859 次原文观测中隔离 3,188 次，独立隔离清单位于 `data/processed/preparation-split-exclusions/preparation-leakage-20261122-01`。随后完成的 R1 发布 `r1-reviewed-reference-20261122-02` 有 100 条原件核对和模型复核记录、100 个来源族及真实物理索引。
- 新增并实际运行 `scripts/run_retrieval_pmc_expansion.py --run-id retrieval-pmc-expansion-20261122-01 --audit-run preparation-leakage-20261122-01 --pipeline-run data-preparation-pipeline-20261118-03`。首次误将全局审计的运行输入清单理解成已直接绑定到其终态 manifest，加载时拒绝。改为逐条验证实际已绑定的来源文件，并对账审计范围报告后重跑。物理索引检查共载入 dev 6,270、test 7,000 段原文。72 道问题每道 4 对，合计 288 对跨两个历史检索池去重的候选。逐篇重算原件哈希并核主要许可节点，282 对提交 Codex 两次盲审，6 对隔离。已见实收判定及进程，自 72 对继续到 144 对以上，最终 R2 发布与统一清单刷新由控制器接续。模型盲审继续处理证据支持，正式 Hit@5 保持未测。
- 运行 `scripts/run_continuous_data_preparation.py --seal-r3 r3-reviewed-auto-5`，重新核对 1,396 条模型支持记录的回执，纳入 1,383 条通过冻结边界和格式检查的问答，隔离 13 条。控制器自行发布整包 `unified-candidates-66052b73528dd72983fa`。直接运行 `scripts/publish_unified_candidate_data.py verify --snapshot unified-candidates-66052b73528dd72983fa` 返回 0。R1、R2、R3、R4 分别 100、423、1,383、220，四组件全部加载，1,538 个来源族，规范化问题和来源族跨拆分冲突均为 0。R4 覆盖四维，其中 143 个历史英国公告候选。R2 正在审核的新结果等待独立冻结，未加进此包。
- 统一入口 `scripts/run_continuous_data_preparation.py` 实际由后台进程接管，继续使用原总控数据库。验证升级后原总控、R2、R4 和审计子进程保持运行。监管持久化退避、R1/R3 定期发布和四组件重新组合；第 11 波拆分审计已由该入口启动，有真实 PID 和新增原文观测记录。
- 源采集日志和原始队列证实，第 12–14 波各有 3,000 次连接动作、0 HTTP 应答、0 字节、0 已验证原始资产。旧控制器的退出状态使后续顺序许可消费停在第 12 波。新增 `scripts/recover_empty_pmc_waves.py` 补这三波。首个恢复保护把记录中连接动作的数量误作 HTTP 应答数量，拒绝后查看 SQLite，证实历史 HTTP 代码均为 -1。更正为识别真实 HTTP 应答，保留原失败数据库、统计、退出回执和选择摘要，从同一冻结搜索与版本启动。第 12 波已有真实 HTTP 200 及验证文件，旧证据的四个绑定全部校验通过，抽查新文件同步可在看板清单查询。原始来源来自 PMC 官方 S3 公开元数据服务，端点依据随冻结计划留存。第 13–14 波等待同一任务顺序补跑。
- R1 和 R4 发生 Codex CLI `workspace routing discovery timed out`，运行中的工作者按既有退避恢复。R2/R3 确认有新的实际回执与生成进程。本轮使用 Codex 订阅，无新增 DeepSeek 调用和费用。

验证命令为 `NO_PROXY=localhost,127.0.0.1,::1 no_proxy=localhost,127.0.0.1,::1 PYTHONNOUSERSITE=1 PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests`，1,077 项通过。新增用例检查复用外部启动的活跃工作者、重启延续退避，以及发现更多波次时仍保持可重放的当前审计范围。会话冻结以来的下载清单仍由工作者持续写，未纳入本次代码快照。背景数据、回执和原件留在本机。

原目标仍 active。百万知识片段、完整检索数据、两万证据问答、至少 500 道独立评测及整体资格验证均持续推进。正式检索和接地指标、独立语义校准证据仍待形成。
