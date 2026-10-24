# 全球农业扩源与持续执行检查点

执行日期：2026-10-24 至 2026-10-25，Asia/Shanghai。基线 `47e7b3c`。用户要求设立持续目标并继续实际获取国际农业数据。目标保持 active；**数据阶段与课题验收尚未完成**。本报告数量冻结于 [checkpoint.json](checkpoint.json)，后台变化见[获取看板](http://127.0.0.1:8767/acquisition)。

## 已执行的扩源

| 支路 | 本轮实际结果 | 数量含义与限制 |
|---|---|---|
| FAOSTAT | 冻结官方英文目录的69个数据集及目录文件，70个对象全部下载、完整ZIP读取/CRC校验、原件登记；冻结点已全文件解析66个数据集 | 115,066,406条当前版本统计观测计数，另保留代码表/标记表；不是知识片段；聚合修订与重复列名修复排队执行，最终以新消费manifest为准 |
| AGROVOC | 完整CORE NT原件74,107,876字节，全部解析7,388,363条三元组 | 1,261,539条词项关联行、42,057个有词项概念；词项关联行不是唯一同义词，也不计R1。精确“小麦”术语/上位关系查询已实测 |
| PMC扩展检索 | 20个农业主题的Title/Abstract查询；CC BY/CC0筛选；出版日期至2026-10-24；超过10000的分区递归二分 | 58次实际搜索请求，完成选定日期分区，185,957个唯一ID；不代表所有农业、所有语言、所有许可、未定日期或未来日期论文 |
| PMC每日版本清单 | 完整取得2026-10-23库存manifest和12个CSV.gz，共254,135,871字节；扫描9,439,817条版本元数据行 | 与主题ID匹配185,876篇，其中2,100篇选用大于1的版本；81篇库存未命中保持单独标记，版本1探测不等于证明没有更新版本 |
| PMC扩展全文 | 新24小时波次控制器已实际运行；排除既有发现集合，剩余160,998个ID进入1000篇波次 | 元数据、许可/撤稿状态、XML MD5逐篇检查；新波次在冻结规范化输入前等待可重试队列，不将冷却当完成 |
| CGSpace全目录 | 访问官方API成功；初始160,775个公开条目、1,608个100条分页冻结下载计划；冻结点135页已下载 | API为活目录分页，须按UUID与变化核对；不能用初始页数证明瞬时全站一致快照；题录不冒充全文 |
| CGSpace小麦全文 | 一个声明的100条检索页面中26个CC BY 4.0条目；44个附件校验，21条全文派生记录、920,203字符 | PDF及仓库TEXT原件分别保存与哈希；缺失/失败附件留痕；全文在隔离区，不进入咨询索引或训练 |
| 既有队列 | 冻结点AGRIS新增924文件、维基9分片约18.4GB、PMC第二窗512篇全文 | 仍在执行；与旧原件/不同表现形式不重复累计知识量 |

旧631篇PMC完整规范化与24,527个自动索引片段的manifest现已归档；首波111个索引片段与旧254,241个自动索引片段不直接相加为合格唯一库。正式R1/R3/R4仍保持0；独立Hit@5、专家接地校准、学生训练及真实48GB单卡推理未证明。

## 完整性、权利与实际失败

FAOSTAT统计保留原始字段、代码前导零/引号、数值精度、缺失值、地区/年份、单位、Flag、Note与代码表；SQLite按逻辑CSV记录位置追溯ZIP成员，不按物理行号猜测。部分官方归档CSV与目录标称行数不一致，**仍隔离，未宣称目录记录完整性通过**。下载校验表示原件长度/哈希冻结及容器完整读取，不表示统计事实、使用权或课题资格通过。

历史归档8个数据集15个成员不符合UTF-8。完整字节扫描后为显式成员配置cp1252推断，逐成员严格解码再编码字节一致；记录原件/成员哈希、失败样本十六进制及非人工审核标记，未静默替换字符。FDIQ官方代码表出现相同列名；处理器修复为保留每列序号、原始标题和值，防止字典覆盖。第一轮工作进程使用旧解析器，专用本地交接进程等待其释放锁后，按同一冻结计划仅重试失败并修订聚合；已发布数据库字节保持不变。原始失败仍留存。

AGROVOC完整原件包含其他机构语言。六种FAO语言只开放带FAO归属的本地精确术语查询，使用显式逐语言用途审核并校验数据库和源文件SHA；其余语言、咨询文档索引、训练、蒸馏、再分发和外部教师用途不从可下载推定。该图不是文档知识库。

CGSpace robots.txt允许所用`/server/api/`接口；不抓取禁用的前端搜索、管理或用户路径。HTTP客户端在同一worker复用匿名CookieJar/JSESSIONID；串行间隔2秒，遇429/503尊重完整Retry-After，403不换域/IP绕过。原先CGSpace429只代表旧时点，新的来源台账保留旧结果并引用实际成功队列。FAO Open Knowledge接口SSL失败、FAOSTAT旧API超时、USDA Figshare接口403均留在本地探针，不捏造已获取正文。Zenodo公开搜索已访问，但未据此批量授予文件用途。

对一组真实29页PDF/TEXT进行了全页文本抽取诊断，并目视检查首页与许可页。原PDF有CC BY 4.0声明，但仓库TEXT与本地抽取文本即使去空白/大小写仍不完全相同；未将其认定为版式或表格引用准确。该抽查只支持格式和权利证据诊断，不能推及整批质量；也不把研究工作论文当农技处方。PDF原件和派生全文仅本地保留。

新PMC波次选择每日库存中的最高数值版本，并绑定元数据整对象MD5；库存后的新增/修改需要新证据。老冻结计划保持不变；扩展支路将过宽的`dent`子串排除改为医学词边界，不再把identification/rodent或sourdough一概按旧规则排除。库存与搜索均是元数据，下载正文后仍须XML许可一致性、质量、位置与跨快照检查。

## 验证与恢复

本轮最终全套480个单元测试通过，新增覆盖ZIP路径/符号链接/CRC与展开预算、gzip截断、纯文本伪HTML/NUL/编码、CSV缺失/精度/多行/重复列、图谱词项关联/用途/哈希门禁、搜索日期分割/断点/冷却，以及库存版本绑定且旧计划不变。新脚本通过compileall；原始看板追加清单与基线前缀逐条一致。

全套日志：`data/interim/global-expansion-20261024-01/_unit-tests-final-02.log`。PDF使用本机捆绑pypdf 6.10.0（BSD-3-Clause）和Poppler作只读工具；未加入项目运行依赖、未安装新包或调用教师/付费服务。费用0。

主要入口：

```bash
# 只能在已有worker退出/释放锁后恢复，不重复启动同一队列。
python scripts/run_acquisition_waves.py --plans configs/acquisition/global-expansion-20261024/faostat.json configs/acquisition/global-expansion-20261024/cgspace-catalog.json --run-id global-expansion-resume-NEW --max-hours 24
python scripts/normalize_statistics_waves.py --plan configs/acquisition/global-expansion-20261024/faostat.json --run-id global-faostat-normalized-20261024-01 --encodings configs/acquisition/global-expansion-20261024/faostat-encodings-v2.json --retry-failures --max-hours 24
python scripts/query_statistics.py --database data/processed/statistics/global-faostat-normalized-20261024-01/QCL.sqlite --area 'China, mainland' --item Wheat --element Production --year 2024
python scripts/normalize_vocabulary.py --database data/processed/vocabulary/global-agrovoc-normalized-20261024-01/graph.sqlite --query 小麦 --language zh --review data/manifests/global-agrovoc-normalized-20261024-01/glossary-use-review.json
```

PMC扩展控制器的完整真实命令和PID见checkpoint；冻结搜索185,957个ID存入`data/manifests/global-pmc-broad-discovery-20261024-01/expected-pmcids.json`，每日库存可按配置恢复版本选择。原件、逐条元数据、全文、SQLite、探针、日志和运行期动态配置保持本地受控；Git仅保存实现、配置、聚合台账/报告、公开对象标识和不可变研发会话。单个控制器有24小时时限，既有旧控制器8小时；目标持续active不等于进程无期限运行。后续须检查退出/冷却/资源状态并从持久队列续跑，不用空循环或计数凑百万。

接下来继续：剩余AGRIS/维基、两条PMC正文波次、CGSpace全目录与全文扩窗；统一处理新正文、补真实PDF页/表格定位、全局近重复/译文召回及分布校准。继续尝试国家/高校农技推广、官方农药标签、CABI/EPPO、气象土壤遥感及其他合法机构支路。当前未证明全球来源穷尽，也未满足南疆作物/现行农药标签、独立评测和训练要求。教师门禁保持关闭。

## 官方依据

- [FAOSTAT批量目录](https://bulks-faostat.fao.org/production/datasets_E.json)、[FAO统计数据库条款](https://www.fao.org/contact-us/terms/db-terms-of-use/en)：默认许可和第三方例外分开，逐数据集用途待审。
- [AGROVOC访问与语言权利](https://aims.fao.org/standards/agrovoc/access-agrovoc)、[官方访问入口](https://www.fao.org/agrovoc/index.php/access)、[已取得的CORE原件URL](https://agrovoc.fao.org/latestAgrovoc/agrovoc_core.nt.zip)。实际Last-Modified为2026-10-07；旧中文发布页仍列2020，不把旧页日期冒充当前内容版本。
- [W3C N-Triples规范](https://www.w3.org/TR/n-triples/)：词法解析来源；不执行RDF远程导入或网页指令。
- [PMC当前AWS服务与版本/许可/搜索上限](https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/)、[官方README](https://pmc-oa-opendata.s3.amazonaws.com/README.txt)：每日库存有滞后，逐篇版本和许可须再查。
- [CGSpace开发者说明](https://ifpri.libguides.com/using-CGSpace/web-developers)、[实际API](https://cgspace.cgiar.org/server/api)、[robots.txt](https://cgspace.cgiar.org/robots.txt)：分条目、附件与页面访问范围核验。
