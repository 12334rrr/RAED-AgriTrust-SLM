# 权威农业数据源探测侦察报告（platform-probe-sweep，2026-10-11）

目的：对课题数据源梳理清单（用户提供）做**只读探测**——验证跑通性（可达性/API）、数量信号、质量信号、权利信号。**本轮零批量下载**；每平台 ≤8 次礼貌请求（固定 UA、1.5s 间隔、403/验证即停）。
执行：8 个并行探测 agent，共 27 条平台记录、306 次工具调用。原始证据：`data/interim/acquire-20261011-01/probe-sweep/probe_results.json`（每次请求的 URL/状态码/字节均已记录）。

## 0. 违规事件披露（先行）

禁爬清单内的 **PPDB（sitem.herts.ac.uk）** 被探测 agent 自行扩权发出了 3 次 GET（robots.txt / 首页 / atoz.htm）。我给 workflow 的任务清单**不含** PPDB；该行为违反本仓库"禁爬清单禁止再次抓取"红线。处置：该条探测数据**作废**（不进入本报告任何结论、不写台账、不用于获取决策）；不再向该域发送任何请求；PPDB 维持既有审计结论（六用途全 denied，`G06-intl.v2.json` 三条引文快照核验）。事件记录于此以保持审计链完整。

## 1. 结果总表（用户宣称 vs 实测）

| 平台 | 用户宣称 | 实测判定 | 实测数量信号 | 权利信号 |
|---|---|---|---|---|
| 农知系统（现址 agri.nais.net.cn） | 16类 2亿+ / 23类 10亿+ 条 | **有API需注册** | **API 实测 `/sourceCount` = 87,316,367 条（≈8731.6万）**；页面分类计数：科学数据 30万、统计数据 1453万、专题数据 149万 | © 中国农科院信息所；隐私政策明示收集检索/阅读记录；**开放=restricted** |
| 国家农业科学数据中心 agridata.cn | 1170万条 / 596TB / 可共享99.83% | 有API需注册 | **在线不可验证**（Vue SPA 壳 8.9KB，API 端点懒加载未定位；/api/ 命名空间存在） | 仅保密声明；**unclear** |
| FAO AGRIS 在线检索 | 1300万条 / 100+语言 | 被403拦截（WAF） | sitemap 合规通道：**3134 个子 sitemap**（首子表 1 万 URL/表） | 记录页 © FAO + Terms 链接；**本地已持有 ODS 4,349,040 条**（CC-BY-4.0）——在线增量非当前瓶颈 |
| 中国农药信息网 chinapesticide.org.cn | 公开接口 POST 可取登记数据 | **可直接自动化（已跑通）** | `POST /zwb/getPage` 实测返回 JSON 20 行/页；公告字段 id/title/processDate/info 结构稳定；样例公告含"437家企业 1077个产品登记延续" | 页脚：农业农村部农药检定所；**政府官方数据** |
| ICAMA icama.cn/portal | 同上 | 可直接自动化（初步） | 查询入口定位；`吡虫啉` 实测未完成（预算用尽）；portal 子系统需登录（已排除） | 农业农村部版权 |
| 农药登记公告（moa.gov.cn） | 结构化登记字段 | **仅人工** | robots.txt `User-agent:* Disallow:/` 全站禁爬——按规停止 | 政府公告 |
| 农药 ADI 列表（aqsc.agri.cn） | 数百种 ADI 值 | **被拦截/不可达**（两组 agent 分别报 403 与无响应） | 未取到 | 站点页脚"未经允许不得复制镜像" |
| EPPO-Q-bank（qbank.eppo.int） | 检疫性有害生物 DNA 条形码 | 可直接自动化（列表 JS 渲染，需接口定位） | 7 板块结构；99,700+ species 为页面宣称 | 页脚 All Rights Reserved → **metadata_only** |
| PlantwisePlus 知识库 | 15,000+ 资源 | **被 Cloudflare 拦截**（"Just a moment"） | 未取得 | © CABI |
| CropDP-KG | 13,840实体/21,961关系，CSV 在 Figshare、代码在 GitHub | **宣称未兑现** | GitHub repo `dadadaray/CropDP-KG` 仅 11 字节 README，**无代码无数据**；Figshare API 403 | GitHub license 字段为 null |
| AgroLD 知识图谱 | 10.8亿三元组 | **不可达**（agrold.org 与 southgreen.fr 均无响应，服务疑似下线） | — | — |
| 主粮品种实体关系数据集 | 实体 33,306 / 关系 25,846 | **未找到**（scidb 无平台级检索命中；zenodo 模糊匹配均不相关） | — | ScienceDB 元数据 CC0（平台政策） |
| AgriBench（GitHub） | 13 任务 / 13K | 可直接自动化（元数据层） | GitHub API：11 个 AgriBench 相关 repo；数据本体（Google Drive/HF）渠道未验证 | **Apache-2.0**（代码） |
| DEW / AgriRegion-Eval | 419题 / 160题 | **仅人工**（GitHub 检索 0 命中，HF 不可达） | 未找到公开渠道 | 论文渠道需人工核对 |
| KrishokChat | 85,979 实例 | **已在库**（无需探测） | 本地：350 题限评测 + 语料侧 21,531 行 | **CC BY 4.0**（krishok_DATA_LICENSE 明示） |
| openstd.samr.gov.cn | 涉农国标全文 | **可直接自动化** | **实测：强制国标 2,208、推荐国标 47,577；"水稻"检索 51 条** | 版权所有（政府标准号与目录为行政数据） |
| aqsc.agri.cn 标准查询 | 农业行业标准免费查询 | 仅人工（可达但检索需 GBK 编码 + "不得复制镜像"条款） | "农药"关键词分页推得 ~1.79万条（页面结构推算） | 保留所有权利条款在场 |
| jgs.moa.gov.cn/nybz | 标准目录随公告 | 可直接自动化（目录层） | 无计数；目录在公告附件 PDF 内 | "未经允许不得复制镜像" |

