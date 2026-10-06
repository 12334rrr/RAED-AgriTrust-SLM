# 第二轮来源发现与爬取：国内+国外官方（2026-10-06）

## 结论

1. 新登记 **12 个可达官方来源**（`data/manifests/sources.discovered-2026-10-06-r2.json`，全部 quarantine，`sources-check` 0 错误）：国际 7 个（PubAg/FAO 知识库/EPA/UC IPM/Plantwise/PPDB/EPPO）+ 国内 5 个（卫健委标准平台、安徽/四川/山西省厅、natesc）。
2. 实测爬取 896 页 → **2,778 去重片段**（562 万字符）。两轮累计 **14,381 去重片段** + 官方数据集 **24,325 条 QA 池**。
3. **高产主机**：PPDB 农药参数库 220 页→1,537 片段（结构化农药性质，直接喂 R4）、山西省厅 206→1,155、四川厅 220→356、UC IPM 154→220。
4. **确认 JS 壳站**（PubAg、FAO 知识库、卫健委标准平台、Plantwise、EPA）：页面 200 但正文 0 片段——必须走 API 或人工，已列入[手动清单](2026-10-06-manual-download-list.md)。
5. 河南/浙江/江苏/陕西/广西/广东六省厅本机探测 URLError/502，需用户侧确认；三处 FAO 旧链接 404（改版迁址）。

## 方法

- 候选清单 25 项（`data/interim/discovery-round2.json`）→ TLS 宽容探测（`data/interim/probe-round2.json`）→ 可达 12 项 → `build_source_ledger.py` 登记。
- `crawl_sources.py` 增加 `--ledger/--log` 参数；第二轮跑 `crawl-log-r2.jsonl`。
- 许可核验：FAO 出版物 **CC BY-NC-SA 3.0 IGO**（官网中文许可页原文核验）；PubAg 内容 **US 公有领域**（USDA 政府作品）；PPDB 免费研究用途（条款页可达）；UC IPM/Plantwise/EPPO 版权保留，仅 access 快照。

## 分主机结果（896 请求 → 814 文档 → 3,282 片段 / 去重 2,778）

| 主机 | 请求 | ok | 去重片段 | 备注 |
|---|---|---|---|---|
| sitem.herts.ac.uk (PPDB) | 220 | 220 | 1,537 | 农药参数页，密度最高 |
| nynct.shanxi.gov.cn | 220 | ~206 | 1,155 | 两轮最高产的国内主机 |
| nynct.sc.gov.cn | 220 | ~220 | 356 | |
| ipm.ucanr.edu | 220 | 154 | 220 | 部分页面 JS 渲染 |
| www.natesc.org.cn | 14 | ~8 | 11 | 数据集详情多需注册 |
| 其余 JS 壳站 ×5 | 各1 | 1 | 0 | 走手动/API |
| nync.ah.gov.cn | 1 | 0 | — | 探测 OK 但爬取时 error，疑似反爬 |

## 与 R1 缺口的关系

两轮合计 14,381 片段，距离 100 万还差 **98.6%**。网页抓取单位产率 4–6 片段/页，靠爬取补满需要 20 万页级——**结论不变且加强：必须并行推进**①省级站点批量发现（数十个主机当量起步）；②文档附件（PDF/DOC 规程）；③手动清单里的 GB 2763-2026、PubAg API、司农语料。PPDB 的表现证明**结构化数据库页面**的单位产率（7 片段/页）高于普通新闻页，是下一个爬取扩展方向（各省植保站测报数据库、标准题录库）。

## 产物

- `data/manifests/sources.discovered-2026-10-06-r2.json`（12 条登记）
- `data/interim/crawl-log-r2.jsonl` + 快照 `data/raw/discovered/crawl/`（Git 外）
- [手动获取清单](2026-10-06-manual-download-list.md)（给用户的操作指引）+ [邮件模板](2026-10-06-request-email-templates.md)（司农/LIVED/EPPO）
- 复现：`python scripts/crawl_sources.py --ledger data/manifests/sources.discovered-2026-10-06-r2.json --log data/interim/crawl-log-r2.jsonl`（重跑前删除旧日志）；`python scripts/measure_crawl_yield.py --log data/interim/crawl-log-r2.jsonl`
