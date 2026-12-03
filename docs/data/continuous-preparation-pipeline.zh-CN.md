# 全部数据基础准备的持续流水线

用户2026-11-18明确要求：建立一条完成全部数据基础准备的流水线，作为持续目标推进，不以一次汇报、一个试点或后台批次退出作为终点。聊天持续目标已实际创建，状态active；未设置自行推断的token预算。范围只含数据基础，不含学生训练、部署、论文或GPU实验。

统一启动与断点恢复入口：

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/run_continuous_data_preparation.py
```

统一入口由独立后台会话运行。系统租约拒绝重复入口，接续原有阶段 SQLite 和健康工作者。项目重启后用同一条命令恢复。查看 `data/interim/data-preparation-pipeline-20261118-03/_supervisor-status.json` 可见受管工作者、恢复和发布情况。 `_status.json` 给出 18 个阶段的依赖与未完成产品，`_pipeline.sqlite` 持久保存阶段和变化事件。

总控制器每30秒检查/接续现有工作者，不停止当前已运行任务。任务分两类：来源获取、逐篇许可、原件/数学初筛、R1模型审核、R2盲审、问答、农药、返查和快照发布实际有对应运行命令；全库去重拆分、来源补齐、独立评测补全、统一索引和最终产品仍有未完成工程/数据环节，保存在同一阶段图中，持续目标执行者需要继续实现和运行，不能因有总控就宣称整条流水线已全部交付。控制器目前负责已实现工作者的统一接续和全目标状态，不能自行编写未实现的算法。

R1新增实际运行器`run_codex_knowledge_review.py`消费已冻结661,771条常规待审原文。逐条检查train/保留族，重算原件/正文哈希，并从本篇JATS主许可节点核CC-BY-4.0，形成新的受限外部审核依据，不传播旧index授权为train授权。实际装载302,963条，8,040条具体主许可未解决，350,768条本轮外部处理范围未建立；三者合计661,771。未取得处理依据者留本地待补证，不作为“无关”或悄悄外发。输入/程序/原件绑定、SQLite幂等准备和成功回执支持续跑。每批24条抽核心主张、范围、缺失条件、证据角色，逐字定位后另提示尝试否证；不合格隔离，支持的状态仍为`model_supported_pending_global_audit`。不制造新知识行，语义重复标记not_checked，等待真实全局审核。

第一版总控初始化测试发现SQL占位符多一个，已修正；失败01、仅验证02保留，稳定代码实际启动03。新增3项总控回归证明：现有全部工作者结束不等于目标完成；重启不丢状态/重复写事件；额度等待、死进程和批次终态区分。新增4项知识审核反例检查错误引文、缺范围、目录和不安全内容。完整1,068项测试通过。

完成标准是全部产品的真实资格、数量、拆分、证据、物理索引和加载验证：R1百万去重片段、R2完整咨询检索数据、R3至少两万三关问答、R4至少500独立题/四维/其中100农药，以及数据卡和可重放总包。模型辅助研发审核可持续执行，正式金标和未测指标单列；不要求真人专家逐条签字来启动工程，也不伪造专家校准或正式课题验收。当前上述目标尚未全部达到，总控和聊天目标均保持未完成。

后续执行者先读总控`next_required_products`及对应证据文件，优先补`global_dedup_split`、R4普通题实质审核、R2未覆盖证据/标注与统一发布；R1语义模型与R3已在真实工作队列运行。新增或替换冻结代码必须新版本/新run，不能为接续直接改旧输入哈希或删除失败原始记录。Codex订阅优先；DeepSeek备用累计50元含已有0.982346元保守上界，继续用同一总预算，不按阶段重新开50元。

## 2026-11-22 可按用途加载的候选快照

本地统一清单位于 `data/processed/unified-data-preparation/unified-candidates-20261122-02/manifest.json`。其中每个 `products` 项给出文件路径、字节数、原件版本依据与 SHA。可逐项流式加载 `products.<R编号>.data.path`，同时查对应报告与完整组件清单。R1 索引目录与原文在同一版本下。R2 的 `model-qrels.jsonl` 关联 `evidence.jsonl` 与 `query-coverage.jsonl`，分歧、外部处理限制、拆分隔离见 `pair-dispositions.jsonl`。R3 的消息和依据用于实验审阅。R4 的 test 题保留任务标签、候选参考答案与出处。

统一快照当前包含 87 条 R1 文献原文与物理索引、423 条 R2 模型判定、1,319 条 R3 研究问答、220 条 R4 候选。R2 对应 72 道冻结问题，直接支持回答的证据仅覆盖其中一道。R4 包含 143 条历史英国公告解读题和 77 条普通证据题，覆盖四维。R1 来源为已过本地原件与用途规则的 CC BY 4.0 正文。R1、R3 使用的拆分审计覆盖到 PMC 第六波。前九波扩展审计和随后更新 R1 的发布器已实际启动。

下面的命令逐个重算文件绑定、重新加载四类产物，核对物理索引、来源族拆分以及规范化问题。候选数量和正式 R1–R4 指标独立记录。当前正式 Hit@5 和接地率为未测，历史公告只能在对应公告的地区与时期下解读。

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/publish_unified_candidate_data.py verify --snapshot unified-candidates-20261122-02
```

