# 会话记录：2026-10-06 官方数据集优先 + 68 来源站内爬取

## 用户可见需求（原话）

> "主要是全网爬取相关的项目的数据 …… 目前已经搭建好了基础的项目流程 但是数据很少 进行处理"
> "能否优先官方的数据集，在官方数据集中获取不够，再全网爬取"

## 澄清与决策

- 第一条指令理解为：扩大真实语料获取规模。第二条指令修正优先级：**官方数据集优先，不够再爬**。
- 决策：已下载官方数据集（AgriEval/CROP/LIVED）全部转换为统一 QA 池做测量；爬虫仍指向台账内官方站点（与"官方优先"一致），定位为补 R1 语料缺口。
- 爬虫纪律不变：access 用途、全 quarantine、快照+SHA-256 审计日志、礼貌抓取（1.2s 间隔、每主机 220 页上限、总量 2,600）。

## 实际执行命令

```bash
python scripts/crawl_sources.py            # 站内 BFS，2,600 请求，~75 分钟
python scripts/convert_official_datasets.py
python scripts/measure_crawl_yield.py
PYTHONPATH=src python -m unittest discover -s tests       # 331 tests OK
PYTHONPATH=src python -m raed_agritrust.cli verify-all --root .
PYTHONPATH=src python -m raed_agritrust.cli sources-check --ledger data/manifests/sources.discovered-2026-10-06.json
```

## 关键结果

- `data/interim/official-qa-pool.jsonl`：24,325 条中文 QA（AgriEval 18,282 + CROP 5,045 + LIVED 998），农药题 1,201、农药×剂量 324、开放问答 3,106；去重问题 23,049。
- 站内爬取：2,600 请求 → 2,510 文档 → 15,212 片段 / **11,603 去重**（457 万字符），农药×剂量片段 155；19 主机打满上限。
- R1 缺口：4.5 去重片段/请求 → 100 万片段需约 16.5 万页，来源面必须扩大（省级站点专项发现、文档附件、GB 2763-2026、natesc）。
- 权利状态未变：全部 quarantine，无任何入库/训练声明。

## 修复记录

- `crawl_sources.py` 初版 bug：种子 URL 因上一轮 fetch-log 去重导致 BFS 空转（0 请求）。修复：种子始终入队，仅新发现链接去重。

## 变更文件

- 新增：scripts/crawl_sources.py、scripts/measure_crawl_yield.py、scripts/convert_official_datasets.py、docs/research/2026-10-06-official-datasets-conversion.md
- 修改：README.md（入口表加一行）
- Git 外产物：data/interim/{official-qa-pool.jsonl, crawl-log.jsonl}、data/raw/discovered/crawl/

## 限制与下一步

- 外部基准题不得进训练/索引（防泄漏），官方数据集答案不得直接当最终蒸馏样本；R2 需教师重答+三重过滤。
- 下一步：①省级站点专项发现扩大来源面；②GB 2763-2026 现行文本下载登记；③权利审核放行第一批来源（材料已备好，待课题负责人签字）。
