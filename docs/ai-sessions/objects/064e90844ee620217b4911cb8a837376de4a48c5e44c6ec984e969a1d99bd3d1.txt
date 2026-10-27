# 持续目标接续：数据、执行、失败与验证

2026-10-27，Asia/Shanghai；归档前Git基线`b48828f`。本轮是既有持续目标的自动接续，没有新人工范围变更。用户既有要求摘要：持续尝试国际农业合法公开来源，真实获取/统一消费，至少100万合格唯一片段与数据阶段可核查条件，其他科研指标保持真实。上一轮分类progress；本轮实际新增原件、统计消费和已激活工程索引，也为progress，目标未完成。

本记录只保存可见请求摘要、关键决策、命令、结果与限制；未取得客户端正式完整导出，不声称自动捕获全部历史，不保存隐式思维链。

## 政策、状态与完成内容

已遵循`.claude/CLAUDE.md`、requirements、README、architecture、会话协议和既有整改/自动发布路径。保留用户申请材料；原文、统计明细、SQLite、活动部分输出、转移头和临时文件留本机。没有新增费用、外部教师/embedding、GPU租赁、训练、公开上传、消息或定时任务，也没有新人工审批前置。

当前统一工程索引**808265**、18个冻结叶输入，比777119净增31146；不是100万合格验收。两份新增逐篇许可索引为PMC持续04的15026（582个原文）与南疆定向16120（475个原文），全部原文span/ID/hash和实际索引独立复核。南疆825元数据/694全文/694正文预检都是真实完成；各阶段及旧/新版本不相加。全局808867输入移出498比较重复、隔离104种跨拆分闭包文本，v4独立原文字段/闭包/全实际ID审核通过后原子激活。中英实际API各5结果，不当独立Hit@5。

808265全部行的同协议词面审核得到同文档南疆/棉花97、小麦76、林果61、设施蔬菜14；已知QA分别6/0/4/0。固定v2词表误检/漏检与条件归属未校准，不能称真实农技覆盖充分，词表仍需独立新版本改进。

World Bank49农业目录条目按实际source ID逐一尝试，37个完整序列635196统计行，其中392299非空、242897null、116424汇总地区行；这些单位不累计为知识。15060行缺三字母字段，保留原始ID并命名空间分开，不填造ISO代码。独立全635196行重建、73原件SHA/字节、原值词元/单位/身份/定位与实际成功attempt时间审核通过。剩12历史库标准查询错误；合法公开source/concepts/Version接口确认4维和142唯一版本ID（198904—202607），Version-aware历史数据仍待取，不标永久不可获取或全World Bank完成。

USDA官方指南/政策已保存；门户HTML和Figshare文档域的本机403分别停止，未绕过。独立公开OAI API成功200，从实际Ag Data Commons/portal_1059选择元数据。集合发现190页5700标识后超时，仅是部分公共集合目录。USDA记录旧父进程48页后超时并已退出，先冻结v1再v2显式验证旧租约释放、重放原件并按同一分页队列/原预算退避继续；不重下载48页，不绕过401/403。检查点5910目录标识继续增长，尚不等于文件或知识已获。元数据数量只读观察器无网络请求，向既有看板提供真实标识数。

详细量、来源URL、边界、故障和接续见`docs/research/global-source-consumption-20261027-02/progress.md`与`checkpoint.json`。

## 命令与实际状态

Python环境：`PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python`。所有探针/日志/启动记录均在`data/interim/global-source-consumption-20261027-02/`。