## 2026-11-23 统一调度与新批次

统一入口监督原件获取、许可、筛查和模型任务，接管新增的留出检索证据、去重审计、R3 边界发布和整包更新。任务失败采用持久化退避，健康工作者沿用原进程。R1 每累计新增一个 100 条审核批次或跨到更新的全库拆分审计时发布，R3 每累计新增一个 250 条审核批次时回放回执再做边界核对。已停止的模型队列在有增量时另发布末批。四个组件的清单哈希共同确定整包版本。

前九波全局审计共检查 1,164,859 次来源观测，隔离 3,188 次冲突。第二个 R1 快照含 100 条可加载原文。新的 R2 留出检索池从第 1–9 波专用来源构建 dev/test 两个物理索引，共 13,270 段原文。72 道冻结问题各检索 4 对不同来源族候选，原件主许可核对后 282 对进入两次独立提示的盲审。候选检索池位于 `data/processed/retrieval-outside-pool/retrieval-pmc-expansion-20261122-01`，回执位于 `data/processed/codex-retrieval-review/retrieval-pmc-expansion-20261122-01`。盲审跑完后自动重放回执，合并原有两个池的判定并刷新 R2。

第 12–14 波均留下全失败且无数据传输的网络回执，造成顺序许可消费停在第 12 波。补跑继续使用原波号、搜索清单和版本，旧元数据队列数据库、统计和退出回执保存于 `data/interim/pmc-recover-empty-20261123-01`。恢复后按原目录登记实际下载的数据，由现有许可与筛查工作者接续。

当前整包实测加载 100 条研究原文、423 条旧池 R2 模型判定、1,383 条证据问答和 220 条评测候选。R4 有 143 条历史英国公告题，覆盖四维。用以下命令逐项回放。

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/publish_unified_candidate_data.py verify --snapshot unified-candidates-66052b73528dd72983fa
```

## R1 来源容量、重复与审核路径

每次冻结拆分审计向前推进，统一入口生成一份对应的 R1 来源台账。台账接续存量语义审核、返查和本轮 PMC 机器筛查结果。每条候选都保留分组、拆分审计结论、来源文件字节范围与该行 SHA-256。重复记录保留直接关联，已有数值或条件差异的近似文本进入独立复查。来源在冻结审计中缺失或身份存疑时会隔离。

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/build_r1_source_inventory.py --audit-run preparation-leakage-20261122-01 --pipeline-run data-preparation-pipeline-20261118-03
```

产物 `data/processed/r1-source-inventory/preparation-leakage-20261122-01/` 含版本清单、容量报告和可查询的 `inventory.sqlite`。按 `items.disposition` 和 `items.route` 筛选。`items.origin` 关联 `sources.origin`，再用 `offset` 和 `size` 读取原行，核对 `line_sha`。论文的主许可回放是独立审核步骤，台账不授予模型处理权、训练权或再发布权。候选容量按本次冻结范围计算，正式 R1 数量仍由质量和资格核验决定。

前九波和存量共 807,739 个输入记录，保留 785,092 个待语义审核的候选。控制器自动发布了第 11 波的新台账 `data/processed/r1-source-inventory/preparation-leakage-pmc-w011/`，其中 822,125 条输入中保留 799,473 条，距百万候选还差 200,527 条。另记录 784 条拆分冲突、63 条精确或近似重复、1,090 条数值或条件差异复查和 20,715 条原有返查。

