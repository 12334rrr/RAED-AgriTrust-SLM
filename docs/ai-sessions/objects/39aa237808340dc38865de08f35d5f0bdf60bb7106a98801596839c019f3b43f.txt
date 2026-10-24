# 实施P0/P1与真实正文整改

日期：2026-10-24，Asia/Shanghai。归档前Git基线`1ad9926020fbaf44e3c9b02c7db8272cbd5d5843`，分支main，SSH origin保持`git@github.com:12334rrr/RAED-AgriTrust-SLM.git`。原始用户申请书及docs/application/未跟踪材料保持不变，不提交。

## 用户可见需求与范围

用户原话：“进行实现”。随消息提供《农业可信咨询小模型全项目实施提示词》，附件位于本机Codex attachments的已粘贴文本；其任务从P0盘点、P1获取/本地导入闭环开始，再依赖推进。用户提供的AGENTS要求完整遵循共享政策，数据和验收不夸大，每轮建立不可变证据。

AI执行摘要：实际完成本轮能运行的盘点、一个有界真实AGRIS恢复、100份本地网页统一处理/资格/自动分流/加载/看板闭环，并修复实查发现的站点正文污染及空数据发布缺陷。没有宣布全项目、模型训练或正式验收完成。本文件是可见需求、操作和简要决策摘要，不是完整客户端导出，不保存隐式思维链。

## 阅读与现场依据

读取项目政策、README、requirements、architecture、会话协议、ADR与检索/R4协议、统一数据契约、整改/自动清洗/权威获取提示词、最新版执行提示词和最近会话。核对申请书原件哈希并复用同哈希版本的本地提取件；新版主申请书与历史申请书不同，未替换。指南、早期课题源与编制依据对应版本不变。

原全库manifest仍匹配`a9f57fe6153826072aee3681f68f75083f571747b8dc5d97726a9a737f3204f0`；原v2 254,241自动检索片段不是正式R1。现场旧AGRIS 87文件哈希与计划一致；缺失1,155。新疆旧400网页、195农药公告及640 ADI行均由本机文件检查。data目录未发现DOAJ/OpenAlex命名缓存；没有假定迁移ZIP/挂载备份/GPU存在，没有读取无关项目源码或输出.env。

## 实际实现与结果

- scoped selected_paths及指定来源日志/台账输入，保持旧全库发现行为；选择批次输入守恒、去重split、用途门禁、原文哈希和完成标记范围明确。小批不复制旧KB映射或评测500题。
- 看板登记从固定批次重写改为显式--batch，增加dry-run、写锁、原子合并、幂等与缺文件报告、冻结漂移拒绝。原92条保留，新增101条；隔离名称显示但不改变原dataset身份。初始新XML临时行数误填1，命名空间解析后在交付前修正为2，未更改原92条。
- 真实GET AGRIS.ODS.AZC.xml，1请求/15秒超时/64KiB响应上限/失败即停/0元；下载2,122字节，XML可解析且SHA匹配历史。恢复88/1242，缺1154。仅2题录、0新增知识，元数据与全文权限不混用。
- 100份新疆旧网页先做旧解析对照01：102条输入/102规范/209候选。页面实查揭示导航和机构页脚导致领域误判。新增显式xinjiang-gov-article-v1，只取唯一闭合detail-content，原文span、元数据与完整原件保留；不回退全文。
- 初稿02因HTMLParser的offset属性与方法名冲突使100网页解析失败；测试揭示后改名为_absolute_offset，以新03重跑，不修改02。02保留并在报告中排除。早期测试命令未及时阻止后续诊断运行，此失败没有被当成质量改进。
- 最终03：102输入、86规范、75候选；网页输入27候选/5待审/58拒绝/10非文章或解析失败，另2题录。不是100篇合格农技规程，不把75加到209或旧全库数量上。
- data-unify→data-qualify→auto-release实际跑通。无合格语料时原索引抛错、report空检索结果访问None、零候选report缺字段均已修复。终态no_usable_data，知识/训练/自动评测均0；metadata_search确实可加载2条。没有假索引或通过必需角色的空文件。
- 本机看板127.0.0.1:8766运行03；实际HTTP验证原始XML2条、100网页隔离名称、规范详情到原件。CUA实际查看75候选/正式0、原始分页及隔离标签；截图仅留本地。看板可浏览193文件含92旧扩展对象，文案已区分于本批101文件。

