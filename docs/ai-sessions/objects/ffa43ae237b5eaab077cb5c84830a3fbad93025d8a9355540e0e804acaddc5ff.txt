# 2026-12-11 原始库存来源核对与恢复

物理基线为 164,458 个文件，共 98,428,037,574 B。冻结清单 SHA-256 为 `fcaf3fa8e999af21e71025c8c973348631acc9185ba4ee4df6ef8e48cf1c4f7a`。沿用上轮路径集合及排除口径。全量验收仍待完成。

## 已登记的下载方案

| 来源及方法 | 新增基线路径 | 原件核对 |
|---|---:|---|
| PMC AWS | 105,662 | 官方每日清单匹配 56,953 个版本元数据对象的 MD5。元数据绑定到逐篇 CC BY / CC0、未标为撤回的同版 JATS，并匹配另外 48,709 个全文文件的 MD5。新获取文件仍按冻结长度及 SHA-256 校验。 |
| GOV.UK | 123 | 从历史链接或冻结文件原始 Content API 路径发出 GET。响应大小和 SHA-256 与基线逐件一致。 |
| CGSpace | 89 | 从原始 API 或对象链接 GET。响应大小和 SHA-256 与基线逐件一致。 |
| PMC 另行核对 | 71 | 从原始版本链接 GET。响应大小和 SHA-256 与基线逐件一致。 |
| AgMMU、AgriEval、The_Crop、LIVED | 175 | 4 个固定 Git 提交源站归档的外层大小与 SHA-256 相符，171 个归档普通文件成员与历史相对路径、大小及 SHA-256 一致。 |
| Hugging Face 原始评测文件及说明 | 16 | 绑定 AgMMU、CROP 和 KrishokChat 的公开提交，并逐件下载比对。 |
| HSE | 5 | 公共程序、批准目录与许可证据原页通过字节校验。 |
| Mxode | 1 | 官方固定提交的 LFS SHA-256 与基线一致，实测下载 172,426,479 B，复核 SHA-256 和 Parquet 文件签名。 |

下载区原有入口累计登记 2,860 个基线文件。克隆后的[批量命令](../guides/quickstart-data-download.zh-CN.md#克隆后批量恢复原版文件)涵盖共 108,697 个基线路径，另有 55,761 个缺少可执行的原版来源。PMC 大批次的清单是上游指纹核验，独立环境的实物匹配另行记录。

## 隔离下载与实物比对

从私有 SSH 浅克隆开始，启动前确认没有 `data/raw`。首轮 505 个目标复用了下载队列与原始归档成员写入逻辑，均通过路径、大小、SHA-256 校验。另用隔离探测脚本从 PMC 官方 S3 直连读取 5,200 个冻结目标，首轮校验 5,130 个，重试传输失败的路径后又核验 57 个。随后核验 Mxode、HSE、Hugging Face 与 GOV.UK 补充小批次。结果按相对路径去重。

| 核对环境 | 基线文件 | 完全匹配 | 缺失 | 内容不同或多出 |
|---|---:|---:|---:|---:|
| 私有 SSH 空克隆，源站取得原件后 | 164,458 | 5,715 | 158,743 | 0 |
| 主库只读复核 | 164,458 | 164,458 | 0 | 0 |

隔离环境的全基线对比退出码为 2。报告中的 102,982 个未落盘文件已有冻结方案，另有 55,761 个缺少可执行的原版方案。全量验收需要旧版响应、撤回对象、历史本地附属文件等的获准原始来源。前端及侧栏沿用现有实现，8767 首页与下载源 API 返回 HTTP 200。

逐件来源审计覆盖上轮留下的 161,903 个基线路径，文件为 `_final-source-audit.jsonl`，SHA-256 为 `34077f02a17d704d4c2244d50aa7a9bc0453099dc163b697aa30d85fe1667f63`。隔离物理比对 `_clean-final-acceptance-physical.jsonl` 的 SHA-256 为 `5bf57edad086c994d00124d71cb8081a6cfc05bba163e8a43a656a1b5f1b6542`。同目录的摘要按来源族汇总。私有克隆运行 1,134 项回归，18 项跳过，其余通过。

## 各来源的剩余证据

- PMC 有 3,120 个元数据对象在本轮官方清单中的指纹与冻结值不同。另有 3,234 个 JATS 文件与历史元数据给出的 MD5 一致，当前元数据无法确认该旧版；其中本轮通过原站 GET 补上了一部分。官方清单只保留一段时间。 [PMC AWS 说明](https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/) · [S3 Inventory](https://docs.aws.amazon.com/AmazonS3/latest/userguide/storage-inventory.html)
- ILRI 的 14,123 个详情和分页路径定位到历史请求 URL。探测的原页返回了不同字节。GOV.UK 按清单和内容标识逐件核对，原 Content API 仅提供当前版本。历史网页归档需要继续逐 URL 核对具体采集日期及原始发布载体。 [GOV.UK Content API](https://content-api.publishing.service.gov.uk/index.html)
- CGSpace JSON 可以从逐件 DSpace 自链接或历史计划回溯。部分版本、附件及历史本地副本需要原始载体。World Bank 的 3,396 个历史农业统计响应恢复了序列、版本和页码对应关系，抽查连接未返回可校验的原始字节。 [World Bank 历史数据 API](https://datahelpdesk.worldbank.org/knowledgebase/articles/1886686-advanced-data-api-queries)
- Figshare 的 1,407 个历史 OAI 响应包含生成时间，1,404 个携带翻页游标。游标有有效期，重跑检索响应的生成时间也会变化。 [Figshare OAI-PMH](https://docs.figshare.com/old_docs/OAI-PMH/)
- AGRIS、FAOSTAT 保留已知原版本漂移记录。其他发现网页、标准、HSE 边界文件、Hugging Face 对象、证据、农业数据小来源及本机附属文件逐条检查原采集登记。部分文件仅能定位到来源域名或数据集，仍需授权记录及旧原件。 [FAO AGRIS 下载](https://www.fao.org/agris/download)
- 基准归档使用固定提交和外层散列，成员仅按已列出的原始字节恢复。GitHub 可重新生成压缩层，压缩字节将继续严格检查。 [GitHub 源代码归档](https://docs.github.com/en/repositories/working-with-files/using-files/downloading-source-code-archives)

完整逐件台账、下载探测、上游原始清单以及含受限路径的比较结果留在 `data/interim/frozen-source-audit-20261211/`。私有仓库只包含通过审核的公开获取方案和散列。源站无法提供旧版时，后续恢复需要仍可读取的原始上游发布或团队获准读取的历史副本。
