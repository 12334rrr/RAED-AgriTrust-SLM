# 会话记录：2026-10-06 第三轮持续发现与三批大规模爬取

## 用户可见需求（原话）

> "还是不够啊 一直找下去直到满足项目的需求"

## 决策

- 持续发现+爬取循环：候选 70 项（31 省厅全量、部频道、美国高校推广站、农科院体系）→ 探测 39 可达 → 分三批串行爬取（每主机上限 400、总量上限 5,000/5,000/4,000）。
- 省厅修正域名取自种业商务网官方链接目录（公开交叉验证源），解决 round-3a 大量 URLError/502。
- 三批用后台链式脚本自动接力，不打断。

## 实际执行命令

```bash
# 候选生成与探测（内联脚本）→ data/interim/{discovery-round3*.json, probe-round3*.json}
python scripts/build_source_ledger.py --input data/interim/discovery-round3-reachable.json \
  --output data/manifests/sources.discovered-2026-10-06-r3.json --discovered-on 2026-10-06
# r3b/r3c 台账由内联脚本直接生成（继承 r2 模式），sources-check 全部 0 error
python scripts/crawl_sources.py --ledger data/manifests/sources.discovered-2026-10-06-r3.json \
  --log data/interim/crawl-log-r3.jsonl --max-total 5000 --per-host-cap 400   # 1,613 请求
python scripts/crawl_sources.py --ledger data/manifests/sources.discovered-2026-10-06-r3b.json \
  --log data/interim/crawl-log-r3b.jsonl --max-total 5000 --per-host-cap 400  # 4,077 请求
python scripts/crawl_sources.py --ledger data/manifests/sources.discovered-2026-10-06-r3c.json \
  --log data/interim/crawl-log-r3c.jsonl --max-total 4000 --per-host-cap 400  # 2,887 请求
python scripts/measure_crawl_yield.py --log data/interim/crawl-log-r3*.jsonl
```

## 关键结果

- 第三轮 8,577 页 → 31,131 去重片段；五轮累计 45,512 去重片段（R1 完成 4.6%）。
- 高产：黑龙江 4,805、贵州 4,078、新疆 3,490、广东厅 3,451、广东农科院 2,612、辽宁 2,097。
- 农药×剂量片段三轮新增 293。江西 101 页仅 62 片段、美国高校站 JS 导航产率≈0（教训：优先中文政府/科研技术文章型主机）。
- 不可达：甘肃(412)/西藏(502)/广西植保(502)/青海(b)/宁夏(旧域名)——已在手动清单标注。
- 修复：crawl_sources.py 全局变量声明位置两处 SyntaxError。

## 变更文件

- 新增：data/manifests/sources.discovered-2026-10-06-{r3,r3b,r3c}.json、docs/research/2026-10-06-round3-provincial-academy-crawl.md、本记录
- 修改：scripts/crawl_sources.py（--max-total/--per-host-cap 参数）

## 限制与下一步

- 厅机关主站版图触顶；下一批：地市农业局与植保站子站（300+ 主机）、PDF 规程解析扩展、手动清单三项。
- 全部 quarantine，无入库/训练声明。
