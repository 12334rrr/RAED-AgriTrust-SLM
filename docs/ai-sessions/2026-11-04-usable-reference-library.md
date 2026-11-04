# 将已有数据发布为实际可读、可检索的资料

2026-11-04；归档前基线f07d7ca。可见请求与执行摘要，不是客户端完整聊天导出，不保存隐式思维链。

用户回贴上一轮状态说明后原话要求：“进行实现将目前的一定的数据放到实际能够使用的数据 目前本地储存这么多数据却一条实际的可以使用查看的都没有”。沿用数据优先授权；用户已明确暂无真实专家和48GB显卡，不重复询问、不做完整训练/系统验收。本轮不是再写计划或把候选一律改名合格。

本轮检查Git干净、指定SSH远端、活动语料及原文角色/标题/完整性指针、磁盘剩余约186GiB、看板PID7791；读取共享规则、要求/架构、README和最近会话/稳定审计。没有新增依赖、外部下载、付费API、教师生成或GPU费用，没有改.env或用途许可。工作文件全部进入data/interim/usable-data-20261104-01/_*。

## 实际结果

最终local-reference-20261104-04：12,276条、365篇，中文54/英文12,222；真实正文records.jsonl 83,140,387字节，SHA256 0a7273aaa2b24f20983fed02c9e565a19e274f406ad6d2aabe7cb2c36fcef436。accepted-ids逐条绑定原父payload、源跨度、有效许可与自动用途；excluded逐条记录15,719个未进入本批的当前成员。来源2批当前候选共27,995，未缩成课题总体范围，也不与历史版本相加。

实际可用入口http://127.0.0.1:8767/library，旧主页增加明显入口，README修正旧8765链接和指向空出口的查询示例。新页面打开即显示正文，可搜索/语言筛选/分页、读同篇已发布段落及缺口、查看作者/许可/版本/原件位置和SHA、单条JSON及全批JSONL本机下载。页面首屏根据实际截图压缩留白，确保直接看见正文。没有来源未知raw直接进入演示索引或生成处方。

资料资格为accepted_auto，本机文献阅读、引用和检索实验。复用ADR-0006自动审核身份，human_review_performed=false；原文保真与阅读规则不证明事实必真或现行农艺适用。train/distill/redistribute/external_teacher均不因这次发布开放，R1–R4未宣布完成。

## 处理与保留的中间结果

旧入口真实HTTP分页8.627秒、搜索13.646秒，首页混合历史正式0和当前百万工程量。新库从已有wiki-selected-prose-v3和licensed-article-v2派生，非空JSONL/SQLite上下文/实际BM25四分片索引独立服务；成员在语言过滤、N/DF/均长和打分前确定，保留完整匹配分页，不以每片top64池冒称全部。

01版56条/23篇，真实通过，但有16,571个PMC被初版适配器误挡。实查入库records.payload仍unassigned/rights_review，已有split_groups和后续自动许可侧表保存有效决策；不是这些全文都无许可或都是评测。修复前建立2026-11-04-reference-parent-adapter不可变会话（6对象）。随后复用原final_record重建拆分、AutoLedger重算有效decision_ref并逐项匹配冻结chunk，原parent payload不变。真实未知权限、源文变化、test/dev或765个预留评测来源族仍不能放行。

02版13,275条/400篇；实际GUI发现“农业气象”是同名电视栏目，03新配置剔除为13,274/399。逐项AI审阅全部399标题发现irrigation混入鼻腔/牙科/手术冲洗，及部分临床或工业范围，34篇不进入本批；04明确冻结保留标题，最终12,276/365，较03移出998条，非事实错误一概判定。topic-review.json如实标AI标题范围复核、非专家/全文事实复核；最终365题名与被排除34标题交集0。01–03保留，不覆写run；相应3个配置保留。

构建命令真实依次执行scripts/reference_library.py build，run-id local-reference-20261104-01/02/03/04；01/02使用configs/data/local-reference-20261104-01.json，03使用02配置，04使用03配置，均--activate。每版构建均为非空资料发布并验证输入/输出/原件哈希及全部实际索引ID；04由最终CLI在验证通过后atomic_json激活。首版CLI使用普通写入，02结束后作原子刷新；当时旧服务未提供资料库API，不把首版写法称原子发布。当前MF及CLI、来源适配器代码均冻结。

