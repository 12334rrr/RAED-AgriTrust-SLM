# 全球扩源与统一处理提示词的核查依据

日期：2026-10-24，Asia/Shanghai。Git起点`7615e97`。用户本轮要求解释为何停止、是否数据已达标、百度/维基及国际源是否都取得，并交付完成数据阶段的提示词。本轮编制[数据专用执行提示词](../../prompts/GLOBAL_AGRICULTURAL_DATA_ACQUISITION_AND_UNIFICATION.zh-CN.md)，没有启动新一轮原始数据下载、账号申请、教师生成或训练。

## 当前事实与范围修正

上一轮完成小批工程闭环后收尾，没有继续全球扩源。这只能作为阶段工程交付，不能当数据阶段或课题完成；本轮据用户反馈明确下一位执行助手不能以1文件、100网页、READY或候选数量为终点。

当前全库稳定计数仍为1,106,393输入、1,103,392规范、271,094候选；v2自动池254,241检索片段、179,078普通QA、1,249规则证据QA、500自动评测、教师0。冻结v1的R1/R3/R4为0，尚未达到项目数据要求。旧自动池诊断Hit@5=0.0588不是独立人工验收结果。100万合格知识、2万合格蒸馏和500独立安全题是不同目标，不能相加或相互代替。

本轮实际只读检查：

- `data/raw/external/wikipedia`不存在；扫描data/raw中名称含wiki/baike/baidu的文件为0。因此没有本机完整维基/百度原件的取得证据；不据此推断全球没有这些数据或其他未授权目录中不存在。
- `data/fulltext`与`data/interim/acquire-20261011-01`不存在。DOAJ/OpenAlex的旧机报告所列元数据、缓存与全文没有被本轮找回，不能把旧数字算本机持有。
- 原全库READY仍为ready，以上自动池数量一致；它没有表示正式课题通过。
- 上轮来源恢复为88/1,242个AGRIS文件，尚缺1,154；100网页整改后的75候选属于旧原件重处理，不能与旧全库求和。
- 原始申请书和docs/application/仍是未跟踪用户材料，保留原样。

用户扩大数据规模的意图落实为广泛来源发现、原始资产保存、后续统一、分波次持续扩量。统一采用共同身份/来源/许可/版本外层和类型化载荷，防止将表格、统计观测、图像和QA全部扁平化成同义的text。农业相关范围广泛，不把南疆核心覆盖当作排除其他地区和作物的硬限制。

## 当前脚本的实际问题线索

读取download_zhwiki.py、filter_zhwiki_agri.py、crawl_doaj.py、download_openalex.py以及统一契约和前轮实现文档。

1. 维基下载脚本固定`20261001`及旧转储路径，`while True`重试，直接写目标路径，Range未用强版本验证；需要重新核实快照、单实例实现和checksum。文件名/注释写“单实例”不等于锁已实现。
2. 维基SQL读取假定INSERT头后每行元组，不能直接认为兼容实际extended INSERT或所选版本categorylinks结构。提示词要求真实SQL/XML对照与显式schema。
3. DOAJ脚本说明存在文章许可缺失时使用期刊许可的规则，不应无条件用于全部正文/训练用途。
4. OpenAlex脚本保留旧mailto固定速率说明，并从固定相对地址读取旧DOI清单；当前认证、分页及实际输入都需重核。
5. 统一管线已支持selected_paths和新疆正文profile，不代表支持百科、JATS、PDF和各类国际结构化数据。新类型接口在提示词中标为待实现契约，未冒称现有命令。
6. 现有看板登记白名单未覆盖任意压缩包/栅格；提示词要求补文件级元数据及真实派生预览，不把下载但不可见的资产隐藏。

这些是代码阅读发现的执行前风险，本轮没有修复代码或跑获取集成测试。新提示词要求未来先修复并验证，再扩量；不能把本次提示词交付叫数据已获取。

## 官方来源复核