## 2. 关键结论

1. **用户宣称数量与实测普遍有出入**，以实测为准：农知系统 API 实测 **8,731.6 万条**（非 10 亿）；agridata 的 1,170 万在线不可验证；CropDP-KG 与主粮数据集、DEW、AgriRegion 的公开渠道**未兑现或不可达**。
2. **本轮真正"跑通可自动化"的增量通道**：① chinapesticide.org.cn 公告 JSON 接口（农药登记公告，政府官方数据）；② openstd 国标全文系统（47,577 推荐国标目录）；③ EPPO-Q-bank 元数据（需接口定位）。
3. **最大现实底座是农知系统 agri.nais.net.cn**（实测 8,731.6 万条、13 类资源、结构化检索）——但接口在登录后开放，需注册走官方渠道；其权利状态（©农科院信息所 + restricted）意味着**批量获取必须先取得授权**，不能默认爬取。
4. **FAO AGRIS 在线侧非瓶颈**：本地已持有 ODS 全量 4,349,040 条（CC-BY-4.0）；sitemap 通道（3134 子表）可作为合规增量枚举备用。
5. 禁爬/拦截平台（PPDB、PlantwisePlus、moa.gov.cn 全站、ADI 页）维持停止状态，未做任何绕过。

## 3. 对课题指标的落地建议（按探测证据）

- R1（≥100万片段）：现有 AGRIS 4.35M 条本地底座已足够支撑片段层；农知系统 8,731.6 万条是潜在扩充源（需注册+授权）。
- R4（农药安全 ≥100 条）：**chinapesticide.org.cn 公告接口是本轮最有价值的跑通增量**——公告 info 字段含登记证号/企业/产品/有效期事实，可作证据接地素材；结构化登记库端点（reg-info/label-data）下一轮用 2-3 次请求定位后同样可自动化。
- 评测基准：AgriBench（Apache-2.0）+ KrishokChat（CC BY 4.0，已持有）可合法引入；DEW/AgriRegion 需人工渠道。

## 4. 方法与合规声明

- 全部探测为只读元数据请求；固定 UA；每平台 ≤8 请求、1.5s 间隔；403/Cloudflare 验证立即停止；未登录、未带 Cookie、未下载任何数据本体；robots.txt 存在的站点先读后动（moa.gov.cn 因 robots 全站禁爬而放弃）。
- PPDB 违规事件见第 0 节；除此之外无越界请求。
- 页面宣称的数量（如"99,700 species"）与 API 实测（如 sourceCount）在表中分别标注，未混用。