## R2 检索来源缺口

留出证据扩展的 282 对已完成。整合三个池并逐条回放结果后保留 702 条模型一致判定，其中 2 条可直接支持问题，79 条提供部分支持。待补证据按 72 道冻结问题独立记录，形成 70 条有来源要求的工作项，其中 16 条需补充适用地区和版本的农药登记或标签依据。工作清单的证据要求不写入检索索引。

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/build_r2_source_gap_queue.py --snapshot retrieval-pmc-expansion-20261122-01
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/publish_unified_candidate_data.py verify --snapshot unified-candidates-34cdb466f0bff2f43046
```

来源清单位于 `data/processed/r2-source-gaps/retrieval-pmc-expansion-20261122-01/acquisition-queue.jsonl`，聚合报告给出 dev/test 缺口与范围。当前可加载快照含 163 条 R1 原文、702 条 R2 模型判定、1,383 条 R3 证据问答及 220 道 R4 候选。

## 新来源模型复核与评测扩充

新的 R1 来源复核重放第 1–11 波全部适用的 PMC CC BY 4.0 原文。逐篇校对官方元数据、版本、主要许可节点、署名与段落原文，重新核对研究正文范围、数学风险与安全边界。已有 5,561 篇原件的 137,273 个片段通过准入。SQLite 只保存原文位置、原件许可核验依据和模型结果，发送每批前按字节复查源行与原件，模型请求沿用订阅。审核结果与已有原文合并时逐条重放回执，再重新建立并验证物理索引。历史队列及核验指标独立留档。

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/run_r1_pmc_source_review.py --inventory preparation-leakage-pmc-w011 --first 1 --last 11
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/publish_r4_pmc_followup_v2.py
```

对应任务均受统一入口监管。原 R4 批次审核完 732 段留出证据，发布 462 道候选。扩充池新增第 10–11 波 160 段来源证据，涉及 40 个来源族，四个维度各 40 段。阶段发布 `r4-followup-verified-20261123-01` 合并第 84 段审核进度时已有的模型结果，应用第 11 波审计边界并按问题去重，得到 512 道候选，其中 143 道是历史英国农药公告题。其余来源审完后自动合并终态。

阶段数据包 `unified-candidates-0a21aca0b45960c84e41` 全量加载验证通过。其中 R1 原文 314 条，R2 模型判定 702 条，R3 问答 1,692 条，R4 候选 512 道。R1 新队列首批的 6 条通过双轮核对并完成物理索引。R3 本次重放 1,708 条模型支持记录，另隔离 16 条，保留 2,783 个可定位引用。正式 Hit@5、接地率和独立语义校准仍待验证。

## R2 官方程序原文与专题盲审