- `scripts/harvest_figshare_oai.py --config configs/acquisition/global-expansion-20261024/figshare-oai-public-sets-20261027.json --run-id global-figshare-oai-sets-20261027-01`：190已验证页后第190页读超时，partial保留；不能宣称全集合。
- `scripts/harvest_figshare_oai.py --config configs/acquisition/global-expansion-20261024/usda-agdata-oai-records-20261027.json --run-id global-usda-agdata-oai-records-20261027-01`：48已处理页后读超时，原父PID79635已退出。
- `scripts/harvest_figshare_oai.py --config configs/acquisition/global-expansion-20261024/usda-agdata-oai-recovery-20261027.json --run-id global-usda-agdata-oai-records-20261027-02`：v2恢复已实际运行，父86544/OS租约确认live；旧成功原件重放，失败页同队列按退避恢复，后续公开元数据持续取得。令牌是编码后的不透明数据，不作为URL/命令执行；访问拒绝、协议错误和身份变化不得伪装完成。当前每轮总页预算1000，若达到而未到终端令牌必须保留partial，后续需显式剩余分区/新版本，不能原样盲目重跑。
- `scripts/harvest_worldbank_agriculture.py --config configs/acquisition/global-expansion-20261024/worldbank-agriculture-series-v2-20261027.json --run-id global-worldbank-agriculture-20261027-02`：完成37/49，635196整序列导出。源v1的21个已验证队列按计划/spec、download许可、SHA/字节复用；不重复取得旧原件。其余12个标准API错误保留。
- World Bank前置与历史维度计划分别为`worldbank-topics`、`worldbank-agriculture-catalog`、`worldbank-archive-metadata`、`worldbank-archive-concepts`、`worldbank-archive-versions`的20261027配置。HTTP200/JSON错误与有效数据分开；单数concept路径404保留，复数合法路径成功；不将404当授权问题，也不绕过401/403。
- `_audit_worldbank_observations.py --run global-worldbank-agriculture-20261027-02 --config configs/acquisition/global-expansion-20261024/worldbank-agriculture-series-v2-20261027.json --output docs/research/global-source-consumption-20261027-02/worldbank-reference-audit.json`：全635196行通过，原件73，源下载receipt明细保留在隔离区，Git只有报告/hash。该独立脚本不用生产投影函数。
- `data/interim/global-index-20261026-01/_audit_article_release.py --run global-pmc-continuation-20261027-04-licensed-v2-index --output docs/research/global-source-consumption-20261027-02/pmc04-reference-audit.json`：15026全span/582原件通过。南疆同脚本以其实际leaf和新报告参数执行，16120/475通过。
- `_follow_south_union.py`已实际运行，不重启南疆源；看到完成leaf后审核原文，再生成`consolidated-south-followup-20261027.json`及完整argv，调用`scripts/publish_canonical_index.py --config configs/acquisition/global-expansion-20261024/consolidated-south-followup-20261027.json --run-id global-consolidated-south-followup-20261027-01-index --expected-active-run global-consolidated-pmc-followup-20261027-01-index --audit-output docs/research/global-source-consumption-20261027-02/south-union-audit.json`。实际构建/独立审核/激活均成功；原指针竞争检查保留，不覆盖别人的新版本。父94140及发布子99533实际终态。
- `scripts/audit_core_coverage.py --run-id global-core-coverage-20261027-05 --input-run global-consolidated-south-followup-20261027-01-index`：全部行词面盘点完成，未测语义/事实覆盖。
- `_query_current.py`实际HTTP `/api/global-index`中英各5项；`/api/acquisition`读到808265、635196统计行和实时目录标识数。没有新增网页布局或浏览器截图验证声明。

## 实施错误、治理及测试

World Bank v1收尾路径误用Path下标导致回归3错；该任务在未先检查测试结果时被启动，是本轮失误。确认确定性失败后，冻结v1源码/配置，SIGTERM仅该已知损坏的父82041，正在转移的子83971保留自行完成；已验证其后两PID均消失。原件、尝试和部分文件保留，其他健康源没有中断。修正路径及真实缺countryiso3code情形后，新v2 run恢复；没有原地改写旧运行或依年龄/观察超时杀健康任务。

当前完整回归**569通过**，见`_tests-recovery.log`和`validation.json`；包括数值词元/null、缺代码命名空间、原source校验、重复不灌数、缓存不重下载、403停止后续同主机、错误/超限JSON不发布、OAI已验证重放/活跃租约不能恢复。v1/v2各源码hash、早期失败状态在独立immutable session保存。测试是工程验证，不是专家事实审核或研究指标。

复用既有系统curl8.7.1是可选来源专用传输，没有安装/分发新二进制；官方源码tag/许可和准确本机版本/二进制SHA已核查，登记在dependencies/NOTICE。每计划限定World Bank公开JSON单主机，禁curlrc/重定向/auth/insecure选项，原Queue尝试/退避/拒绝/资源/原件登记门禁保留。原Python SSL EOF是运输失败，未将401/403当切换客户端理由。所有对应下游未审用途仍隔离。

原始登记检查点39136项，Git基线33560项为完全不变前缀，全部观察项字节/mtime一致；不是重哈希全部raw或语义合格证明，后台后续可追加。初次显式暂存72路径，49JSON/根白名单/禁止路径/有限凭据扫描/diff检查通过；原件/数据库/活动partial/lock/用户申请书均未暂存，旧生成的Windows通用reproduction模板也不当真实复现入口。检查摘要在本轮interim，main快照后重复检查。

## 仍未完成与交付

R1百万合格未证明；R2独立85%未测；R3真实合格蒸馏0；R4正式独立评测未证明；学生和单48GB实测未执行。不得用统计数、metadata、候选、普通QA或测试替代验收。继续公开元数据/附件、历史Version、后续PMC/维基/英国正文消费、逐用途许可/条件/语义与事实校准。缺字段/权利隔离而不阻塞其他合法支路，没有新人工确认要求。

本轮之后先观察已知活跃OS租约/实际PID，勿按旧日志年龄重复启动；数据/代码完成标志与hash为准。创建本轮新immutable manifest、verify-all，再普通commit和已授权SSH push。此记录先于后续归档/推送冻结，最终SHA与结果以实际CLI输出和包含manifest的Git提交定位，不能自包含或预称已推送。