|来源|本轮网页核实结论|对提示词的影响|
|---|---|---|
|[MediaWiki Content File Exports](https://wikitech.wikimedia.org/wiki/MediaWiki_Content_File_Exports)|官方提供新的内容导出，区分current/history与完整分片校验|选择实际完成的当前版本、manifest和checksum；不凭历史路径猜完整性|
|[旧内容转储迁移说明](https://wikitech.wikimedia.org/wiki/Legacy_content_dumps_sunset)|2026-10发布了分阶段迁移计划，涉及特定旧内容转储；不是宣布所有旧文件立即失效|执行时查所选转储类型；不声称脚本中的pages-articles-multistream已被同一公告全部停用|
|[Wikimedia条款](https://foundation.wikimedia.org/wiki/Terms_of_Use?useformat=mobile)|文本复用存在署名/相同方式共享义务，媒体/例外按自身权利|逐类型登记，Wikidata与Wikipedia许可不混用|
|[Wikidata许可](https://www.wikidata.org/wiki/Wikidata:Licensing)|结构化数据许可有专门政策|实体/关系独立类型与计数，不套给百科正文|
|[百度百科用户协议](https://wapbaike.baidu.com/item/%E7%99%BE%E5%BA%A6%E7%99%BE%E7%A7%91%E7%94%A8%E6%88%B7%E5%8D%8F%E8%AE%AE)、[百度知识产权声明](https://m.baidu.com/usrprofile?action=agreement&page=copy)|有内容权利与自动获取限制，未查到适用于本项目的开放全量采集/训练授权|不推定可批量抓取；列条目发现、授权或获准离线导入支路，其他开放源继续|
|[DOAJ条款](https://doaj.org/terms/)、[公共dump说明](https://doaj.org/docs/public-data-dump/)|元数据与其他站点/出版方内容不同；dump按个案提供，CSV等有其他入口|逐篇全文权利；申请未批准时不冒称拿到全量dump|
|[OpenAlex认证](https://help.openalex.org/api/authentication/)|区分无key基本查询与需要认证的规模/cursor分页，并有预算与激活状态|不沿用仅加mailto无限跑；不自动注册/发送邮件或假造邮箱|
|[PMC OA子集](https://pmc.ncbi.nlm.nih.gov/tools/openftlist/)|并非全PMC可复用；官方限定自动取得服务且逐文章许可不同|选择符合用途的农业子集和允许通道，不做普通网页全站镜像|
|[FAO统计数据库条款](https://www.fao.org/contact-us/terms/db-terms-of-use/en)|统计数据默认规则及额外条件、例外另有说明|不套给AGRIS或关联全文；统计行不变成R1知识量|
|[Zenodo开发者文档](https://developers.zenodo.org/)、[许可说明](https://help.zenodo.org/docs/deposit/describe-records/licenses/)|可查询公开记录、文件和许可，文件内容仍按实际许可|仓库作为发现/获取渠道，不把公开等同于所有用途获准|
|[USDA Ag Data Commons入口](https://data.nal.usda.gov/)|官方页面说明查阅/下载与提交账号用途分开|列为国际农业数据渠道，仍逐对象核验|

CGSpace页面本次网页工具429、GBIF条款页403，没有重试绕过，也没有据此判定所有相关资产不可访问。Crossref根接口重定向Swagger说明页；本次没有测试查询吞吐。其他来源族（各国extension、农药登记、观测和仓库）在提示词中是需执行时核验的候选目录，不是本轮逐项下载/许可批准清单。非官方搜索结果没有作为技术实现或许可判断依据。

## 文档交付与验证边界

新增数据专用提示词，包含全球来源族目录、百科具体支路、持续队列、资源/退避/校验、旧入口修复、共同外层和类型载荷、全局去重/拆分、用途分流、真实非空消费、分波次扩量与结束条件。给全项目提示词和文档中心增加导航，不修改冻结协议、数据权限、旧会话对象或原申请材料。

本轮只做文档、链接与结构/口径检查、实际本地只读盘点和证据verify-all；不因文档任务重跑无关训练、GPU或整个数据清洗。验证结果另存同名validation.json。按会话协议新建manifest并正常提交、推送既有私有SSH远端；原件、缓存与数据正文不进入Git。
