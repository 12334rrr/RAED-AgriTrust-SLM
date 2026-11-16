# 农业数据来源与实物盘点 · 2026-11-16

## 已经取得了什么

本机 `data/raw/` 共 **112,886 个文件，95,802,059,461 字节**。把初次统一入库的清单与后续下载扩展清单按项目相对路径连接，再逐一读取有登记的原件并重算 SHA-256。两个清单覆盖 **112,683 个唯一文件，94,654,925,790 字节**，文件大小、mtime 与其各自清单一致，内容哈希全部一致。另有 **203 个未完成的 .part 文件，共 1,147,133,671 字节**。下文的“已取得”指这台机器的持有情况。在线来源的实时可达性、当前使用条款和农药登记有效期，仍须在实际使用时按地区、版本和日期复核。

| 盘点层次 | 文件数 | 解读 |
|---|---:|---|
| 后续原件登记 | 101,603 | 1,976 个展示名称、37 个 source_id，合计 93,751,409,211 字节。展示名称含运营批次和隔离标记 |
| 基座清单中的原件路径 | 11,272 | 其中主输入 11,071；另有说明、存档、原始支持材料等 201 个 |
| 基座主输入与扩展合并 | 112,487 | 两边重合 187 个路径。另有 196 个仅作支持文件的路径也有清单可核 |
| 两份清单以外 | 203 | AGRIS 172、PMC 16、CGSpace 9、GOV.UK 5、ILRI 1，全为部分下载。按队列对应版本恢复或保留失败记录 |

本轮核对了历史发现账、全球来源目录及两份分区调查、原始文件、两份登记清单，以及后续各用途发布证据。没有逐页做农业事实复判。原始文件、摘要、全文、片段和题目使用各自的计数单位。隔离标签可能嵌在不同展示字段里，部分文件同时具有多种用途，不能从文件名推定“可恢复多少知识”。[基座输入清单](../../data/interim/full-unification/rebuild-20261020-01-full/input_manifest.json) · [追加登记](../../data/manifests/dashboard-raw-extensions.json) · [送审包活动指针](../../data/manifests/active-expert-review-package.json)

## 哪些来源真正进入了当前百万送审包

按当前包 `report.json.by_cohort` 汇总工程片段，再独立对活动 R1 资格库的 `decisions` 按 cohort、state 做只读 SQL 分组。32 万量级的缺口需要新增能逐项验证的独立农业正文；不能把已有段落再拆一遍补齐。

| 冻结批次来源 | 包中片段 | 进入 R1 资格扫描 | 机器规则通过 | 下一步 |
|---|---:|---:|---:|---|
| PMC/JATS 研究全文 | 443,283 | 442,068 | 385,519 | 从本地已取得、尚未进入选择的唯一文章开始，按文章许可、正文结构、农学主题、表格/数学风险重放；实验观察须带原有条件 |
| FAO AGRIS 摘要 | 330,882 | 330,655 | 289,066 | 逐记录区分题录、开放元数据摘要、第三方摘要及外链全文；同一记录的版本合并，以原 XML 字段定位 |
| 早期混合库 legacy | 225,819 | 18,698 | 0 | 包内该批次逐篇 license 字段缺失；普通问答先做意图分析，原文候选回溯来源和许可；不得从平台名称推断授权 |
| Wiki 正文章节 | 11,429 | 11,424 | 7,817 | 按语言、版本、章节和署名/同方式共享要求核对；排除列表、书目、模板和跨语种同义副本 |
| 首波单独冻结的研究全文片段 | 111 | 111 | 111 | 保留独立批次键，核对与后续全文族的重合 |
| **合计** | **1,011,524** | **802,956** | **682,513** | 距机器规则的百万目标还差 **317,487**；严格正式 R1 为 **0** |

包内按冻结标签为英文 802,551、中文 208,973，其中有 207,117 条普通问答；不能用“中文行数”代表中文可检索原文的覆盖率。默认资格视图与本机专用消费包的分母也不同。[逐批工程汇总](../../data/processed/expert-review-package/expert-review-package-20261106-02/report.json) · [机器资格报告](../../data/processed/r1-auto-qualification/r1-auto-qualification-20261105-02/report.json) · [来源角色核查](evidence-roles-20261103-02/progress.md)

## 各类原件的用途与处理顺序

