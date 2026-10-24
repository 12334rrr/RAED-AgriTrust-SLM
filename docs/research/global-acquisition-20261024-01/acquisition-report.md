# 全球农业数据获取与统一处理：执行检查点

日期：2026-10-24，Asia/Shanghai。基线 `e3a5c6c`。这是实际获取、处理、自动用途分流与后台执行的阶段交付；**数据阶段、百万合格知识与课题验收均未完成**。数量冻结于 [checkpoint.json](checkpoint.json) 的时间；后台继续运行，实时数量见 [本地获取看板](http://127.0.0.1:8767/acquisition)。

## 实际新增与分母

截至 22:15:38：

|支路|已校验对象 / 声明对象|已校验字节|含义|
|---|---:|---:|---|
|Wikimedia current|3 / 22|4,788,314,801|中文 3/3；英文 0/19，正在取得。所选中英文全部分片共 51,399,999,254 字节；未完成部分不算已持有|
|AGRIS 旧机缺件恢复|216 / 1,154|1,579,427,132|加上原 88 份，本机匹配迁移参考的原件为 304/1,242；这是文件数，不是正文/摘要数量|
|PMC 首窗元数据|1,000 / 1,000|1,669,664|逐文章版本元数据；不是全文或知识片段|
|PMC 首窗 JATS|117 / 631|19,288,737|所选 CC BY/CC0 和当前咨询范围的全文分区，仍在获取|
|PMC 格式校准 JATS|6 / 6|1,223,741|与首窗已有 6 个原件 hash 重复；两个目录合计 123 个物理对象、**117 个不同 SHA-256 全文**，不重复计知识|

这些阶段与表示不能相加为知识总量。`.part`、未通过参考哈希、未完成的下载分别留在队列，不算已校验原件。来源调查/搜索响应与语料原件分开；Web 工具读取的官方说明也不计数据资产。

[来源目录](../../../data/manifests/global-source-discovery-20261024-01/source-catalog.json) 对 25 个来源族逐一检查了至少一个官方入口：17 项入口访问成功、6 项访问受阻、1 项 URL 失败、百度 1 项权利阻塞。访问一个入口不代表该来源族的其他平台、全部分区或语料许可都核验完毕。各记录保存实际 HTTP/错误类型及本地证据 hash；部分 URLError 未细分底层原因，不能推断为永久不可用。

PMC 指定标题查询按 28 个不重叠出版时间分区发现 **30,431 个不同 ID**，不是全球农业论文全集。初次 2008 分区失败后，复用其他 27 份原始响应，仅补取失败分区；新 manifest 保留旧失败版本。[固定 ID 清单](../../../data/manifests/global-pmc-discovery-20261024-02/expected-pmcids.json) 与 [分区记录](../../../data/manifests/global-pmc-discovery-20261024-02/search-partitions.json) 已归档。尚未覆盖无日期/未来日期和六个标题主题以外的农业论文；后续波次执行器继续消费已发现 ID，不把第一个 1,000 条窗口视为来源穷尽。

## 冻结统一波次与边际产出

`global-wave01-20261024-02-full` 冻结 432 个原件：400 份既有新疆 HTML、当时恢复完成的 25 份 AGRIS、1 个真实维基分片、6 篇 JATS。400 网页为旧原件重处理，没有新增下载，也不与旧库直接求和。

|单位|实测|
|---|---:|
|声明输入条目|81,100|
|规范唯一记录|80,988|
|AGRIS 规范记录 / 纯题录 / 含摘要记录|80,688 / 12,165 / 68,523|
|HTML 物理输入 / 规范唯一记录 / 解析失败|400 / 288 / 76|
|JATS 全文规范记录|6|
|维基首版筛选的规范候选|6|
|候选片段引用 / 不同片段文本|36,597 / 36,556|
|v1 正式 index / R3 / R4|0 / 0 / 0|

不同记录/文本去重及输入终态见 [规范报告](../full-unification/global-wave01-20261024-02-full/report.zh-CN.md) 和 [机器摘要](../full-unification/global-wave01-20261024-02-full/reviewed-summary.json)。76 个 HTML 解析失败显式保留，不回退导航全文、不当作成功正文。

本轮在分组和切块前只读比对 6.5 GiB 的冻结全库 SQLite：315 条新批记录关联旧库作品/精确正文/精确片段，1 条旧库精确重复记录与 33 种旧片段文本不再新增切块。已发现关联继承旧拆分；多个旧组冲突的新资料保守进入评测排除分区，旧 test 不改写。新波次内部继续沿用全局磁盘去重与条件保护。**跨旧库近重复召回、翻译关系、事实与专家相关性仍为 not_measured**；36,556 是工程候选文本数，不是正式新增合格 R1。

## 百科校准与全文用途

真实维基小分片完整扫描 31,532 页，其中主命名空间非重定向 7,037 页。首版机器筛出 6 页；可读标题/原件核查发现包含“农”字的人名和农业院校等误选。原运行与其 47 个百科候选片段保持冻结，并一直禁止进入本轮咨询索引。

新增 `mediawiki-body-selection-v2`：题名不再只匹配单个“农/農”字，人物、院校、行政实体模板单列排除，再要求正文主题支持。相同原件复测为 1,411 个实体/院校排除、5,624 个正文/质量排除、2 个背景候选（中日渔业协定、热带雨林林业）。这是机器规则与可读抽样校准，非专家误差率测量。完整中文波次改用新 run ID `global-wiki-zh-20261024-v2-full`；旧未完成首版盘点保留并记录中止，不覆盖旧结果。

百科原始 wikitext、页面/修订 ID、修订时间、分类、引用范围和表格均保留；尚未展开模板，不声称已形成经验证的纯文本或农业现行标签。SQL 读取器支持 CREATE 列结构、扩展 INSERT、逗号/转义与显式列，合成测试通过；真实 SQL 转储/分类图尚未校准。当前正文支路直接使用新 current XML 与其原始分类，不依赖旧硬编码 SQL 假定。

6 篇 JATS 都完成 XML、元数据 hash、上游 MD5 与文章内 CC BY 4.0 双重查证，保留完整 body、章节、表格行列/脚注、XPath 与文本范围；合并单元格的精确结构可回到原 XML，检索块内表头/前提绑定仍需进一步校准。2 篇低风险正文形成 111 个片段；另 4 篇触发既有高风险规则，维持隔离，没有替换农药条件或放宽阈值。

通过现有 ADR-0006、v2 自动台账、逐用途 gate 和精确 span 校验实际发布 **111 个新增可索引片段**，4 分片 BM25 已落盘可查询；`indexed_chunk_ids` 与合格输入集合完全一致（111/111）。完整新波次的 36,445 个其余候选片段维持索引隔离。自动台账只确认这些文章文本的 download/index；train/distill/redistribute/external_teacher 仍 unknown，未自动扩散权利。媒体和第三方例外不被一并放行。

[消费清单](../../../data/manifests/global-wave01-20261024-index/consumption.json) 是局部索引 `partial_ready`，不是整套 auto-release 的 READY。检索 smoke 返回真实片段，但不是独立 Hit@5；本轮没有专家签认、教师生成、训练或 GPU 验收，正式 R1/R3/R4 仍为 0。

## 已实装与已验证的入口

- `acquisition.py`：SQLite source/object/attempt/checkpoint、计划 hash 绑定、POSIX 单实例锁、零网络 dry-run、预算/磁盘保留、`.part` 原子发布、完整压缩 XML 校验、SHA-256/MD5、Range/版本校验、持久完整 Retry-After、源级拒绝/冷却、有限重试、原件登记。没有解压归档、执行源内代码或新增依赖。当前执行器在 macOS 实测；Windows 原生锁未验证。
- `download_zhwiki.py`：发现官方完成的最新 current 导出，冻结所有预期分片/字节/SHA-256，取消固定旧 URL 和无限重试。小分片完成后自动进入整套中英文队列。discovery 与零网络 dry-run 明确区分。
- `filter_zhwiki_agri.py`、`mediawiki.py`、`jats.py` 与原统一管线：类型适配、原始身份/位置、输入守恒、跨快照分组/去重和真实加载；不把未知 QA 猜成文本。结构化 observation/graph/media 的新类型契约与 loader 仍未完成，不宣称全格式已经统一。
- DOAJ：CLI dry-run 不再发探测请求；文章许可与期刊许可分开、取消静默截断；正文入口必须提供独立审核资产计划。旧深分页/全量文章连接器尚未做本机真实全量验证。
- OpenAlex：改为显式 DOI 文件/hash、keyless 免费串行查询、请求上限与持久冷却；全文要求独立计划，取消旧邮箱/rps/旧机文件假定。本轮未执行大规模 OpenAlex lookup，不把旧机 105 万 DOI 当本机持有。
- 看板：大分片/JATS/元数据文件可用 `file_asset` 预览；这是文件级登记，不虚构记录页数。193 条原登记逐字段保持不变，追加新对象；原件漂移拒绝，运行中新增登记可刷新浏览。新增 `/acquisition` 展示真实队列与许可索引状态，浏览器实际渲染已核对。

相关测试覆盖下载/校验/Range/锁/429/完整 partial 恢复、权限未知、文章许可冲突、MD5、XML 命名空间/危险声明、SQL 扩展元组、单位/否定/表格、跨冻结 test 关联及文件级预览。**464 项单元测试通过**；冻结波次 verify-only 通过，26 个输出文件校验成功，原文 hash、引用切片、输入守恒、record/chunk 唯一性和组间拆分检查通过。夹具测试不证明事实正确、所有语言覆盖或百万规模性能。

真实运行修复还包括：盘点计数变量覆盖（原失败保留）；并发看板登记锁冲突被误记资源阻塞（8 个对象重新登记，加入有限等待）；异常分支的 `http` 局部变量遮蔽模块（修复别名并补运行级回归）；用可恢复队列恢复 AGRIS/PMC。首轮 AGRIS 校验失败的部分响应字节未完整入计量，不提供虚假的全任务精确请求/传输总数；队列中的已记录请求、attempt、费用与发现探测分别报告。所有新增付费与教师调用为 0。

## 后台任务与恢复

PID、精确命令、日志、进程存在性及时间见 checkpoint；这是实际本地进程，不是声称聊天结束后 AI 会自动推理。下载 worker 在冷却时退出，有限期 supervisor 保存下一次可执行时间；三个监督支路设 8 小时时间边界，触线写检查点，不清除原件，也没有创建 Codex 定时自动化。总磁盘保留 80 GiB，维基传输计划 80 GiB，AGRIS 24 GiB，PMC 单波 8 GiB，新增费用上限 0；这些是不同层预算，不是已用量。

- Wikimedia 原件 worker 与冷却恢复 supervisor 持续消费 22 分片；独立 watcher 在每个语言分片全部验证后冻结该语言输入，再执行整波统一。
- AGRIS supervisor 按完整缺件计划继续；参考版本不匹配的文件失败/隔离，原 `.part` 保留，不覆盖旧版本或伪称恢复一致。37 个失败与 4 个冷却对象是本检查点状态；后续状态实时变化。
- PMC 首窗 metadata 已完成；631 个选定正文继续下载，整波完成后自动规范化、与旧快照对账并发布允许的文本索引。后续 supervisor 再处理 30,431 个已发现 ID 中的剩余波次；NC/ND、版本/许可不明、非当前所选范围的对象保存原因，不把元数据当正文。首窗的食品加工等范围排除仍是待扩分区，不代表全球农业资料均已取得。

从同一根目录恢复前，先检查 PID 与 OS lease，复用已有活动进程；不要并行启动同一队列。实际命令均已实现：

```bash
PYTHONPATH=src python scripts/download_zhwiki.py --dry-run --plan configs/acquisition/global-20261024/wikimedia.json
python scripts/run_acquisition_waves.py --plans configs/acquisition/global-20261024/agris.json --run-id global-agris-supervisor-20261024-01 --max-hours 8
python scripts/run_pmc_waves.py --discovery data/manifests/global-pmc-discovery-20261024-02/search-partitions.json --first-search data/interim/global-acquisition-20261024-01/_pmc_search --prior-run global-pmc-20261024-01 --run-id global-pmc-supervisor-20261024-02 --max-hours 8
PYTHONPATH=src python -m raed_agritrust.cli data-unify --config configs/acquisition/global-20261024/wave01-unification.json --run-id global-wave01-20261024-02-full --verify-only
```

本机 Python 为 `/opt/anaconda3/envs/raed-agritrust-migration/bin/python`。消费 111 片段示例：

```bash
PYTHONPATH=src python - <<'PY'
from pathlib import Path
from raed_agritrust.auto_release.index_v2 import ShardedBM25Index
index = ShardedBM25Index(Path('data/processed/acquisition-release/global-wave01-20261024-index/index'))
print(index.search('maize DUS spatial stability', top_k=5))
index.close()
PY
```

仅克隆 Git 没有原件/SQLite/索引。按固定 URL/版本/checksum 恢复原件并新建运行；不得把不同时点重下载内容覆盖到旧冻结目录。PMC 固定 ID 清单在 Git，本地 `_pmc_search` 和逐条响应/证据仍在受控 data/interim；恢复时保留原始搜索窗口或从固定 ID 清单建立新的窗口与运行 ID。

## 未完成与阻塞

百度没有本项目的批量获取/训练授权，保持 blocked_by_rights，没有抓取百科正文、购买数据包或发送申请邮件。维基英文、剩余 AGRIS、PMC 其余窗口、FAO/USDA/CGIAR 等正文与多语/国际结构化库都尚未穷尽；DOAJ dump 需授权，OpenAlex 规模认证/预算与新分区需继续核验；CABI NC/ND/SA 按内容划分，不套全站许可；CGSpace 429、GBIF 403 不绕过。

中文农技当前为 400 份存量处理，网站访问/用途问题没有靠新闻或页脚推断解决。南疆棉花、小麦、林果、设施蔬菜的已确认正文条件覆盖尚不足；**完整现行中国农药标签本轮新增 0**，EPA 入口一次连接失败，不把旧标签/公告/ADI 当现行处方。PDF/OCR、通用文档、结构化统计/观测/术语图谱、多模态的类型化处理仍有待办；不能因两种新格式可读就宣布统一完成。

百万目标保持不变。R1 正式资格仍 0，距离 1,000,000 的正式口径缺口仍 1,000,000；R3/R4、独立 Hit@5、专家接地校准、学生训练与真实 48GB 单卡分别未通过/未测。工程完成、自动可用、课题验收分开。R7 按 ADR-0001 待确认。后续应继续当前可执行队列、版本变化原件分流与真实校准，扩大具有独立覆盖的合法正文，而非把候选/题录/统计行或译文累加达标。

## 官方依据

- [Wikimedia current 导出及完成标记](https://wikitech.wikimedia.org/wiki/MediaWiki_Content_File_Exports)、[文本复用条款](https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use)：按 SHA256SUMS 发现完整分片，文本与媒体/例外分开。
- [AGRIS Download](https://www.fao.org/agris/download)：ODS 是元数据复用；网页与 XML 内许可版本差异保留，关联全文另审。
- [PMC Article Datasets](https://pmc.ncbi.nlm.nih.gov/tools/textmining/)、[当前 AWS 取得渠道](https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/)：旧 FTP/OA 服务已变更，逐篇许可检查；正文通过官方 S3 获取。
- [DOAJ dump](https://doaj.org/docs/public-data-dump/)、[OpenAlex 认证](https://help.openalex.org/api/authentication/)：全量获取规则与普通查询不同，没有注册、激活或默认付费。
- [CABI 条款](https://www.cabi.org/terms-and-conditions/)、[EPA 标签入口说明](https://www.epa.gov/pesticide-labels/pesticide-product-label-system-ppls-more-information)：许可/时效/司法辖区分别核验。

原件、日志、SQLite、逐条数据与测试输出只在本地。Git 仅归档实现、配置、来源/固定对象清单和聚合结论；用户未跟踪的申请材料保持原样。新不可变会话归档后正常提交/推送既有私有 SSH origin，真实结果以 Git 与最终交付为准。