独立的 HSE 程序源快照 `data/processed/r2-procedure-evidence/r2-hse-procedures-20261123-01` 含 11 个官方页面的 38 段原文、两个物理索引与 21 个题目证据配对，涉及全部 16 道农药安全缺证题。阅读与研究只在 GB／北爱尔兰适用程序、真实产品和时间均需另核的范围下使用。冻结页保留原件 SHA、发布者、OGL v3.0、页面字节范围和显示文字坐标。程序候选的相关性和可答性均待核。 [HSE 标签说明](https://www.hse.gov.uk/pesticides/using-pesticides/general/understanding-the-product-label.htm) · [HSE 许可说明](https://www.hse.gov.uk/help/copyright.htm)

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/acquire_r2_hse_procedures.py --publish
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/run_r2_focused_pmc_review.py
```

专题 PMC 扩充针对 54 道普通缺证题，从前 11 波审计来源中复查作物和关键主题，得到 50 道题的 165 个新配对。其中 163 对通过模型处理门禁，沿用 Codex 盲审。来源侧索引只载原文，配对和试验查询单独保留。此阶段用于补足标注池，正式 Hit@5 仍需独立评测。

R4 扩充的 160 段来源已全部审核。终态共 545 道候选，其中 402 道一般研究题、143 道历史英国农药公告题，仍由四个维度覆盖。统一快照 `unified-candidates-cecc4f987795793b9c9b` 已通过实测加载。

## 2026-12-02 断点恢复

重新启动统一入口后，R3 沿用原 80,059 条已核准来源及同一工作库，最多同时运行两个各 24 条的请求包。每包原文、两个模型阶段、结果与去重写入均可单独恢复。两包的请求时间和真实回执存在重叠。通过单一事务写入，保持跨包问题唯一性。原模型和准入条件保持原版。

采集阶段在原冻结磁盘保护线以上，按顺序恢复原第 17–41 波中全部对象曾零数据传输的缺波。恢复写入保留原有网络尝试记录、冻结搜索和许可版本。第 17 波已实际取得新的元数据原件。进度记录位于 `data/interim/pmc-recover-disk-gaps-20261202-01/_status.json`。后续工作仍以每份来源实际权限和重新解析结果计算。

验证后的统一快照 `unified-candidates-7da68cb1b74c085a7378` 包含 425 条 R1 原文、702 条 R2 模型判定、1,715 条 R3 研究问答、545 道 R4 候选。第 16 波冻结 R1 台账有 837,247 条待语义审核候选，距百万候选尚差 162,753 条。正式检索、接地率和金标题目资格继续等待独立的核验依据。

## 发布门槛与继续采集

R3 达到 20,000 条模型支持记录后，工作者继续处理，直到已发布的问答通过边界检查和重载且达到 20,000 条。停止时记录该发布清单，重新核对报告、保留行与隔离文件的冻结绑定。研究候选数达标后，独立接地率仍单独核验。统一数据包在 R1 基线更新且等待合并复核结果时沿用上一快照，合并后再次发布。

第 12–16 波 R1 来源接入独立断点队列，37,470 条进入逐篇许可和原文核对前的范围。逐条准入后才参与模型复核，后续需合并回执与索引。第 17 波原件恢复得到 215 份元数据和 212 篇全文，初筛保留 2,712 条待语义复核片段。原波仍有 784 个连接失败和 1 个 HTTP 416，保留错误记录供后续补齐。第 18 波采集继续运行。

统一快照 `unified-candidates-790764da1d6859f809e0` 实测重载 454 条 R1 参考原文、861 条 R2 模型一致判定、1,751 条 R3 研究候选和 545 道 R4 候选。R2 的专题队列 163 对已全部复核。合并结果覆盖 72 道冻结问题，3 道有直接支持，另 32 道有部分支持。R3 的 1,751 条保留 2,879 个可定位引用。精确问题和来源族均未发现跨拆分冲突。

## 多个 PMC 复核队列合并发布

统一入口根据审计台账为新 PMC 波次冻结连续且互不重叠的复核区间。计划保存在运行目录 `_r1-pmc-review-cohorts.json`。后续审计扩展范围时从上次已分配的末波接续。审计快照回退或入口重启后沿用已分配区间。

`scripts/publish_r1_pmc_multiqueue.py` 按最新可用审计台账对照原文、来源许可和训练侧拆分，对每条通过复核的记录回放生成与独立提示的复核回执。逐队列核对应处理量，跨队列按原 ID 与规范化原文去重。发布前重新读取 JSONL，实测 BM25 索引成员并完成检索探针。登记时复查当前基线、审计版本和各队列的核对范围，避免较早作业结束后覆盖较新的发布包。

自动发布的 `r1-pmc-multiqueue-46c07196d0124ad75df9` 收录 466 条原文，包括基线的 401 条、第 1–11 波的 59 条与第 12–16 波的首批 6 条。统一包 `unified-candidates-515327f2e34b471a8325` 经复跑验证，四类产品全部可加载，2,327 个来源族中未出现跨拆分的同族或规范化问题冲突。后续批次仍由统一入口接续。R1 百万片段和正式的独立质量核验仍在进行。

## AGRIS 原始 XML 核对与全文发现

从第 16 波冻结台账选取全部 289,066 条 AGRIS 基线成员，按 `xml:id`、资源序号和 Unicode 字符跨度直接重放 588 个 XML 包，核对包版本、受限记录条款、保留族、摘要实质内容和已有逐用途许可。276,648 条通过已有本地研究元数据索引范围的约束，其中 79 条继承中文语言标签。12,418 条隔离，包括个体许可例外或未解事项、上下文不足及已有拆分和条件冲突。独立语义准确率待校准。训练、蒸馏、外部教师和再分发权限继续按 unknown 处理。 [FAO ODS 说明](https://www.fao.org/agris/agris-ods) · [FAO 下载页](https://www.fao.org/agris/download) · [FAO 使用政策](https://agris.fao.org/use_policy/en)

可按精确索引加载 `data/processed/r1-agris-source-replay/agris-replay-20261203-01/replay.sqlite`，用 `records.offset/size/line_sha` 定位冻结证据行，用 `package/xml_id/xml_ordinal` 回查 XML。记录分批入账，原件逐包在事务中核验，重启沿用已提交处理。 `reconcile_agris_doi_discovery.py` 在相同范围核对 103,042 个 DOI，其中 266 个已观察到本地 PMC 候选，102,776 个进入公开全文元数据发现清单，现阶段查找清单不授予全文用途。此分流随新盘点与拆分审计联动重建。

`scripts/locate_agris_pmc_originals.py` 下载并登记公开的 PMC 标识符表，在本机匹配 DOI 和按校验和固定的 S3 元数据版本。102,776 个 DOI 中，2,486 个新增版本进入逐篇许可核对，1,745 个已归档或在原 PMC 队列，430 个需更新版本证据，98,115 个在此次 PMC 标识符快照中未找到。查找过程未将 DOI 清单发送到查询接口。 [官方 PMC 标识符表](https://pmc.ncbi.nlm.nih.gov/tools/ftp/) · [官方 S3 取件与版本说明](https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/)

统一入口为新来源安排 `scripts/run_agris_pmc_originals.py` 的独立批次。首批由固定哈希顺序选择 24 个 PMCID，全部元数据的 DOI 与发现结果一致。取得并验证 14 篇 XML，12 篇通过逐篇许可和正文范围规则，发布 291 条可加载的本地研究索引候选，另有 190 条隔离。首批一篇未取得的原件保留传输失败证据。该索引仍待进入统一拆分审计和语义质量复核。

`scripts/run_agris_pmc_series.py` 核对并接续两批各 24 个成员的原始验证结果，将剩余 2,438 个冻结版本按最多 120 个分批采集。完成的批次通过原件校验与许可记录续跑，源端校验和不符进入原采集器的失败台账。在原磁盘保护线达到可用要求后恢复未完成工作。

`scripts/extend_agris_pmc_split_audit.py` 重放已发布批次的原件、跨度、机器筛查和本地索引许可，按当前冻结拆分扩展全局关系图。基线已有词面边继续使用，补核所有涉及新增文本的词面关系，再按 DOI、来源族、拆分组、精确文本和词面边检查全部连通组。两批合计 586 条已核对，520 条进入语义复核范围，66 条继续隔离。新增的跨集关系使一条原基线记录进入排除表。检查当前统一包四个产品均未发现这条记录或其来源族。新增片段仍需语义复核才进入对应的数据产品。

`scripts/run_r1_agris_pmc_review.py` 以逐批冻结的原件、拆分图和许可清单接续两阶段订阅模型审核。首两批从 520 条中去掉 5 条精确或词面重复，并在逐篇许可及原文重放中隔离 27 条，剩余 488 条进入模型审核队列。`scripts/publish_r1_agris_reference.py` 重放模型回执与现行拆分，重新构建并实测物理索引。首批 8 条通过的研究用途原文已合入 `unified-candidates-a970cf0d8a758588c5de`，该数据包实测全量加载 R1 1,149 条、R2 861 条、R3 2,490 条和 R4 545 道。后续批次保持独立冻结和断点，更新期间保留已验证的统一包。

## AGRIS 原件失败恢复与新版库存

统一入口接续已发布批次的原件校验失败。回查同一官方对象的版本路径、整对象校验和和更新时间，冻结新的来源回执，再执行原有 DOI、XML 与逐篇许可校验。首轮 7 个失败对象的元数据全部重验，取得 3 篇原始 XML。其中 2 篇取得本地研究索引准入，物理索引重载 48 条。另有 61 条在原许可与正文规则中隔离。

用 2026-12-02 官方 S3 清单的 11 个校验分片重查 430 个缺少版本依据的标识符。此次 430 个均未匹配，7 个已知对照均匹配。管理程序为未来已发布批次保留独立恢复和审计入口。当前扩展拆分审计核对 2,119 条，筛选后有 1,710 条候选，包含本次恢复增加的 36 条。后续进入语义审核。 [PMC 官方版本说明](https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/)