正式代码reference_library.py与构建/校验/查询CLI，独立library.html/js/css及只读API；ADR-0024、数据卡/使用说明、metadata报告与统一release入口。所有原件/正文/索引/审核个人信息/临时日志留本地、不进Git；topic-review只含来源题名和范围结论。无新原件获取，原始扩展清单不变。

## 真实验证

- 项目解释器/opt/anaconda3/envs/raed-agritrust-migration/bin/python。PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src运行-m unittest discover -s tests -v，876项全通过，6.938秒；既有mwparserfromhell0.7.2兼容runtime，未跳过。10个新增测试覆盖旧父/新侧表重建、未知/过期权限、原文变动、测试族、高风险父源、缺文件/索引、过期视图、301结果全分页及语言先于打分约束。
- Node --check library.js通过；CLI顶层及build/verify/query的--help均0。最终query --query 育种 --language zh实际返回非空30匹配。
- 每版build都实际调用verify_release，04终态passed、12,276 actual indexed IDs与全部正文/ID/SQLite集合一致；所有源跨度/原件/自动用途复核。实际伪造输入SHA、缺依赖两个CLI负例退出1，原件未被改动。该验证器验证本机参考资料，不是未来完整正式R1–R4验收器。
- 从实际12,276条正文重新分词和标量计算BM25，独立于索引postings，中文育种/英文wheat/全语言soil的ID和分数一致。对应scope54/12,222/12,276，匹配30/3,746/1,823。这是工程评分验证，不是独立农业Hit@5，区间未测。
- 最终HTTP摘要200、正文分页0.0032秒、中英检索0.0075/0.0483秒、英文soil0.0196秒、上下文0.002秒；这些是单次热缓存探针，非压测/延迟保证。旧页有相同query的基线，只用于定位操作问题，不混成检索质量增益。导出12,276行/83,140,387字节与文件SHA完全一致，过期/缺失view和越界limit均400。
- CUA/IAB实际打开资料页面，中文育种、英文wheat、来源/许可/固定版本与上下文均可见，实际点击下载。最终文件保留/Users/wangchunbo/Downloads/local-reference-20261104-04.jsonl，经SHA/bytes/行数验证等于发布正文。02测试下载已在验证同SHA后移入本轮interim，避免Downloads混淆。截图保留_library-final-compact.jpg及_library-context.jpg，仅本地，Git记录绑定不提交图片/原文。资料标签记为deliverable保留。
- 验证原服务PID7791的项目/运行身份后正常重启为PID12512，仍127.0.0.1:8767、run rebuild-20261020-01-full；新API读取独立资料库指针。所有4构建均终结成功，没有后台生成/下载队列。

初期模块路径探索有“不存在”结果，随后以rg定位真实licensed_articles/ledger_v2/final_record；未以缺模块为由安装软件。主要质量误放和适配缺口按上述版本真实修复并保留，不隐藏旧报告。旧农药交付manifest绑定f07d7ca服务源码，复验需相应提交/冻结对象；其原件和7个处理MF未改，R2/R4指针未变。

## 剩余与归档

R1原文候选802,956、正式最终资格0；本机参考可用12,276另计，不是候选全部不合格。R2 24dev/48test构造候选、1,080待标、真实qrels0、Hit@5/CI未测。R3真实正式0、接地率/CI未测。R4当前460/4维/农药0、专家正式0。R1仍缺完整语义质量与正式资格/验收证据；R2/R4和接地校准所需真实专家无，R3教师/外发/预算门禁未满足。总目标与数据部分均未完成，不能设置complete；不再次向用户索取已明确不存在的专家/显卡。

最小下一步是在已经能使用的发布接口上补中文及其他来源、逐用途正式质量资格与真实评测证据，继续保持冻结与泄漏排除。当前交付不依赖后续训练或硬件。

提交前核对根白名单、diff/暂存路径、凭据模式、原件不入Git；以新session冻结本记录、代码/配置/报告/MF和审查元数据，再verify-all、提交并推送已授权私有SSH远端。最终提交和推送真实结果由终端输出及包含本会话MF的提交锚定，本文不自包含其最终SHA。