| 来源或数据集 | 实物与内容现状 | 对数据准备的处理 |
|---|---|---|
| PMC / Europe PMC | 有文章级原 XML、许可元数据、库存/检索 ID；扩展中 28,856 个全文对象、32,595 个元数据对象；同篇跨窗口/版本可能重合 | R1 优先核原文；本机另有 129,397 个正文训练段、5,453 篇文章的专用发布。本机训练许可仅施于该版已放行成员；论文结果按研究语境陈述。[段落发布](workbuddy-data-foundation-20261105-01/progress.md) |
| FAO AGRIS / AGROVOC / FAOSTAT | 三类资产分别是题录与摘要、术语与关系、统计归档。FAOSTAT 已取得 69 个数据集归档及清单，AGROVOC 已做三元组解析 | R1 仅取满足许可、信息量和出处的摘要正文；术语优先用于检索扩词及其专用定义训练集；统计保留指标/地区/时期/单位/缺值字段。不得按三元组/统计行数折算片段。[AGRIS](../../docs/data/agris-metadata-release.zh-CN.md) · [术语发布](../../docs/data/agrovoc-training.zh-CN.md) |
| Wikimedia | 中 3、英 19 个完整冻结分片，51,399,999,254 字节；只选出有据可查的农业章节 | 先核现有抽取范围、来源页/修订号、引用和许可，再采新版本；维基数字或农药操作不能单独作有效标签。[章节筛查](wiki-sections-20261103-05/progress.md) |
| CGIAR / CGSpace | 有作品目录、附件、PDF/文字层和已知 401 阻塞；扩展中的 7,363 个窗口资产同时含多种文件角色 | 优先选有单篇许可且含推广正文的作品，PDF 页码、表头、图注与正文分开；归并同一作品 PDF/TEXT 两种载体，受限作品保留阻塞。[消费记录](global-consumption-20261027-01/progress.md) |
| ILRI | 目录、公开详情与摘要；续批 02 冻结时 7,092 个预期 URL 取得 4,987 个，其中 2,534 有可提摘要，2,105 未取得 | 与 CGSpace 共享的 DOI/handle 先去重；检查逐项许可及记录完整性，出版目录或外链本身不能放行正文。[续批清单](../../data/manifests/global-ilri-detail-continuation-20261030-02/consumption.json) |
| 英国 GOV.UK | 7,187 个发现路径，7,186 条记录导出，6,936 有正文；另有 1,296 个指导页核对对象和 1,657 个登记的官方附件对象 | 按指导/新闻/公告及撤回状态分流。核 canonical、具体页面 OGL、第三方例外、适用地域、发布日期、正文版次；附件逐份核。[正文审核](global-completed-consumption-20261028-01/progress.md) |
| World Bank WDI / 文献 | 当前、历史时序与文献目录并存；历史统计 33,200,108 行，其中 5,106,422 有值；7 个分区失败。文献发现 ID 201,298，另有少量全文样本 | 统计用于有时间地域绑定的辅助事实；目录用作线索。仅将独立授权且通过文本/OCR核查的农业正文提给 R1。[历史统计](global-completed-consumption-20261028-01/progress.md) · [文献盘点](global-continuation-review-20261028-01/progress.md) |
| USDA Ag Data Commons / Figshare OAI | 选定分区已核对 1,216 页、12,156 个活动目录项；详情试取遇 403，附件取得 0 | 只用目录做发现及 DOI 比对，保留阻塞。数据目录条目与出版物全文分列。[分区终态](global-archive-assets-20261027-01/directory-completion.md) |
| 农业农村部、全国/地方农技、农业院校与海外推广机构等网页 | `discovered/` 有 57 个早期快照；其 `crawl/` 另有 61 个域的 10,910 个文件（下表逐登记可查）。新疆厅域 400 个文件已持有，早期整改选 100 页得到 75 个隔离候选 | 有针对性地优先处理高信息密度的中文栽培与病虫害技术正文；区分转载、部门公告、草案、过期方案、栏目的正文和导航。用原 URL/版本取回许可和适用地区。[新疆整改](implementation-20261024-01/acquisition-report.md) |
| 中国农药信息/公告、标准目录、NY/T 2874-2025、CropDP-KG | 已有公告 195 行、目录 435 行、CropDP 实体 3,523 行；ADI 原表 640 行经 PDF 重建有 654 个候选，16 个位图名及 638 个数值待进一步核对；国内完整有效标签仍缺 | 将登记号、现行完整标签、地区/有效期作为安全题主证；目录支持查找标准，ADI 保留其膳食暴露含义，病虫害实体只作待审词项。法规草案和外地转载分别标注。[ADI 修复](adi-repair-20261103-01/progress.md) · [登记资料核查](pesticide-evidence-20261104-01/progress.md) |
| 英国 HSE | 50 个登记详情页、84 个公告链接去重为 74 个公告原件；960 个字段与 640 个页面字面线索共 1,600 个复核目标 | 可从英国限定场景或缺证须澄清/拒答的场景开发 R4 候选；逐题核同产品/用途及版本，核对完整字段和数字，不把这些线索当作已合格题或国内标签。[HSE 证据](pesticide-evidence-20261104-01/progress.md) |
| Mxode 中文问答、AgriEval/AgriBench、AgMMU、The_Crop/CROP、LIVED、KrishokChat | 备有仓库快照/压缩件、HF 文件及 parquet；基座解析过 Mxode 927,864 行、AgriEval 18,282 行、CROP 5,045 行、LIVED 998 行等。有测试分区、双许可或上游题源待核 | 分离问答意图、训练、评测和支持资产；原有 benchmark 题目/答案/改写及其重复族排除训练和生产知识索引。有证据 QA 也不能当教师蒸馏。公开题库/官员参与过的数据不自动产生本项目金标。[逐库解析](full-unification/rebuild-20261020-01-full/report.zh-CN.md) |
| PEQQS / AgXQA | PEQQS 的 Zenodo 元数据和四个文件在本机，1,031 文档、40 主题，1,104 唯一关系覆盖 39 个主题，其中相关 404；AgXQA 为访问阻塞的线索 | PEQQS 用于评测侧协议调研及允许范围内的方法校准；未确认第三方摘要权利与相关性标签资格，无法直接作为正式农业咨询 Hit@5。AgXQA 保留访问状态。[核数与许可](usable-delivery-20261105-01/progress.md) |
| 许可凭据与项目自建材料 | 5 个开放许可版本/指导快照；另有评测问题、冻结关系池、派生训练/阅读材料与合成夹具 | 凭据用于回放许可；项目构造问题标出来源，切勿称农户实录；派生 SFT/CPT、审核包、导出/备份、测试夹具不构成新的上游。专用发布按其指针与分母消费。[数据基础台账](../../data/processed/data-foundation/data-foundation-20261105-01/rights-report.json) |

**权利判定的粒度。** 在 802,956 个资格成员的当前逐行台账里，`download=yes` 777,080、`index=yes` 701,158；`train / distill / redistribute / external_teacher` 行级均 unknown。另有源级 23,780 个决定（23,771 个唯一来源），其中 train 可用 26 个、distill 可用 26 个、external_teacher 可用 19 个。必须查同一条数据、用途、许可证明、版本/例外及权限有效性，不能把三个集合的大小视为交集。专用本机训练包使用独立放行台账。向外部模型提交前，还要满足模型具体服务条款、授权和教师门禁；模型审核无法授予权利。[逐用途报告](../../data/processed/data-foundation/data-foundation-20261105-01/rights-report.json)

## 原始目录逐项核对

路径均相对于 `data/raw/`；下列 33 个互斥存储分组覆盖全目录。基座主输入、扩展两个计数可能重叠。“两清单外”列仅统计两份清单（含基座的支持材料）都没有的文件。若一行三个登记数字均为 0，该行实物可能全部是基座明确标为支持或存档的文件。

| 存储目录或文件 | 实物个数 | 字节 | 基座主输入 | 扩展登记 | 两清单外 |
|---|---:|---:|---:|---:|---:|
| `AgMMU-AgMMU-d3b1204` | 16 | 48,862,388 | 1 | 0 | 0 |
| `AgMMU.tar.gz` | 1 | 13,565,102 | 0 | 0 | 0 |
| `AgriEval.tar.gz` | 1 | 3,960,639 | 0 | 0 | 0 |
| `LIVED.tar.gz` | 1 | 67,999 | 0 | 0 | 0 |
| `RenqiChen-The_Crop-bbc4707` | 130 | 2,265,261 | 0 | 0 | 0 |
| `The_Crop.tar.gz` | 1 | 1,736,859 | 0 | 0 | 0 |
| `YanPioneer-AgriEval-46f9280` | 17 | 11,574,298 | 4 | 0 | 0 |
| `compliance/open-license-training-20261105-01` | 5 | 198,159 | 0 | 5 | 0 |
| `discovered` | 57 | 4,270,824 | 57 | 0 | 0 |
| `discovered/crawl` | 10,910 | 519,971,941 | 10,910 | 100 | 0 |
| `external/agribench` | 3 | 676,213 | 0 | 1 | 0 |
| `external/agris_ods` | 1,425 | 11,487,080,307 | 87 | 1,243 | 172 |
| `external/agrovoc` | 1 | 74,107,876 | 0 | 1 | 0 |
| `external/cgspace` | 8,982 | 6,959,719,732 | 0 | 8,973 | 9 |
| `external/chinapesticide` | 1 | 173,235 | 0 | 1 | 0 |
| `external/cropdp-kg` | 8 | 8,296,426 | 0 | 1 | 0 |
| `external/faostat` | 70 | 1,522,981,033 | 0 | 70 | 0 |
| `external/figshare` | 1,407 | 40,667,799 | 0 | 1,407 | 0 |
| `external/govuk` | 10,159 | 7,389,587,067 | 0 | 10,154 | 5 |
| `external/hse` | 145 | 14,885,589 | 0 | 145 | 0 |
| `external/ilri` | 14,127 | 1,503,537,163 | 0 | 14,126 | 1 |
| `external/mxode-chinese-qa-afaf.parquet` | 1 | 172,426,479 | 1 | 0 | 0 |
| `external/openstd` | 1 | 107,621 | 0 | 1 | 0 |
| `external/peqqs-15631486-20261105-01` | 5 | 2,025,155 | 0 | 5 | 0 |
| `external/pmc` | 61,486 | 3,947,937,791 | 0 | 61,470 | 16 |
| `external/pmc-discovery` | 10 | 86,816 | 0 | 10 | 0 |
| `external/usda-agdata` | 2 | 93,387 | 0 | 2 | 0 |
| `external/wikipedia` | 22 | 51,399,999,254 | 0 | 22 | 0 |
| `external/worldbank` | 3,488 | 10,201,282,357 | 0 | 3,488 | 0 |
| `external/worldbank-documents` | 377 | 435,402,228 | 0 | 377 | 0 |
| `hf` | 17 | 33,102,806 | 7 | 0 | 0 |
| `llmlivestock-LIVED-42934b9` | 8 | 215,296 | 4 | 0 | 0 |
| `standards/aqsc` | 2 | 1,194,361 | 0 | 1 | 0 |

