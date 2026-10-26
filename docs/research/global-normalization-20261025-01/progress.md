# 全文定位、目录消费与AGRIS完整批次执行

日期：2026-10-25，Asia/Shanghai。基线`ca9b8aa`。上一目标轮次归类为**progress**：其提交及实际下载/规范化已改变权威状态。本轮继续原持续目标，未缩小100万合格唯一知识目标，未标记完成或阻塞。

数量冻结于[checkpoint.json](checkpoint.json)，实时状态见[本地看板](http://127.0.0.1:8767/acquisition)。进程日志、原件、SQLite和逐条正文留在本地；本文件及聚合清单不替代数据阶段/课题验收。

## 实际产物和消费

- 新完成的PMC第二波575篇全文已规范化，其中4,311个片段通过当前v2逐篇许可/质量规则并实际建入索引；另12,344个隔离。新索引IDs覆盖1.0，实际`wheat irrigation yield`查询返回5条结果。这是工程查询，不是独立R2测量，也不与旧索引数直接相加为全局合格库。
- CGSpace目录消费已启动：冻结点54,000个唯一作品元数据、540页已入SQLite。保留每个原始分页/序号/文件哈希、同UUID的每个不同元数据版本；许可发生冲突时不将其简单覆盖成最新允许值。题录始终不计R1。
- CGSpace新全文控制器按手册、推广材料、培训资料、factsheet、书籍等类型优先，逐项重取元数据和附件，首窗100项元数据、100份bundle和183份bitstream目录已取得，附件仍获取中。所有已观测版本均为精确CC-BY-4.0才入此下载支路，其他许可保留在目录侧，不冒充已审核全文。
- 首个小麦窗口23份PDF已全部完成隔离解析，共298页、995,485字符和91,145个文字片段。独立逐项复核全部23个原件哈希、全部页文件哈希、全部298个页ID以及所有片段范围，均通过。256页visitor文本与页面提取文本完全相同，42页明确非精确映射；原件、两种文本视图及原始PDF文本/用户矩阵全部保留。
- 真实页读取CLI已执行，先验证原PDF和页文件哈希，再校验页ID/文本/片段半开范围。矩阵不是已校准单词框；表格单元格、版式、OCR及咨询/训练用途均未通过，未把298页当合格知识或直接索引。后续完整全文窗口的PDF规范化watcher已实际启动。
- 两份仓库TEXT因NUL字符被严格纯文本入口拒绝。核对其完整响应长度和上游MD5后，另存**原始字节隔离资产**并登记看板，0次新增HTTP；分别保留72和71个NUL，不删除字符或降低文本门槛。旧失败结果不改。
- FAOSTAT首批69个数据集全部完成全文件解析和失败重试，0个失败；171,051,776条统计观测、171,075,799个包括代码表的总表行。20个与目录标称行数不符，保持隔离；不计R1。FDIQ重复代码表列名已按位置保留，各已发布数据库原字节不因聚合修订改变。

## AGRIS扩大执行与许可范围

旧恢复队列终态为982个验证成功、172个失败。172个全部是**旧迁移SHA256不匹配**，不是403/404或暂时超时；原worker/supervisor已退出，未仅凭旧锁文件误判运行。最新官方DCAT目录仍列全部1242个XML分发，其中172个在本地没有验证合格的final文件。

已建立173对象的新当前目录快照（1个DCAT目录、172个分发）并实际开始获取，冻结点115个对象已验证。新目录、新路径和新运行ID保留旧期望哈希及失败，不清空原expected hash后冒充旧版本恢复成功。当前分发未发布上游SHA；新分发完整读取、XML校验并冻结观测哈希。尚不能唯一证明字节差异是上游版本更替还是旧清单问题。

同时逐个核对已取得982个XML包头：全部为预期Dataset、找到BibliographicResource、明确CC-BY-4.0及metadata复用说明。FAO当前[专门ODS页](https://www.fao.org/agris/agris-ods)及[2024年发布说明](https://aims.fao.org/index.php/news/fao-releases-agris-open-data-set-enhance-global-access-agricultural-knowledge)同为CC BY4；[通用下载页](https://www.fao.org/agris/download)仍写CC BY3.0 IGO，两个证据版本均留存，不宣称旧页已撤销。ADR-0007限定具体包的title/description元数据范围，不放行关联全文、第三方材料或全部用途。

全部982份验证输入的统一规范化已实际启动（`global-agris-normalized-20261025-01`）。冻结旧完成快照作来源族/精确内容/段落及拆分约束，不修改已完成v1结果。来源层许可证据**不是**已执行的逐记录合格结论；纯题录、实质摘要、个体权利异常、语言/主题/风险和去重仍须处理。后续优先完成这批数据的v2实际消费和资格审计，不因新增其他下载源而放弃此步骤。

中文维基实际库存已扫描8,494,798页，选择1,578个未校准领域候选，正在规范化；原始wikitext未批准进入咨询索引。原PMC和扩展PMC全文波次、维基下载、新CGSpace全文/目录、新AGRIS获取与规范化仍有实际进程推进。

## 实际失败和修复

PDF第一轮23/23失败，原因为macOS对RLIMIT_DATA设置返回`current limit exceeds maximum limit`，尚未开始PDF解析。该失败运行和manifest保留。修复为不提高继承硬限制，接口不支持时如实记录，并保留受限解压流/页数/文本/片段、120秒子进程时限和观测RSS守卫；不声称这是容器隔离或严格硬内存沙箱。使用新运行ID在真实29页原件验证后，再完整执行23份PDF，最终23/23成功。

CGSpace控制器修复了403后仍把同host排队项当作需等待，以及到时限退出0会误报窗口处理完的问题；新窗口还要求实际消费manifest存在才记processed。旧已发布窗口冻结，补充单独失败audit列出两份NUL TEXT。目录license版本检查改为流式读取，避免单作品多版本全量列表。

未更改正在运行的`data_pipeline`核心文件；新PDF和目录模块独立，避免正在执行的维基/PMC/AGRIS规范化处理指纹漂移。AGRIS包装器恢复时复用原冻结baseline列表并核对源包/header绑定，已有状态必须走后端`--resume`，不因后来出现新完成快照而重定义旧拆分。

## 验证与复现

全套486个单元测试通过（`data/interim/global-normalization-20261025-01/_unit-tests-final.log`），随后目录流式变更的两个受影响测试再通过；新脚本compileall通过。真实完整PDF审计、页读取、第二波BM25查询、看板API和原件登记追加前缀检查均已实际执行。零教师、付费、外发通信；没有安装新包。可选PDF解析使用本机捆绑pypdf6.10.0（BSD-3-Clause），官方版本API/许可已核实并记入依赖台账；库源码树哈希绑定到产物，未复制或分发该依赖。

```bash
PYTHONPATH=src python scripts/query_pdf_page.py --manifest data/manifests/global-cgspace-pdf-pages-20261025-02/consumption.json --pdf-id 6dfd1b43-5fc0-4958-9ff8-3c1fe8a7715e --page 2
# 完整正在执行命令/PID见checkpoint，恢复前核对实际进程，避免重复启动。
python scripts/normalize_agris_snapshot.py --plan configs/acquisition/global-20261024/agris.json --header-audit data/interim/global-normalization-20261025-01/_agris-header-audit.json --run-id global-agris-normalized-20261025-01
```

仅克隆Git不包含原件、源探针、全量header审计或PDF页文件，需先按受控位置/固定URL/hash恢复。可选PDF的几何、语言和表格质量未校准；目录是活分页，不用初始总数证明全站瞬时完整。正式R1/R3/R4、专家/公开金标独立校准、模型训练与48GB实验仍未证明；没有新增人工签认前置任务，自动路线继续按已有协议执行。

固定数据阶段目标保持不变。下一步需要完成：982份AGRIS批次规范化和v2字段范围/摘要资格/全局去重split/真实索引消费；当前目录172份新快照后续完整规范化；CGSpace推广材料全文和页级引用/表格质量闭环；继续官方农技、现行农药标签及其他国家来源支路。没有证明全球农业数据穷尽，也没有宣布课题达标。
