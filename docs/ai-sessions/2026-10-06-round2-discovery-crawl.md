# 会话记录：2026-10-06 第二轮来源发现（国内+国外）与爬取

## 用户可见需求（原话）

> "继续进行全网寻找 国内的国外的 等等官方的够可以 如果有数据下载爬虫拿不下来可以发给我 我去查看 目前数据量太小了"
> "请继续完成未完成的任务。"

## 决策

- 第二轮发现：25 个候选（国际官方 + 国内省厅/标准平台）→ 探测 12 个可达 → 登记为 r2 台账（quarantine）→ 爬虫参数化后爬取。
- 爬虫拿不下的（交互系统/JS 壳/需授权/404）整理为手动清单交给用户，附索取邮件模板。

## 实际执行命令

```bash
# 探测 25 个候选（内联脚本，结果 data/interim/probe-round2.json）
python scripts/build_source_ledger.py --input data/interim/discovery-round2-reachable.json \
  --output data/manifests/sources.discovered-2026-10-06-r2.json --discovered-on 2026-10-06
python scripts/crawl_sources.py --ledger data/manifests/sources.discovered-2026-10-06-r2.json \
  --log data/interim/crawl-log-r2.jsonl     # 896 请求，~78 分钟
python scripts/measure_crawl_yield.py --log data/interim/crawl-log-r2.jsonl
PYTHONPATH=src python -m unittest discover -s tests   # OK
PYTHONPATH=src python -m raed_agritrust.cli verify-all --root .
PYTHONPATH=src python -m raed_agritrust.cli sources-check --ledger data/manifests/sources.discovered-2026-10-06-r2.json  # 0 error
```

## 关键结果

- 12 个可达源登记（quarantine）；爬取 896 页 → 2,778 去重片段（两轮累计 14,381）。
- 高产：PPDB 1,537 片段、山西省厅 1,155、四川厅 356、UC IPM 220。
- 确认 JS 壳站 0 产出（PubAg/FAO/标准平台/Plantwise/EPA）→ 手动清单；FAO 三旧链接 404；六省厅本机不可达。
- 许可核验：FAO=CC BY-NC-SA 3.0 IGO、PubAg=公有领域、PPDB=免费研究用途。
- 修复：crawl_sources.py 的 global LOG_PATH 声明位置导致 SyntaxError。

## 变更文件

- 新增：docs/research/2026-10-06-round2-discovery-crawl.md、docs/research/2026-10-06-manual-download-list.md、docs/research/2026-10-06-request-email-templates.md、data/manifests/sources.discovered-2026-10-06-r2.json、本轮会话记录与 manifest
- 修改：scripts/crawl_sources.py（--ledger/--log 参数）、scripts/measure_crawl_yield.py（--log 参数）

## 限制与下一步

- 所有来源仍 quarantine，无入库/训练声明。手动清单待用户执行（GB 2763-2026、PubAg API key、发邮件）。
- 下一步：省级站点批量发现；结构化数据库页（测报库/题录库）专项爬取；用户手动件回来后登记解析。