## 已登记但尚有访问或许可问题的来源

这份全球目录有 29 类。下表“状态”是目录登记当时的原值，表示那次探查的结果；在本地已持有的对象、后续来源级授权和新版消费进展见前两节。下载/检索/训练/蒸馏/再分发/外部教师六项分别核对。这里仅列该目录中明确为 yes 的用途，空集写“无”；未知用途待核。目录本身不能给所有资产批量放行。[29 类目录](../../data/manifests/global-expansion-20261024-01/source-catalog.json)

| 名称与来源入口 | 来源 ID | 目录状态 | 目录明确 yes | 当时的范围或阻塞 |
|---|---|---|---|---|
| 本机存量 | local | access_checked | 无 | 本仓库manifest与恢复计划 |
| [多语维基百科](<https://wikitech.wikimedia.org/wiki/MediaWiki_Content_File_Exports>) | wikipedia | access_checked | 无 | zh/en current 2026-10-01 |
| [Wikidata及教材](<https://www.wikidata.org/wiki/Wikidata:Licensing>) | wikidata | access_checked | 无 | CC0仅结构化实体 |
| [百度及商业百科](<https://m.baidu.com/usrprofile?action=agreement&page=copy>) | baidu | blocked_by_rights | 无 | 未取得本项目对应批量获取/训练许可；不抓取百科正文 |
| [FAO AGRIS](<https://www.fao.org/agris/download>) | agris | access_checked | 无 | 元数据与全文分开 |
| [FAO知识库](<https://knowledge.fao.org/>) | fao-knowledge | blocked_by_access | 无 | 逐文档许可 |
| [统计与水资源](<https://www.fao.org/faostat/en/>) | faostat | raw_snapshot_complete | download | table/observation,非R1正文 |
| [AGROVOC术语](<https://agrovoc.fao.org/>) | agrovoc | typed_graph_complete | download | entity_relation,非R1正文 |
| [DOAJ](<https://doaj.org/docs/public-data-dump/>) | doaj | access_checked | 无 | dump需个案批准；metadata非全文 |
| [OpenAlex/Crossref/Unpaywall](<https://help.openalex.org/api/authentication/>) | openalex | access_checked | 无 | 无需key基本查询与需key规模分页分开 |
| [PMC/Europe PMC](<https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/>) | pmc | acquiring | download | 当前S3逐篇许可 |
| [USDA PubAg/数据](<https://data.nal.usda.gov/>) | usda | access_checked | 无 | 逐资产许可 |
| [CGIAR/CGSpace](<https://cgspace.cgiar.org/>) | cgiar | acquiring | download | 旧第41窗两个受限附件401；受限作品整体排除，旧记录保留。目录与其他作品仍可获取。 |
| [大学农技推广](<https://extension.umn.edu/>) | extension | access_checked | 无 | 逐文档许可与适用地域 |
| [CABI/Plantwise/EPPO](<https://www.cabi.org/terms-and-conditions/>) | plantwise | access_checked | 无 | NC/ND/SA按内容分区 |
| [农业农村部/地方农技](<https://www.moa.gov.cn/>) | china-agritech | blocked_by_access | 无 | 南疆棉花小麦林果设施蔬菜单列；既有400网页重处理 |
| [农业科学院/高校/数据中心](<https://www.caas.cn/>) | china-science | blocked_by_access | 无 | 开放入口不等于获准全量下载 |
| [中国登记农药标签](<https://www.icama.org.cn/>) | icama | blocked_by_access | 无 | 国内完整有效标签尚缺 |
| [EPA/国际登记标签](<https://www.epa.gov/pesticide-labels/pesticide-product-label-system-ppls-more-information>) | epa | access_checked | 无 | 当前与历史、国外与国内适用分开 |
| [FAO/WHO JMPR/Codex](<https://www.fao.org/food-safety/scientific-advice/jmpr/en/>) | jmpr | failed | 无 | ADI/MRL非田间施用标签 |
| [GBIF/物种资源](<https://www.gbif.org/terms>) | gbif | blocked_by_access | 无 | 记录级许可与观测质量 |
| [Zenodo/Dryad/Figshare/Dataverse](<https://developers.zenodo.org/>) | zenodo | access_checked | 无 | 条目与文件许可 |
| [HF/GitHub/Kaggle农业集](<https://huggingface.co/datasets>) | hf | access_checked | 无 | 原发布者、来源链、固定revision；不上传私有材料 |
| [气象/土壤/遥感/灌溉](<https://power.larc.nasa.gov/docs/services/api/>) | power | access_checked | 无 | 类型化时序/空间资产；不凑R1 |
| [其他国家地区与语种](<https://www.fao.org/countryprofiles/en/>) | other-languages | access_checked | 无 | 未覆盖国家/语种目录，非已获取承诺 |
| [英国GOV.UK农业/食品主题公开API](<https://www.gov.uk/environment/food-and-farming>) | govuk-food-farming | acquiring_public_partition | download | 7,187条主题目录已完整分页取得；按100页窗口获取正文并隔离，逐篇例外/用途/地域/有效期及全局近重复待审 |
| [澳大利亚Agriculture Victoria主站](<https://agriculture.vic.gov.au/>) | agriculture-victoria-main | blocked_access | 无 | robots.txt普通HTTPS请求403；停止主站访问，不绕过。通用条款限个人/内部/非商业，不等于任意用途已授权。 |
| [澳大利亚Victorian Resources Online](<https://vro.agriculture.vic.gov.au/>) | agriculture-victoria-vro | blocked_access | 无 | robots.txt普通HTTPS请求403；官网搜索结果显示CC BY4并排除部分图片，未取得本机原页核验。 |
| [新西兰Ministry for Primary Industries](<https://www.mpi.govt.nz/about-this-site/mpi-copyright>) | mpi-new-zealand | rights_discovered_access_not_verified | 无 | 官方搜索结果显示CC BY4、第三方内容除外；web工具打开版权及农业入口403，未将摘要作逐篇授权。 |

两次后续分区调查共 10 条，和上面的目录有父子关系。以下为冻结调查记录；各主要来源的最新本地进展见上文。[第一批六条](../../data/manifests/global-consumption-20261027-01/source-investigations.json) · [第二批四条](../../data/manifests/global-source-consumption-20261027-02/source-investigations.json)

| 分区 ID 与入口 | 冻结调查状态 |
|---|---|
| [pmc-south-priority](<https://www.ncbi.nlm.nih.gov/sites/books/NBK25499/>) | declared_queries_complete_priority_acquiring |
| [cgspace-window008](<https://cgspace.cgiar.org/>) | blocked_by_access_held_subset_consumed |
| [xinjiang-nynct-technical](<https://nynct.xinjiang.gov.cn/xjnynct/c113576/202604/f129720fbc6b44f3bef98378d1efa87c.shtml>) | official_page_read_reuse_rights_unresolved |
| [agri-cn-copyright](<https://www.agri.cn/dbxx/202311/t20231108_8053691.htm>) | official_search_excerpt_direct_open_failed |
| [europepmc-documentation](<https://europepmc.org/RestfulWebService>) | documentation_access_failed |
| [usda-ag-data-commons](<https://www.nal.usda.gov/services/agdatacommons>) | official_metadata_and_collection_policy_investigation |
| [usda-agdata-portal](<https://agdatacommons.nal.usda.gov/>) | portal_html_stopped |
| [figshare-public-oai-agdata](<https://api.figshare.com/v2/oai>) | public_metadata_harvest_in_progress |
| [worldbank-agriculture-statistics](<https://api.worldbank.org/v2/topic/1/indicator?format=json&per_page=1000>) | 37_of_49_declared_series_complete |
| [worldbank-wdi-archive](<https://api.worldbank.org/v2/sources/57/Version?format=json&per_page=1000>) | version_metadata_complete_statistics_pending |

## 早期发现台账逐条对照

八份实际来源账共有 140 条登记、137 个唯一 source_id。重复出现的入口保留各自发现上下文；示例文件不纳入。140 条在这些历史源账内都标为 quarantine，其中 139 条的六项用途全部 unknown，另 1 条 AGRIS 旧账只在 download、distill 栏填 yes；使用当前数据时必须检查具体成员及最新用途证据。

“入口快照”统计是否有同一 source_id 命名的本地入口文件，或成功抓取日志中 URL 与登记 URL 完全相同的可定位快照。“关联网页”按五份抓取日志中的 source_ids 查找确实落盘的不同路径，可含该入口引出的其他页面；一个页面可关联多个入口。此列只查网页日志，不覆盖专用数据集目录，0 的行应同时查上节实物表。

<details>
<summary>展开全部 140 条发现登记</summary>

**[sources.benchmarks-2026-10-06.json](../../data/manifests/sources.benchmarks-2026-10-06.json) · 9 条**

| 来源 ID | 标题与登记入口 | 入口快照 | 关联网页数 |
|---|---|---|---:|
| `disc-d0bf23e5d3cf2a5a` | [AgriEval/AgriBench 仓库（代码 Apache-2.0；数据社区协议）](<https://github.com/YanPioneer/AgriEval>) | 未定位 | 0 |
| `disc-115333f33d769d50` | [AgriEval HuggingFace 数据集页](<https://huggingface.co/datasets/PaperHarvester/AgriEval>) | 未定位 | 0 |
| `disc-48711129859d3c07` | [The_Crop 仓库（双许可文件）](<https://github.com/RenqiChen/The_Crop>) | 未定位 | 0 |
| `disc-301b9af9eba47e62` | [CROP-benchmark（5045题评测集）](<https://huggingface.co/datasets/AI4Agr/CROP-benchmark>) | 未定位 | 0 |
| `disc-71d0a5c5e8043c2d` | [CROP-dataset（21万条SFT）](<https://huggingface.co/datasets/AI4Agr/CROP-dataset>) | 未定位 | 0 |
| `disc-0498f6ccda10ab7f` | [LIVED 中文畜牧业评测（公开minidata版）](<https://github.com/llmlivestock/LIVED>) | 未定位 | 0 |
| `disc-31fd365e8af21454` | [AgMMU 仓库](<https://github.com/AgMMU/AgMMU>) | 未定位 | 0 |
| `disc-1d2c0b003e849d79` | [AgMMU_v1 HuggingFace 数据集](<https://huggingface.co/datasets/AgMMU/AgMMU_v1>) | 未定位 | 0 |
| `disc-8afcc426ae5654e6` | [KrishokChat（孟加拉语农业多任务数据集）](<https://huggingface.co/datasets/RaiyanKhaan/KrishokChat>) | 未定位 | 0 |

**[sources.datasets-2026-10-06.json](../../data/manifests/sources.datasets-2026-10-06.json) · 11 条**

| 来源 ID | 标题与登记入口 | 入口快照 | 关联网页数 |
|---|---|---|---:|
| `disc-115333f33d769d50` | [AgriEval / AgriBench 中文农业基准（哈工大，AAAI 2026）](<https://huggingface.co/datasets/PaperHarvester/AgriEval>) | 未定位 | 0 |
| `disc-4fa3dea056efdc24` | [Multilingual Farmers' Queries and Expert Advisories（Mendeley Data xxzm838jn8）](<https://data.mendeley.com/datasets/xxzm838jn8/1>) | 未定位 | 0 |
| `disc-f12a6bff6f247c14` | [Agri-CM3 中文农业多模态多层级评测基准（ACL 2025）](<https://huggingface.co/datasets/agri-cm3>) | 未定位 | 0 |
| `disc-e775b22631611361` | [CMMLU 中文大模型多任务评测（含农业学科）](<https://github.com/haonan-li/CMMLU>) | 未定位 | 0 |
| `disc-684bc3d930669b42` | [C-Eval 中文基础模型评测套件](<https://github.com/SJTU-LIT/ceval>) | 未定位 | 0 |
| `disc-bcfae8b2b5165f0a` | [GB 2763-2026《食品中农药最大残留限量》等7项食品安全国家标准](<https://www.nhc.gov.cn/sps/c100088/202602/c0c4a9266f7e43cda1bf3bec59fc2786.shtml>) | 未定位 | 0 |
| `disc-24b94dd9809d1897` | [国家农业科学数据中心（agridata.cn）](<https://www.agridata.cn/>) | 未定位 | 0 |
| `disc-6466893567546892` | [中国农药信息网（icama.org.cn，农业农村部农药检定所）](<https://www.icama.org.cn/>) | 未定位 | 0 |
| `disc-fb3c2d2469bf46b9` | [国家标准全文公开系统（openstd.samr.gov.cn）](<https://openstd.samr.gov.cn>) | 未定位 | 0 |
| `disc-50a2b67b4b80a422` | [国家统计局国家数据平台（data.stats.gov.cn）](<https://data.stats.gov.cn/>) | 未定位 | 0 |
| `disc-07943fc6ad33cb15` | [中国农药登记数据（cnopendata.com 第三方商业产品）](<https://www.cnopendata.com/data/m/cctv_news/pesticide-reg.html>) | 未定位 | 0 |

**[sources.discovered-2026-10-06-r2.json](../../data/manifests/sources.discovered-2026-10-06-r2.json) · 12 条**

| 来源 ID | 标题与登记入口 | 入口快照 | 关联网页数 |
|---|---|---|---:|
| `disc-3a39f831d46ab129` | [PubAg USDA/NAL 农业全文文献库](<https://pubag.nal.usda.gov/>) | 有 | 1 |
| `disc-2a67ea740661db66` | [FAO 知识库（openknowledge）](<https://openknowledge.fao.org/>) | 有 | 1 |
| `disc-395411e28a1ade27` | [EPA 农药公共资源（pesticides）](<https://www.epa.gov/pesticides>) | 有 | 1 |
| `disc-5a8b21db855e6e09` | [UC IPM 加州大学病虫害综合防治指南](<https://ipm.ucanr.edu/>) | 有 | 1 |
| `disc-402d1666ce98c57f` | [Plantwise 知识库（PlantwisePlus）](<https://www.plantwise.org/>) | 有 | 1 |
| `disc-a4d0183eb5eea3e4` | [PPDB 农药性质数据库](<https://sitem.herts.ac.uk/aeru/ppdb/en/>) | 有 | 1 |
| `disc-bf707439e55fa192` | [EPPO Global Database](<https://gd.eppo.int/>) | 有 | 1 |
| `disc-7f642c2df432c0b1` | [食品安全国家标准数据检索平台（含 GB 2763-2026 农残限量）](<https://sppt.cfsa.net.cn:8086/db>) | 有 | 1 |
| `disc-55ce4100dcffc00f` | [安徽省农业农村厅](<https://nync.ah.gov.cn/>) | 未定位 | 0 |
| `disc-71c0f069ce79f224` | [四川省农业农村厅](<http://nynct.sc.gov.cn/>) | 有 | 1 |
| `disc-9fd29afad6d2b395` | [山西省农业农村厅](<http://nynct.shanxi.gov.cn/>) | 有 | 1 |
| `disc-f86b3bfb921a47b7` | [国家农业科学数据共享中心分中心门户](<http://www.natesc.org.cn/>) | 有 | 1 |

**[sources.discovered-2026-10-06-r3.json](../../data/manifests/sources.discovered-2026-10-06-r3.json) · 17 条**

| 来源 ID | 标题与登记入口 | 入口快照 | 关联网页数 |
|---|---|---|---:|
| `disc-45dd2917f7a69a5c` | [天津市农业农村委员会](<https://nync.tj.gov.cn/>) | 有 | 1 |
| `disc-808f8b0a0272e856` | [河北省农业农村厅](<https://nync.hebei.gov.cn/>) | 有 | 1 |
| `disc-5dccb48c97e8c2bc` | [辽宁省农业农村厅](<https://nync.ln.gov.cn/>) | 有 | 1 |
| `disc-4ffec0b08c7ea4ae` | [吉林省农业农村厅](<http://agri.jl.gov.cn/>) | 有 | 1 |
| `disc-55ce4100dcffc00f` | [安徽省农业农村厅](<https://nync.ah.gov.cn/>) | 未定位 | 0 |
| `disc-160bf4b001b29af2` | [江西省农业农村厅](<http://nync.jiangxi.gov.cn/>) | 有 | 1 |
| `disc-247bda7a8caa1fe3` | [海南省农业农村厅](<https://agri.hainan.gov.cn/>) | 未定位 | 0 |
| `disc-719dd6a06c39e050` | [贵州省农业农村厅](<http://nynct.guizhou.gov.cn/>) | 有 | 1 |
| `disc-c387cf674b4bcd1f` | [云南省农业农村厅](<http://nync.yn.gov.cn/>) | 未定位 | 0 |
| `disc-befa5769e4dbcf36` | [农业农村部新闻频道](<http://www.moa.gov.cn/xw/zwdt/>) | 有 | 1 |
| `disc-9a619fbf03eab1c8` | [农业农村部公报](<http://www.moa.gov.cn/nybgb/>) | 有 | 1 |
| `disc-f86b3bfb921a47b7` | [全国农技推广(病虫害测报)](<http://www.natesc.org.cn/>) | 有 | 1 |
| `disc-caabf2e288753942` | [Texas A&M AgriLife Extension](<https://agrilifeextension.tamu.edu/>) | 有 | 1 |
| `disc-fea67c48e1dbe8d2` | [Iowa State Extension](<https://www.extension.iastate.edu/>) | 未定位 | 0 |
| `disc-653a6b9a1f333f28` | [Michigan State Extension](<https://www.canr.msu.edu/outreach/>) | 有 | 1 |
| `disc-16fccc78d9c7530b` | [Ohio State Ohioline](<https://ohioline.osu.edu/>) | 有 | 1 |
| `disc-5921112c8df74fb9` | [Utah State Extension pubs](<https://extension.usu.edu/>) | 有 | 1 |

**[sources.discovered-2026-10-06-r3b.json](../../data/manifests/sources.discovered-2026-10-06-r3b.json) · 12 条**

| 来源 ID | 标题与登记入口 | 入口快照 | 关联网页数 |
|---|---|---|---:|
| `disc-ced392526589860a` | [北京市农业农村局门户网站](<http://nyncj.beijing.gov.cn/>) | 有 | 1 |
| `disc-2ec124e653128d38` | [河南省农业农村厅门户网站](<http://nynct.henan.gov.cn/>) | 有 | 1 |
| `disc-f5883489a26a0318` | [江苏省农业农村厅门户网站](<http://nynct.jiangsu.gov.cn/>) | 有 | 1 |
| `disc-9acbd5feb2a86868` | [浙江省农业农村厅门户网站](<http://nynct.zj.gov.cn/>) | 有 | 1 |
| `disc-b744af7fc4ea2774` | [陕西省农业农村厅门户网站](<http://nynct.shaanxi.gov.cn/>) | 有 | 1 |
| `disc-7d58a286a566ecf8` | [黑龙江省农业农村厅门户网站](<http://nynct.hlj.gov.cn/>) | 有 | 1 |
| `disc-5691ed892380656a` | [内蒙古自治区农牧厅门户网站](<http://nmt.nmg.gov.cn/>) | 有 | 1 |
| `disc-f07ec72307158ab6` | [广东省农业农村厅门户网站](<https://dara.gd.gov.cn/>) | 有 | 1 |
| `disc-92b153997ca1366f` | [湖南省农业农村厅门户网站](<http://agri.hunan.gov.cn/>) | 有 | 1 |
| `disc-c0855df92c00120a` | [新疆维吾尔自治区农业农村厅门户网站](<https://nynct.xinjiang.gov.cn/>) | 有 | 1 |
| `disc-b2f6d1f41d5b6e73` | [青海省农业农村厅门户网站](<http://nynct.qinghai.gov.cn/>) | 有 | 1 |
| `disc-2a8f044760db2b7b` | [宁夏回族自治区农业农村厅门户网站](<https://nynct.nx.gov.cn/>) | 有 | 1 |

**[sources.discovered-2026-10-06-r3c.json](../../data/manifests/sources.discovered-2026-10-06-r3c.json) · 10 条**

| 来源 ID | 标题与登记入口 | 入口快照 | 关联网页数 |
|---|---|---|---:|
| `disc-7973af304fd0ba66` | [中国农业信息网门户网站](<http://www.agri.cn/>) | 有 | 1 |
| `disc-a9c032cb72a03c38` | [中国农产品质量安全网门户网站](<http://www.aqsc.agri.cn/>) | 有 | 1 |
| `disc-26ed41c6032fc36c` | [中国农业科学院门户网站](<https://www.caas.cn/>) | 有 | 1 |
| `disc-04e98492d10aae02` | [江苏省农业科学院门户网站](<http://www.jaas.ac.cn/>) | 有 | 1 |
| `disc-040f992ef5767e32` | [山东省农业科学院门户网站](<http://www.saas.ac.cn/>) | 有 | 1 |
| `disc-5d355f627289c582` | [广东省农业科学院门户网站](<http://www.gdaas.cn/>) | 有 | 1 |
| `disc-fe0813dd1b4eae2d` | [河南省农业科学院门户网站](<http://www.hnagri.org.cn/>) | 有 | 1 |
| `disc-5b012a271ff1e52a` | [浙江省农业科学院门户网站](<http://www.zaas.ac.cn/>) | 有 | 1 |
| `disc-f40535086c976497` | [中国水稻研究所门户网站](<http://www.chinariceinfo.com/>) | 有 | 1 |
| `disc-aa02c76c0efb7488` | [国家水稻数据中心门户网站](<https://www.ricedata.cn/>) | 有 | 1 |

**[sources.discovered-2026-10-06.json](../../data/manifests/sources.discovered-2026-10-06.json) · 68 条**

| 来源 ID | 标题与登记入口 | 入口快照 | 关联网页数 |
|---|---|---|---:|
| `disc-bf651da827d29e33` | [农药管理条例（现行文本，法规司法律法规库）](<https://fgs.moa.gov.cn/flfg/202312/t20231205_6442161.htm>) | 有 | 1 |
| `disc-34919c466ca1e335` | [农药管理条例实施办法（1999年文本）](<https://fgs.moa.gov.cn/flfg/201006/t20100606_6315580.htm>) | 有 | 1 |
| `disc-1c89e1dd10936a97` | [农药登记管理办法（2017年第3号令，2018/2022年修订合并文本）](<https://fgs.moa.gov.cn/flfg/202201/t20220127_6387814.htm>) | 有 | 1 |
| `disc-c5fc52757673ec7b` | [农业农村部关于修改和废止部分规章的决定（2025-08-01）](<https://fgs.moa.gov.cn/flfg/202508/t20250801_6476248.htm>) | 有 | 1 |
| `disc-9e53506629311ccf` | [农业农村部法规司负责人就规章清理答记者问（2025-08）](<https://fgs.moa.gov.cn/flfg/202508/t20250801_6476253.htm>) | 有 | 1 |
| `disc-3876dc08ff4a08af` | [中华人民共和国农业农村部公告 第522号（2022-02）](<http://fgs.moa.gov.cn/flfg/202202/t20220209_6388264.htm>) | 有 | 1 |
| `disc-ec9797a07f2c64d8` | [中华人民共和国农业农村部公告 第950号（2025-09-25）](<https://fgs.moa.gov.cn/flfg/202509/t20250925_6477748.htm>) | 有 | 1 |
| `disc-823a4440a985ff22` | [禁限用农药名录（种植业管理司，2019-11）](<https://zzys.moa.gov.cn/gzdt/201911/t20191129_6332604.htm>) | 有 | 0 |
| `disc-bf6f9d79494204a4` | [禁限用农药名录（截至2025年5月，深圳龙华区政府公开页）](<https://www.szlhq.gov.cn/zdlyxxgk/spypaq/aqxf/xfzs/content/post_12238694.html>) | 未定位 | 0 |
| `disc-270fb2a36a5ca208` | [农药经营许可管理办法（深圳市市场监督管理局转载）](<https://amr.sz.gov.cn/xxgk/zcwj/scjgfg/content/post_12816795.html>) | 有 | 1 |
| `disc-b10b75775e4eefdc` | [农药生产许可管理办法（司法部网站，2017-07）](<https://www.moj.gov.cn/pub/sfbgw/flfggz/flfggzbmgz/201707/t20170721_146019.html>) | 未定位 | 0 |
| `disc-d6194253a391b32b` | [农业农村部办公厅关于进一步规范农药管理工作的通知（农办农〔2025〕24号，商务部法规库转载）](<https://policy.mofcom.gov.cn/claw/clawContent.shtml?id=104340>) | 有 | 1 |
| `disc-a2493d9469a0117e` | [农业农村部关于仅限出口农药登记的公告（种植业管理司，2020-06）](<https://zzys.moa.gov.cn/gsgg/202006/t20200609_6346196.htm>) | 有 | 0 |
| `disc-8705a04190aa2bbe` | [农药登记试验质量管理规范（种植业管理司，2022年页）](<https://zzys.moa.gov.cn/gsgg/202202/t20220216_6388835.htm>) | 有 | 0 |
| `disc-b169863c8963d0b6` | [农药登记试验管理办法（法规司，2022-01）](<https://fgs.moa.gov.cn/flfg/202201/t20220127_6387822.htm>) | 有 | 1 |
| `disc-059629b8278d82dc` | [农业农村部关于修改和废止部分规章、规范性文件的决定（征求意见稿）（司法部征求意见系统）](<https://zqyj.chinalaw.gov.cn/h5/readmore?listType=&id=4099>) | 有 | 0 |
| `disc-baefd497f94a96bc` | [农作物病虫害防治条例（全文，农业农村部法规司栏目）](<https://fgs.moa.gov.cn/flfg/202004/t20200403_6340771.htm>) | 有 | 1 |
| `disc-0c388ce6cd4954d4` | [GB/T 23391.1~.3-2026《玉米/小麦/水稻主要病虫害测报调查规范》发布实施消息（中国农科院植保所新闻）](<http://www.ippcaas.cn/kyjz/f0febf4d07874e9ba48fa250f29c18d9.htm>) | 有 | 0 |
| `disc-f4cb3faacdb87292` | [全国农技中心关于印发《2023年园艺作物重大病虫害防控技术方案》的通知（通知公告栏目）](<https://www.natesc.org.cn/News/des?id=479d147f-d12d-43cb-9044-07bfdb47641b&kind=TZGG&Category=%E9%80%9A%E7%9F%A5%E5%85%AC%E5%91%8A&CategoryId=4dcafeca-1d49-4677-b214-b3bae080e94a>) | 未定位 | 0 |
| `disc-edacc89d39b6b612` | [关于印发2019年农作物重大病虫害防控技术方案的通知（含多作物分方案，通知公告栏目）](<http://zzys.moa.gov.cn/tzgg/201903/t20190301_6310692.htm>) | 有 | 0 |
| `disc-98074a40d234890b` | [农业农村部关于印发《全国草地贪夜蛾防控方案》的通知](<https://zzys.moa.gov.cn/tzgg/201907/t20190731_6321853.htm>) | 有 | 0 |
| `disc-4e628c0c1655e72c` | [农业农村部关于印发《2020年全国草地贪夜蛾防控预案》的通知](<https://zzys.moa.gov.cn/gzdt/202002/t20200221_6337551.htm>) | 有 | 0 |
| `disc-8b84e295e5a34e82` | [甘肃省农业农村厅关于印发2026年中央财政农作物重大病虫害防控项目实施方案的通知（甘农科发〔2026〕17号，PDF）](<http://nync.gansu.gov.cn/nync/c119046/202605/174334906/files/fd9f6cc63ec3438588c3a395539c5e89.pdf>) | 未定位 | 0 |
| `disc-c79c827f2cee1a54` | [2026年全省农作物重大病虫害发生趋势会商培训班在昆明市举办（云南省植保植检站）](<https://nync.yn.gov.cn/html/2025/yunnongkuanxun-new_1125/1422897.html>) | 未定位 | 0 |
| `disc-c5e49b0b2c45fc66` | [2026年下半年河北省农作物重大病虫害发生趋势会商结果](<https://nync.hebei.gov.cn/html/www//zwdt/2077288137575161858.html>) | 有 | 1 |
| `disc-212de7b601e3800f` | [农作物病虫情报2026年第8期（一代玉米螟发生动态）](<https://nyncw.cq.gov.cn/wsdw/zz/ywgz/zbzj/202605/t20260515_15679546_wap.html>) | 有 | 1 |
| `disc-101e2d317d1eaf21` | [【病虫害情报（2026）第一期】油菜菌核病发生趋势及防治意见](<https://www.xuanzhou.gov.cn/OpennessContent/show/3675459.html>) | 有 | 0 |
| `disc-41fafb1aedb3a294` | [【病虫情报2026年第一期】2026年上半年农作物主要病虫害发生趋势预报](<https://www.muping.gov.cn/col/col56879/art/2026/art_64d4123cf4d04d51a0a72deb4c9e46c5.html>) | 有 | 0 |
| `disc-43f6b7a10c58ce2c` | [农作物病虫情报——当前稻飞虱发生情况及防治建议（2025-05-30）](<https://www.tonghai.gov.cn/thxzfxxgk/nygz/20250530/1604550.html>) | 有 | 0 |
| `disc-7fc5ca91656c157c` | [小麦条锈病的监测防控指导意见（农业科技栏目，2025-02-19）](<https://www.pidu.gov.cn/pidu/c135648/2025-02/19/content_0599375366bd4aeb93f6b29b074fd1a9.shtml>) | 未定位 | 0 |
| `disc-efec1a9297af6c57` | [2025年农作物病虫情报第九期（水稻破口期病虫防控）](<http://www.puning.gov.cn/jypnnyj/gkmlpt/content/0/970/post_970593.html>) | 有 | 0 |
| `disc-7c9e7bb7a103e11a` | [蔬菜主要病虫害发生趋势预报（病虫测报栏目）](<https://nync.jiangxi.gov.cn/jxsnynct/bcyb/content/content_2099398546861666304.html>) | 有 | 1 |
| `disc-d958d888dd8db802` | [关于印发《2025年上海市'虫口夺粮'保丰收实施方案》的通知](<https://www.shanghai.gov.cn/gwk/search/content/bb30cd07f7374725aff37b29f3380780>) | 有 | 0 |
| `disc-3960be7993f4ccac` | [关于印发2022年粮食作物重大病虫害防控技术方案的通知](<https://nyt.hubei.gov.cn/bmdt/yw/zbzh/202203/t20220315_4042527.shtml>) | 有 | 1 |
| `disc-3766c8cde52207bd` | [2023年草地贪夜蛾防控技术方案](<https://tljq.gov.cn/openness/OpennessContent/show/890695.html>) | 有 | 1 |
| `disc-df576f75e9c6251e` | [农业农村部办公厅关于印发《'两增两减'虫口夺粮促丰收行动方案》的通知（湖南省政府网转载）](<http://www.hunan.gov.cn/zqt/zcsd/202202/t20220207_22477471.html>) | 有 | 0 |
| `disc-a658eed9a3091aaa` | [开封市农业农村局：主要农作物重大病虫害防控方案（PDF，'虫口夺粮'行动）](<http://221.176.159.209:9001/kfsnyncjwz/cbmwj/1827740178857844736/y1UTfgs2.pdf>) | 未定位 | 0 |
| `disc-abfbd85821124281` | [全国农技中心关于印发《玉米大豆水肥一体化单产提升技术方案》的通知](<https://www.natesc.org.cn/News/des?kind=&id=525ba768-ea4b-4266-b288-6a8384c330bf&CategoryId=11a63552-05c9-475e-a504-0392e64ead0b>) | 未定位 | 0 |
| `disc-fcc662bc145d4ca3` | [关于印发2026年全省大豆大面积单产提升技术意见的通知](<http://nync.shandong.gov.cn/zwgk/tzgg/tfwj/202606/t20260601_4969338.html>) | 有 | 1 |
| `disc-e0b0e81dea611224` | [2025年上海市水稻栽培技术意见](<https://nyncw.sh.gov.cn/nyjs/20250425/e8f507d2cab14b538c2b9f08b6001cac.html>) | 有 | 1 |
| `disc-3a346e980c94fb74` | [省农业农村厅办公室关于印发2021-2022年度湖北小麦高质量生产指导意见的通知](<http://nyt.hubei.gov.cn/bmdt/yw/ywtz/snyjstgzz_9001/202109/t20210922_3775860.shtml>) | 有 | 1 |
| `disc-736ef5c6e33144d6` | [早稻、再生稻育秧技术指导意见](<http://nyt.hubei.gov.cn/bmdt/yw/ywtz/snyjstgzz_9001/202503/t20250304_5561583.shtml>) | 有 | 1 |
| `disc-758bf8118c56fe51` | [农业农村部发布小麦控旺防冻油菜促弱控旺技术意见](<https://zzys.moa.gov.cn/gzdt/202212/t20221207_6416719.htm>) | 有 | 0 |
| `disc-19ce7339bd56e54f` | [农业农村部部署推进晚播小麦油菜冬前田管保安全越冬工作](<https://www.moa.gov.cn/ztzl/ymksn/xhsbd/202512/t20251209_6479574.htm>) | 有 | 0 |
| `disc-a8880a445762bd6a` | [农业部办公厅关于印发水稻机械化生产技术指导意见的通知](<https://njhs.moa.gov.cn/tzggjzcjd/201312/t20131206_6315199.htm>) | 有 | 1 |
| `disc-3d03160c70f2e982` | [农业部办公厅关于印发玉米生产机械化技术指导意见的通知](<https://njhs.moa.gov.cn/tzggjzcjd/201112/t20111202_6315107.htm>) | 有 | 1 |
| `disc-f014b0e2db070ec6` | [转发全国农技中心《关于印发玉米南方锈病防控技术指导意见的通知》（农技植保〔2024〕74号）](<https://www.qiluguquan.com/guquan-article-read-11741.html>) | 有 | 0 |
| `disc-2094bb3ada540a10` | [全国农技中心关于印发《"十五五"智能精准高效施肥技术集成创新方案》的通知（省级转发）](<https://nynct.fujian.gov.cn/ztzl/dltsxd/tzgg/202607/t20260715_7178243.htm>) | 有 | 1 |
| `disc-24448577dde3322c` | [种植技术（农技云课堂）栏目页](<https://nyncj.wuhan.gov.cn/bmfucx/njykt/zzjs/index_3.shtml>) | 有 | 1 |
| `disc-50d2f5fc5ed81ebf` | [农事指导栏目页](<https://nyncw.cq.gov.cn/wsdw/nyjstg/nszd>) | 有 | 1 |
| `disc-a811a42c31b86e8d` | [2021年第3期——2021年全区稻米产业技术指导意见](<https://www.jiangyan.gov.cn/zfxxgk/fdzdgknr/nync/art/2021/art_6c3203adf70e4f4dad2fad2f964fb02a.html>) | 有 | 0 |
| `disc-0c2dc455abcb6da6` | [关于印发《2024年全省农技推广（种植业）工作要点》的通知](<http://nync.shandong.gov.cn/ztzl/rdzt/ddym/fzbs/202403/t20240318_4713133.html>) | 有 | 1 |
| `disc-a2871c498dd05bea` | [宝清县人民政府办公室印发关于全力促进大豆单产提升工程项目高质量发展的指导意见的通知](<https://www.hlbaoqing.gov.cn/bq/1261/202503/c07_226210.shtml>) | 有 | 0 |
| `disc-a913b1aa3b34668c` | [中国农技推广信息服务平台（全国基层农业技术推广体系信息服务系统）](<https://njtg.nercita.org.cn>) | 未定位 | 0 |
| `disc-ace48bba272d3e8c` | [中国农技推广信息服务平台（第三方域名镜像/入口 njapi.agsoso.com）](<https://njapi.agsoso.com>) | 未定位 | 0 |
| `disc-75f7790d8eac97ed` | [12316 三农综合信息服务平台（全国主站）](<http://12316.agri.cn/index.html>) | 有 | 1 |
| `disc-2fc4af71d9948f19` | [江西12316三农综合服务平台介绍页](<https://nync.jiangxi.gov.cn/jxsnynct/jj12316/content/content_1893218467177529344.html>) | 有 | 1 |
| `disc-845d90dd0b4d79c7` | [甘肃12316三农信息服务平台（栏目首页）](<http://nync.gansu.gov.cn/nync/c118558/sn12316.shtml>) | 未定位 | 0 |
| `disc-45cbea270d2cdce8` | [农业农村部办公厅 科技部办公厅 中国科协办公厅关于加强农业科普工作的意见](<https://www.moa.gov.cn/govpublic/KJJYS/202604/t20260429_6483775.htm>) | 有 | 0 |
| `disc-f1e3c5dcd726018c` | [构建高效农业科普工作体系——农业农村部科学技术司负责人就《关于加强农业科普工作的意见》答记者问](<https://kjs.moa.gov.cn/zcjd/202605/t20260508_6483982.htm>) | 有 | 1 |
| `disc-325069954072bb82` | [“互联网+农技推广”服务“三农”全天候](<https://kjs.moa.gov.cn/tgjy/201912/t20191211_6333060.htm>) | 有 | 1 |
| `disc-7cb58471c704f001` | [教育部办公厅 农业农村部办公厅 中国科协办公厅关于推广科技小院研究生培养模式助力乡村人才振兴的通知](<http://www.moe.gov.cn/srcsite/A22/moe_826/202203/t20220322_609833.html>) | 有 | 0 |
| `disc-52a388fcbedb80e5` | [中国农村专业技术协会（农技协）官网](<https://www.zgnjx.org.cn>) | 有 | 0 |
| `disc-7aa857d8f0db90ab` | [全国科技小院服务管理平台](<https://stb.mae.edu.cn>) | 有 | 1 |
| `disc-83c65cd2786fdc2c` | [农技协栏目页（agritech.org.cn）](<https://www.agritech.org.cn/njx>) | 有 | 1 |
| `disc-0f10645f0c45ef76` | [中国农业科技推广网](<https://www.agricoop.cn>) | 有 | 1 |
| `disc-c4ffeab76898b698` | [“中国农技推广”APP 官方介绍页（应用宝）](<https://sj.qq.com/appdetail/com.nercita.agricultural>) | 有 | 1 |
| `disc-85ce8e3d708ca655` | [科技小院首次写入中央一号文件（中国农业大学新闻网）](<https://news.cau.edu.cn/zhxwnew/ab4301b1ce3d4e60b70ce8c8a3e72cf9.htm>) | 有 | 0 |

**[sources.discovered-2026-10-07-agris.json](../../data/manifests/sources.discovered-2026-10-07-agris.json) · 1 条**

| 来源 ID | 标题与登记入口 | 入口快照 | 关联网页数 |
|---|---|---|---:|
| `disc-415063f52fe9b496` | [AGRIS Open Data Set (ODS) 全量子集（1242 文件）](<https://agris.fao.org/agris_ods/>) | 未定位 | 0 |

</details>

另有 61 个持有抓取文件的域。域名只是文件存放位置，不证明该机构是原作者。下列数字是本地唯一物理文件数。

<details>
<summary>展开全部 61 个抓取域</summary>

| 域名 | 网页文件 | 域名 | 网页文件 |
|---|---:|---|---:|
| `12316.agri.cn` | 1 | `agri.hunan.gov.cn` | 390 |
| `agri.jl.gov.cn` | 188 | `agrilifeextension.tamu.edu` | 1 |
| `amr.sz.gov.cn` | 210 | `dara.gd.gov.cn` | 399 |
| `extension.usu.edu` | 11 | `fgs.moa.gov.cn` | 9 |
| `gd.eppo.int` | 1 | `ipm.ucanr.edu` | 154 |
| `kjs.moa.gov.cn` | 56 | `njhs.moa.gov.cn` | 55 |
| `nmt.nmg.gov.cn` | 375 | `nync.hebei.gov.cn` | 292 |
| `nync.jiangxi.gov.cn` | 90 | `nync.ln.gov.cn` | 389 |
| `nync.shandong.gov.cn` | 215 | `nync.tj.gov.cn` | 45 |
| `nyncj.beijing.gov.cn` | 388 | `nyncj.wuhan.gov.cn` | 179 |
| `nynct.fujian.gov.cn` | 196 | `nynct.guizhou.gov.cn` | 339 |
| `nynct.henan.gov.cn` | 38 | `nynct.hlj.gov.cn` | 391 |
| `nynct.jiangsu.gov.cn` | 399 | `nynct.nx.gov.cn` | 352 |
| `nynct.qinghai.gov.cn` | 383 | `nynct.sc.gov.cn` | 220 |
| `nynct.shaanxi.gov.cn` | 373 | `nynct.shanxi.gov.cn` | 206 |
| `nynct.xinjiang.gov.cn` | 400 | `nynct.zj.gov.cn` | 28 |
| `nyncw.cq.gov.cn` | 204 | `nyncw.sh.gov.cn` | 207 |
| `nyt.hubei.gov.cn` | 30 | `ohioline.osu.edu` | 1 |
| `openknowledge.fao.org` | 1 | `policy.mofcom.gov.cn` | 219 |
| `pubag.nal.usda.gov` | 1 | `sitem.herts.ac.uk` | 220 |
| `sj.qq.com` | 6 | `sppt.cfsa.net.cn_8086` | 1 |
| `stb.mae.edu.cn` | 219 | `tljq.gov.cn` | 206 |
| `www.agri.cn` | 219 | `www.agricoop.cn` | 217 |
| `www.agritech.org.cn` | 9 | `www.aqsc.agri.cn` | 153 |
| `www.caas.cn` | 151 | `www.canr.msu.edu` | 1 |
| `www.chinariceinfo.com` | 399 | `www.epa.gov` | 1 |
| `www.gdaas.cn` | 386 | `www.hnagri.org.cn` | 364 |
| `www.jaas.ac.cn` | 96 | `www.moa.gov.cn` | 28 |
| `www.natesc.org.cn` | 8 | `www.plantwise.org` | 1 |
| `www.ricedata.cn` | 389 | `www.saas.ac.cn` | 398 |
| `www.zaas.ac.cn` | 2 | — | — |

</details>

## 复核方法

从项目根目录执行以下只读代码，即可在当前机器复核原件覆盖、冻结属性和全量内容哈希。运行耗时取决于读取近 95 GB 数据的速度。完整结果按路径去重，任何文件缺失或发生变化立即报错。来源级处置和题目资格需另查上文的逐用途报告。

```bash
python3 - <<'PYCODE'
import hashlib
import json
from pathlib import Path

base = Path("data/interim/full-unification/rebuild-20261020-01-full/input_manifest.json")
extension = Path("data/manifests/dashboard-raw-extensions.json")
refs = {}
for manifest in (base, extension):
    for entry in json.loads(manifest.read_bytes())["files"]:
        path = Path(entry["path"])
        if path.parts[:2] == ("data", "raw"):
            refs.setdefault(path, []).append(entry)
total = 0
for path, rows in refs.items():
    stat = path.stat()
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    assert all((r["bytes"], r["mtime_ns"], r["sha256"]) ==
               (stat.st_size, stat.st_mtime_ns, digest.hexdigest()) for r in rows), path
    total += stat.st_size
physical = {p for p in Path("data/raw").rglob("*") if p.is_file()}
outside = physical.difference(refs)
print(len(physical), len(refs), total, len(outside), sorted({p.suffix for p in outside}))
PYCODE
```

本轮结果为 `112886 112683 94654925790 203 ['.part']`。复核代码不会访问第三方服务。来源内容抽取质量、模型评分误差及世界范围内尚可取得多少合格材料，需要另外测量。
