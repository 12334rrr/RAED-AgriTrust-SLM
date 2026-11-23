# PMC 新来源审核、R4 扩充和空间恢复

本轮继续推进用户的全部数据基础准备目标，保持 active，范围继续覆盖 R1–R4 与可复现交付。上一轮有进展，前 11 波来源台账和三池检索判定已落盘。基线 `e8f706b`。复读共享规则、课题要求、来源与拆分范围。此记录覆盖可核验的可见工作。

- 新增并实际启动 `scripts/run_r1_pmc_source_review.py --inventory preparation-leakage-pmc-w011 --first 1 --last 11`。复用 PMC 官方 S3 既有冻结计划、官方 OA 文章元数据、原件精确许可证和原文段落核验代码。冻结队列同时绑定 11 波筛查原件、两轮模型请求契约和正式原始许可条款。切分使用审计后的数据归属，存档父本的 unassigned 作为归档属性保留。正文和许可全部通过的 137,273 条候选来自 5,561 篇，已开始真实 Codex 复核。独立复算全部队列成员摘要，按每波抽查 11 条字节位置、SHA 与对应原件绑定。稀疏数据库 64,135,168 字节，原文从既有冻结文件读取。新增 `publish_r1_pmc_combined.py` 和统一调度，正例出现后重放原调用和首次/复核判断，合并上一版本并逐个核对物理索引。
- 既有 R4 批次实际审核完 732 条输入并发布 462 道候选，含 319 道普通证据题及 143 道历史英国农药公告题。新增并启动 `scripts/run_r4_pmc_followup.py`。从已审计第 10–11 波选 160 段独立 test 证据，40 个新来源族覆盖四个维度，每维 40 段。独立校验冻结文件及 160 个身份和 test 属性，已有真实模型回执。扩充队列终态后合并两批，逐题重放原文、当前审计、引用和旧题查重，再刷新统一包。
- R3 运行 `scripts/publish_codex_preparation_v2.py --run-id codex-preparation-20261117-01 --snapshot codex-preparation-20261123-01` 和 `scripts/publish_r3_boundary_checked_candidates.py --source-snapshot codex-preparation-20261123-01 --snapshot r3-boundary-20261123-01`。1,708 条模型支持记录逐条回放，另隔离 16 条，留下 1,692 条问答和 2,783 个精确引用。合并后的 `unified-candidates-3bfdffc87424d33db171` 用 `scripts/publish_unified_candidate_data.py verify --snapshot unified-candidates-3bfdffc87424d33db171` 实测加载，四类记录为 308、702、1,692、462。2,097 个来源族及规范化问题均无跨拆分冲突。R3 生成监督进程仍存活，按传输超时的退避时间自动重试。
- 恢复来源采集。实查设备触发 80 GiB 磁盘保护，已有波次记录了实际资源阻塞。大文件 APFS 压缩探针无物理收益，比较完整哈希后清理了该临时副本。旧 PMC XML 和旧只读索引改用无损文件系统压缩。每个替换对象经两次全内容哈希比较、字节数及时间戳核对，保持原件地址及已有绑定。已核压缩 28,443 个 XML 释放 2,701,664,256 字节，第一遍 204 个只读索引分片释放 2,061,008,896 字节。较大只读分片的下一遍已启动，过程文件均在 `data/interim/storage-recovery-20261123-01` 下。第 13 波重排 82 个因资源停顿而从未进网络的全文项，保留所有尝试日志。同计划取回 49 个全文，形成 536 条待语义复核输入及 56 条隔离。第 14 波补跑已收到新的元数据。第 13 波剩余元数据和全文缺口继续保留，磁盘空间随下载及索引工作波动。

任务由统一后台进程持续接管。只使用获准的 Codex 订阅模式，DeepSeek 本轮新增费用为 0。完整执行 `NO_PROXY=localhost,127.0.0.1,::1 no_proxy=localhost,127.0.0.1,::1 PYTHONNOUSERSITE=1 PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests`，1,080 项通过，含原文位置边界、坏字节、保留族、拆分和许可不一致测试。运行日志、原始文件与模型回执留在本机。尚需完成 R1 质量确认和数量、R2 补证、R3 全量及独立接地度评测、R4 正式金标与验收。

首次合并发布的多上下文书写及来源族汇总遇到运行时错误。改正 R1 合并并保留中断索引，在真实回执上重跑 `scripts/publish_r1_pmc_combined.py --snapshot r1-reviewed-combined-b54aa9e29ab3b955149f --baseline r1-reviewed-auto-preparation-leakage-pmc-w011-3 --inventory preparation-leakage-pmc-w011`，首批 6 条新原文合并到 314 条，四分片成员对账、三个真实词检索均通过。最新统一包 `unified-candidates-b36af9fc49f22fb9c0dd` 已独立验证，计数 314、702、1,692、462。R4 使用新发布器 `publish_r4_pmc_followup_v2.py` 跳过初版合并错误并保留其正在使用的冻结证据池和脚本字节。

第二遍无损压缩完成，104 个旧只读分片释放 11,263,041,536 字节，三批共减少 16,025,714,688 字节物理占用，复查空余约 90.15 GiB。恢复任务持续获取第 14 波原件，抽检状态已有 69 个验证元数据。源下载与新的知识和评测复核继续消耗资源。

实跑 R4 v2 对真实的进行中审核数据库做独立合并验证，先得到 504 道候选，随后将 84 段已审核时的实际回执冻结发布为 `data/eval/r4-model-candidate-bundles/r4-followup-verified-20261123-01`，得到 512 道候选，369 道一般研究证据题、143 道历史农药公告题、206 个来源族、四维齐全。自动合并的 `unified-candidates-0a21aca0b45960c84e41` 独立加载验证退出 0，四类为 314、702、1,692、512，2,128 个来源族。原第 10–11 波审核队列仍运行，后续终态将按同一套校验和自动合并发布。正式专家金标和对现行农药登记的适用性仍须单独验证。
