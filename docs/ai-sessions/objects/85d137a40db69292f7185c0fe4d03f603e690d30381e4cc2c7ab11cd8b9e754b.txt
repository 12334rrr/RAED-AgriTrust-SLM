# RAED-AgriTrust-SLM

农业可信咨询研究系统：数据获取与清洗、来源及用途审核、证据 QA、检索评测和本地数据看板。

当前已实现数据处理和自动发布闭环；学生模型训练、专家审核和课题验收尚未完成。

## 快速运行

Python 3.11–3.13；本机已配置的环境为 `raed-agritrust-migration`。

```bash
# 新电脑首次创建环境；本机已有环境时跳过这一行
conda env create -f infra/environments/macos-reproduction-minimal.yml
conda activate raed-agritrust-migration
bash scripts/start_data_dashboard.sh
```

主界面已整合当前统一语料、正文检索/JSON详情及获取进度。本机现有服务可直接进入[统一数据观测台](http://127.0.0.1:8767/)，旧获取页会转入同一界面。

打开 [本地看板](http://127.0.0.1:8765)。启动脚本默认读取 `rebuild-20261020-01-full`；可用 `--run-id RUN_ID --port 8766` 切换。Windows 启动方式见[看板指南](docs/data/dashboard.zh-CN.md)。

```bash
# 消费本机已完成的自动发布数据
PYTHONPATH=src python -m raed_agritrust.cli auto-release-query --run-id rebuild-20261020-01-release --query '水稻稻瘟病的症状' --top-k 5

# 验证代码和会话证据
PYTHONPATH=src python -m unittest discover -s tests -v
PYTHONPATH=src python -m raed_agritrust.cli verify-all --root .
```

Git 保存代码、配置、来源台账和报告。真实数据、索引、迁移包、密钥、`.env` 及原始申请材料保留在本地；单独克隆仓库后，需要按[迁移指南](docs/data/compact-reproduction.zh-CN.md)恢复材料，才能加载这些运行。测试使用合成工程夹具。

## 当前数据版本

最新结构整改检查点（2026-10-30）：**926,301个工程片段、35个冻结批次**已通过独立XML祖先遍历及完整选择/字段/原件/索引/逻辑SHA审核并实际激活。全量核查500,088个父记录，发现JATS段落内嵌表格/媒体绕过顶层位置排除，实际移出35,759个片段；原件及历史版本保留。新版本500,087父上下文，详情自动加载已入库上下文，长文连续分页、缺口显式保留；668项测试通过。新PMC叶发布前也已加入原XML结构闸门，第24波15,256叶片段完成原件审核，22—24三叶尚未全局合并。磁盘恢复后，第25波、25—26许可/结构消费者及ILRI余下7,092未尝试链接已实际接续；仍非百万合格R1。见[结构整改及接续证据](docs/research/qualification-closure-20261030-01/progress.md)。

此前统一消费检查点（2026-10-30）：**962,060个工程片段、35个冻结批次**已经独立全量审核、CAS激活及真实HTTP检索/上下文核对，较861,347净增100,713（新100,749，旧36个跨拆分成员隔离）。新全库词面审计覆盖962,096个预选择成员，4,960关系及完整成员闭包已经独立复算；1个潜在跨拆分簇36条已在完整35叶输入中实际隔离。649项回归通过；条件字段仍明确null/未校准，尚非百万合格R1或课题验收。该版现由上述结构整改版本替代，见[历史完整证据](docs/research/selected-expansion-20261030-01/progress.md)。

维基阅读核查（2026-10-30）：中英文8,403篇解析候选的45,080,136个正文字符已全量验证逐句/段阅读守恒；主界面加入正文、逐句/段、源码、结构字段切换，原始文件页补上解析入口，并区分归档完整与上游完整。647项回归通过；未增加合格知识计数。见[核查报告](docs/research/wiki-reading-20261030-01/progress.md)。

此前统一消费检查点（2026-10-30）：**861,347个工程片段、29个冻结批次**已完成独立全量选择/实际BM25成员/原字段/父记录与条件字段/逻辑语料SHA审核，并通过CAS激活。较801,220净增60,127：保留旧800,470、追加新60,877，750个旧冲突成员排除。中英文真实查询与全选择语料计算的BM25 oracle一致，仍不是独立农业Hit@5。条件字段缺失者保留null及原因，语言继承父标注并标未校准。完整上下文与原件审查接口已实测，642项回归通过；PMC第22波、20/21许可恢复、ILRI余下9,867未尝试详情继续，旧114失败未重试。仍未满足百万合格知识验收。见[视图说明与CLI](docs/data/selected-index-view.zh-CN.md)及[本轮证据](docs/research/selection-activation-20261030-01/progress.md)。

最新全批次修订检查点（2026-10-28）：**801,220个工程片段、25批次**已通过独立全字段/冻结来源族闭包/真实索引ID核对并激活。全部452,558个AGRIS输入完成边界盘点，4批次逐字守恒修订；相较903,202减少101,982，来源于去重、短摘要合并及残句边缘隔离，原件和旧索引保留。全部当前片段有本篇入库上下文，归档来源记录可单独审查；详情正文和数组不再被预览限制裁剪。**中英文维基8,403篇候选已真实结构化解析，失败0**，可从主界面“维基百科正文”查看源码、正文、表格/模板/引用；未展开结构明确标记，候选不计合格知识。625项回归通过。见[整改报告](docs/research/corpus-wiki-remediation-20261028-01/progress.md)和[查看/复现入口](docs/data/wiki-parser.zh-CN.md)。

后续质量与扩源检查点（2026-10-28）：当前801,220版词面审计及全部关系/成员闭包复核完成，**161个潜在跨拆分簇748条仍待实际整改**；顶层条件元数据未发布，不能据工程量宣布合格。PMC续波12—15的60,896叶片段已全部独立核对原JATS及真实索引ID，尚未加到当前统一库。ILRI目录14,192个观察详情URL经全页复核后，已启动全部URL的分批获取和完整字段解析；前三批75详情/44摘要已逐字段核对，仍为许可/质量隔离候选。634项回归通过，主界面获取页可见新进度。见[当前证据与接续入口](docs/research/global-quality-followup-20261028-01/progress.md)。

此前边界修订检查点（2026-10-28）：**903,202条工程片段、25批次**已激活。用户指出的AGRIS半句边界已核实为版面单换行误作句界；同5份原摘要由14片段修订为10片段，全部原XML/字符覆盖及新统一v4审核通过。此修订不等于全库质量验收；全库切块与维基解析整改继续。见[边界修订证据](docs/research/abstract-boundary-20261028-01/progress.md)。

此前稳定检查点（2026-10-28）：**903,206条工程片段、25个冻结批次**已实际建索引并激活，较887,714净增15,492。PMC续波11全部15,520原文位置及统一全字段/来源族闭包/真实索引ID核对通过；第12波及剩余160,239 ID接续执行。仍非百万合格知识或独立检索/课题验收。

英国7,186导出（6,936正文）与世界银行历史33,200,108统计行已全量独立原文核对；统计非空5,106,422、失败7分区仍保留，均不计知识。英文维基6,825记录/64,159候选仍未展开/获审。英国1,296指导页证据、国际文献分区和PMC续取继续；终态工作库无损冷存回收约63.35GiB，原始数据、观测导出和索引保留。详见[本轮报告及恢复入口](docs/research/global-completed-consumption-20261028-01/progress.md)。世界银行99个有导出类型查询及部分前缀跨查询核对去重，得到201,298个唯一文献ID，均为发现元数据。英国1,296指导候选的逐页版次用途审核已实装，原文/附件门户及未知用途继续分层；1,662个官方托管附件（声明约7.12GB）已实际开始获取。ILRI公开出版物目录与903,206片段词面近重复审核继续，589项回归通过。见[最新执行报告](docs/research/global-continuation-review-20261028-01/progress.md)。以下为保留的历史快照。

2026-10-27 继续执行：USDA目录解除旧1,000页预算断点，检查点11,680个目录标识；World Bank历史库142版本×12指标共1,704分区已启动，检查点完成100分区。202607版本12指标234,768行经独立全量核对均null，新增非空值0、知识0。原件登记清单超16MiB导致的原始文件页400已修复并实测200；完整回归575通过。现有808,265工程索引保持，正式数据目标未完成。见[本轮报告](docs/research/global-archive-assets-20261027-01/progress.md)。 同轮追加：USDA目录最终1,216页/12,156活动条目已全量独立核对；公开详情首条403后已停止该来源，附件0，见[完成/阻塞记录](docs/research/global-archive-assets-20261027-01/directory-completion.md)。

2026-10-20 本机复现：1,106,393 条输入、1,103,392 条规范记录、271,094 个候选片段。自动协议 v2 发布 254,241 个检索片段、179,078 条普通 QA、1,249 条证据 QA。AGRIS 计划尚缺 1,155 个文件；自动审核结果不等于专家验证或课题验收。

详见[复现报告](docs/research/2026-10-20-macos-reproduction.md)与[项目整合记录](docs/research/2026-10-20-project-consolidation.md)。旧电脑的 534 万输入保留为历史运行记录。

2026-10-24 获取/整改试点：恢复1份AGRIS文件（2条纯题录），本地100份新疆网页经正文提取复测形成75个隔离候选；新增正式知识、蒸馏及评测均为0。见[实测报告与运行入口](docs/research/implementation-20261024-01/acquisition-report.md)和[R/A需求矩阵](docs/research/implementation-20261024-01/requirements-progress.md)。该选择批次不替代上面的全库计数。

2026-10-24 全球扩源执行检查点：中文维基 current 全部3分片已校验（4.79 GB），中英文22分片队列、AGRIS恢复与PMC逐篇全文正在后台运行。首波432个原件形成80,988条规范记录、36,556个候选片段文本；其中111个研究全文片段通过v2逐篇许可与引用校验，已实际建索引。正式R1/R3/R4仍为0，数据阶段尚未完成。见[执行报告与恢复入口](docs/research/global-acquisition-20261024-01/acquisition-report.md)、[冻结检查点](docs/research/global-acquisition-20261024-01/checkpoint.json)与[实时获取看板](http://127.0.0.1:8767/acquisition)。

2026-10-25 持续扩源：FAOSTAT 69个数据集原件已完整取得，AGROVOC CORE 738万三元组已类型化解析；统计/词项不计R1。PMC扩展检索185,957个ID并连接完整每日版本库存，新增正文队列与CGSpace全目录/全文正在执行。目标保持active，数据阶段未达标；见[本轮报告与恢复入口](docs/research/global-expansion-20261024-01/acquisition-report.md)。

2026-10-25 规范化续跑：CGSpace目录已按UUID/分页入库，23份PDF的298页与原件/文字片段绑定，FAOSTAT69个归档全文件处理完成；982份AGRIS验证包的全量统一处理及172份不匹配旧哈希分发的新快照获取已启动。正式目标未达标，详见[执行报告](docs/research/global-normalization-20261025-01/progress.md)。

2026-10-26 数据核对：六份非空自动检索语料共283,833行，NFC及空白归并后283,778种文本；未完成最终语义去重/质量验收，不能计作百万合格库。R3蒸馏为0、正式独立R2/R4尚未证明。已恢复确认退出的处理断点，持续目标保持active；见[核验报告](docs/research/data-status-20261026-01/status.md)。

2026-10-26 AGRIS接续：982包的3,831,509条规范记录和1,045,022个候选片段已完成全量验证与导出，逐用途发布/索引构建仍在执行，尚不算百万合格库。172份当前版本已实际发布52,072个自动索引片段，并完成全部原始XML引用复核，见[追加完成报告](docs/research/catalog-recovery-20261026-01/current-completion.md)；PMC扩展第9波实际发布9,928个自动索引片段；目录及维基失败恢复继续，见[执行报告](docs/research/catalog-recovery-20261026-01/progress.md)。

2026-10-26 许可版本续跑：PMC第9波新版实际发布15,046个自动索引片段，全部原件位置/哈希和索引ID独立复核通过，替换最初9,928片段，净增5,118。9份指定有效版本工程语料共350,963种精确去重文本；全局语义去重、部分旧导出的来源族字段及独立质量验收仍缺，尚未满足百万要求。详见[本轮实查](docs/research/article-license-20261026-01/progress.md)。

2026-10-26 全量发布与旧库整改：AGRIS实际发布357,543片段并独立复核全部原XML引用；旧库补齐来源后再排除摘要权利例外等，当前索引231,718片段，已切换查询入口。四批PMC新版及国际全文恢复完成，10份本轮复核工程语料有686,843种精确文本，但尚非百万合格验收。见[本轮报告](docs/research/legacy-provenance-20261026-01/progress.md)。

2026-10-26 统一消费：11个冻结批次702,903行移出8条精确重复，形成702,895片段的实际统一索引并接通[本地检索](http://127.0.0.1:8767/acquisition)。独立来源/字段及全索引ID审计通过；仍为工程语料，不是百万合格验收。TEXT/PDF实际计数已纠正并补做空白页故障，新元数据审核继续，见[报告](docs/research/global-index-20261026-01/progress.md)。

2026-10-27 国际来源续跑：PMC第11批新版实际索引14,045片段并通过全部原文位置/哈希核对；维基22/22分片共51,399,999,254字节已校验，英文消费继续。英国GOV.UK食品与农业主题8页目录包含7,187个唯一页面，已启动正文分窗获取及隔离规范化；澳大利亚两个农业站点403如实记账。正式R1/R3/R4仍未验收，详见[本轮报告](docs/research/international-extension-20261027-01/progress.md)。

英国来源使用官方公开API，保留原始JSON及正文JSON指针；附件和外站链接另待调查。恢复本轮已运行的队列前先检查报告中的实际PID/OS租约，勿重复启动。新批次命令（必须另用新的run ID，并保留配置所引用的robots证据）：

```bash
PYTHONPATH=src python scripts/acquire_govuk_topic.py --config configs/acquisition/global-expansion-20261024/govuk-food-farming-20261027.json --run-id global-govuk-food-farming-20261027-02 --max-hours 24
```

该入口将正文保留在隔离区；通用OGL声明不能代替逐篇第三方例外、现行适用范围和用途审核。

2026-10-27 索引升级：12个冻结批次716,948行，经8条精确重复移出后，716,940片段已全部建索引并完成独立全量核验；看板当前查询入口已切换。中英文实际查询均返回5个可追溯结果，仍非独立Hit@5验收。全库词面近重复/拆分关系审计及后续PMC许可消费已启动，见[本轮接续](docs/research/global-near-duplicate-20261027-01/progress.md)与[ADR-0011](docs/adr/0011-global-lexical-near-duplicate-audit.md)。

全库词面关系审计入口（本轮已运行，另跑必须更换未使用的run ID）：

```bash
PYTHONPATH=src python scripts/audit_global_near_duplicates.py --config configs/acquisition/global-expansion-20261024/global-lexical-near-20261027.json --run-id global-lexical-near-20261027-02 --max-hours 24
```

该审计生成隔离侧表，保留原索引/冻结拆分；SimHash候选覆盖、词面相似、事实等价和正式知识资格分别报告。

本轮全量实测发现429条空白表现重复：716,940个物理索引记录按NFC/全部空白比较为716,511种文本，尚非百万合格验收。新增空白归并及完整冻结来源族冲突闭包版本已另起重建（[ADR-0012](docs/adr/0012-whitespace-canonicalization-and-conflict-closure.md)），未完成审核前保留当前索引；AGRIS补充18,447条已实际发布，另做原XML独立核对，未提前相加到当前统一数。

## 项目结构

```text
src/raed_agritrust/   系统实现：数据管线、检索、审核、发布、看板
tests/               自动化测试
configs/             管线配置与复现配置
scripts/             启动、获取、审计等工具
data/                数据、夹具与来源台账
docs/                系统文档、研究报告、协议与开发记录
infra/               环境和部署配置
experiments/         实验记录
prompts/             研究与执行提示词
outputs/             本地运行产物、日志和迁移备份
.github/             CI、贡献指南与安全说明
.claude/             Claude 项目规则
```

文档统一从[文档中心](docs/README.md)查阅；完整命令及历史说明见[详细参考](docs/guides/project-reference.md)。

[贡献指南](.github/CONTRIBUTING.md) · [安全说明](.github/SECURITY.md) · [权利与第三方声明](docs/compliance/NOTICE.md)

2026-10-27 空白整改完成：已激活716,408片段的严格空白归并/来源族冲突闭包索引，全部实际索引ID及独立选择审核通过；14,929条PMC正文故障恢复索引与18,447条AGRIS补充另做核验/合并，不提前混加。公开PMC剩余分区获取继续，最新状态见[本轮报告](docs/research/global-near-duplicate-20261027-01/progress.md)。