## 来源、权限、外部依赖

本轮官方网页复核：https://www.fao.org/agris/download，元数据许可显示CC BY 3.0 IGO；旧文件头许可差异继续保留。实际下载https://agris.fao.org/ods/AGRIS.ODS.AZC.xml；没有将元数据许可推及关联文章。网页工具打不开AGRIS目录，但本机有界GET成功；新疆施肥示例页面网页工具超时，因此没有将网页工具错误当全部网络不可用。一次网页调用误写新疆路径，随后使用准确URL，错误结果未作为来源证据。

新疆用途未知，继续隔离；本轮没有新下载新疆页面、联系机构、注册、签约或许可升级。农药公告/ADI不是现行产品完整标签。没有获得专家或48GB GPU，没调用教师、外部embedding或模型训练，没改教师门禁。费用0仅指本轮，不把项目历史支出/承诺/获批预算填0。新增五栏预算与成果证明台账，未知用null。

R1正式缺口仍100万；R3 2万、R4 500/100农药均未形成，R2/R5/R6未测，R7口径待确认。图谱、200题、三阶段适配、场景验证和论文/专利任务没有被取消，按R/A矩阵保留依赖。下个可执行切口是精准农技正文/合法全文校准和完整标签导入，不继续无界抓新闻或按纯题录产量外推百万知识。

## 实际命令与验证

项目Python为`/opt/anaconda3/envs/raed-agritrust-migration/bin/python`，使用PYTHONPATH=src。

1. git status/log/remote/diff；原件和旧dataset_manifest哈希；恢复计划1,242条与实物对账并重算87份旧XML哈希；本地HTML/JSONL流式盘点。一次性检查与网络脚本/输出放data/interim/implementation-20261024-01/，未放根目录。
2. scripts/build_dashboard_raw_extensions.py --batch data/interim/implementation-20261024-01/_dashboard-batch.json：真实追加；最终--dry-run为0新增/101不变/0缺失。
3. data-unify --root . --config configs/acquisition/20261024/full.json --run-id acquisition-20261024-01-full；旧解析基线。data-unify --config configs/acquisition/20261024/full-article.json的02为失败诊断，03为修复后的最终版本。
4. 最终data-unify --root . --config configs/acquisition/20261024/full-article.json --run-id acquisition-20261024-03-full，退出0；对应data-qualify --config configs/acquisition/20261024/qualification-clean.json --run-id acquisition-20261024-03-qualification，退出0；auto-release --config configs/acquisition/20261024/release-clean.json --run-id acquisition-20261024-03-release，退出0，但数据角色状态明确no_usable_data。
5. 初轮01 auto-release在report的null访问报错；修复后重入只完成剩余report。02正文测试曾失败，改名后定向7项通过。最终python -m unittest discover -s tests -v为439项通过，9.243秒。测试夹具与研究实测分开。
6. verify_run重算03的26个输出文件，通过；原全库manifest不变；原92扩展登记逐对象一致；raw分页、metadata loader、record detail与浏览器检查通过。JS独立node --check因本机无node命令未执行成功，浏览器已实际加载执行修改后的页面；不为此安装依赖。
7. 根目录初次检查把既存、已忽略.workbuddy误列，按政策允许的本地工具状态排除后通过；没有移动或删除用户工具状态。Markdown链接/围栏、JSON、git diff --check通过。归档前verify-all通过48个manifest/269个对象。
8. 最终修复后未新增代码变更，仅补文档/台账/会话归档。测试日志、失败和成功运行均留本地。截图和本地证据哈希索引见本轮research目录。

## 归档、提交与复现

详见docs/research/implementation-20261024-01/acquisition-report.md、requirements-progress.md及inventory-and-validation.json。最终配置与脚本均已实际使用；02不作为当前数据结论。原申请书、网页正文、候选文件、数据库、模型和.env均排除Git。

本记录及代码、当前配置、结论报告通过record生成全新session `2026-10-24-acquisition-and-article-cleaning`，随后verify-all、暂存清单/凭据/diff/根目录检查，再正常commit及向既有私有SSH origin push。归档时不预填后续commit/push成功；实际结果由工具输出、最终回复和本session的Git历史锚点说明。旧manifest/objects不修改。无需用户重复确认常规工程操作；未执行任何对外消息、收费或公开发布。
