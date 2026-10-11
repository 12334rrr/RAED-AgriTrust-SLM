# 会话记录：权威农业基础知识底座——数据获取流水线（acquire-20261011-01）

日期：2026-10-11。执行对象输入：v3 提示词（`prompts/` 下 authoritative base-knowledge acquisition prompt v3，即本轮用户可见需求）。

## 用户可见需求（原话要点）

- 执行 v3 规范：为课题补齐"农业基础知识底座"——P0-A 中文权威全文（DOAJ 中文刊试点）、P0-B 已有 AGRIS/Mxode 记录 OA 全文补齐（OpenAlex/Unpaywall）、P1 AGRIS 增量与 63 源重核验、P2 农药登记/agridata 人工申请。
- 边界：权利台账先行、禁爬清单、礼貌与合规、费用授权（付费 API 须显式批准）、仓库纪律（interim 放置、根目录白名单）、依赖纪律（标准库优先）、真实计数（禁止估算冒充实测）。
- 验收：6 条（台账/缓存/断点/日志/报告齐全；DOAJ ≥20 刊元数据+全文+许可 100% 入库；OA 覆盖率实测；AGRIS 增量实测；新来源全过台账+审计；报告无估算冒充）。

## 关键澄清与决策（AI 摘要）

1. **Unpaywall 全量转储已停发**（官方 snapshot 改 api_key 制，经官方前端 JS 证据核实）→ OA 对齐职责并入 OpenAlex（内嵌 Unpaywall 字段），报告如实记录路径变更。未申请任何付费 Key（符合费用授权边界）。
2. **DOAJ 全量转储已改邮件申请制** → 走公开 API（期刊搜索 + 按年细分文章检索，绕开 page×pageSize≤1000 深分页限制），合规礼貌池。
3. **AGRIS ODS 本地基线全量解析**（1,242 XML）替代"重新下载"：与 full-unification source_links 侧表 4,349,040 upstream_id 逐条交叉一致；产出 DOI 工作清单 1,052,888。
4. **多实例操作失误与修复**：OpenAlex lookup 因本会话重复启动形成多进程并发，触发 OpenAlex/FAO 对本机 IP 的 429 冷却（OpenAlex Retry-After≈19.5h）。修复：单实例纪律、429 重试可见日志、幂等缓存断点。两项任务顺延并如实写明原因码。
5. **权利发现**：23 种中文试点刊中 20 种为 CC BY-NC-ND——只能做检索证据底座（未改动逐字再分发+署名+非商业），不能进训练/蒸馏；台账义务字段 no_derivatives=true。
6. **数据源 G 重核验用 Workflow**（7 读取 + 11 引文对抗审计 agent，仅本地快照、零网络）：11 源升级 metadata_only、24 源维持 quarantine、30 源无证据 quarantine、0 源 approved。

## 实际执行命令（节选，全部真实运行）

```
PYTHONPATH=src python -X utf8 scripts/extract_agris_dois.py --library --resume
PYTHONPATH=src python -X utf8 scripts/crawl_doaj.py journals --dry-run / --resume
PYTHONPATH=src python -X utf8 scripts/crawl_doaj.py articles --dry-run / --limit-journals 2 --limit-articles 120 / --resume
PYTHONPATH=src python -X utf8 scripts/crawl_doaj.py fulltext --limit 5 / --resume   # 后台长任务
PYTHONPATH=src python -X utf8 scripts/download_openalex.py lookup --dry-run / --resume
PYTHONPATH=src python -X utf8 scripts/crawl_agris_ods.py --dry-run / --resume
PYTHONPATH=src python -X utf8 scripts/probe_icama_terms.py --dry-run / (实跑)
PYTHONPATH=src python -X utf8 scripts/build_acquisition_ledger.py --include-reverified data/interim/acquire-20261011-01/source-reverify/verdicts.json
python -m raed_agritrust.cli record --root . --session 2026-10-11-acquisition-pipeline --file docs/ai-sessions/2026-10-11-acquisition-pipeline.md
```

## 产物位置

- 脚本：`scripts/_acquire_common.py`、`extract_agris_dois.py`、`crawl_doaj.py`、`download_openalex.py`、`crawl_agris_ods.py`、`probe_icama_terms.py`、`build_acquisition_ledger.py`
- 配置：`configs/crawl_config.yaml`（密钥占位符，无真实值）
- 台账：`data/manifests/acquire-20261011-01/sources.acquired-20261011.json`
- 运行数据（不入 Git，Git 外留存）：`data/interim/acquire-20261011-01/`（SQLite 状态库、checkpoint、verdicts、计数快照）、`data/fulltext/doaj/`（全文下载）
- 报告：`docs/research/2026-10-11-acquisition/report.zh-CN.md`（真实计数 + 原因码 + 复算入口 + 明日续跑清单）
- P2 材料：`docs/research/2026-10-11-acquisition/agridata-application.zh-CN.md`

## 检查结果

- DOAJ 期刊 1,043 / 中文刊 23（≥20 达标）/ 文章元数据 33,985（0 跳过）/ 许可字段 100% 入库。
- AGRIS 抽取 4,349,040 记录与库内侧表逐条一致；DOI 工作清单 1,052,888。
- OpenAlex 已查 29,001/1,052,888（is_oa 69.98%，仅部分切片非最终值）；冷却后 resume。
- 台账 59 记录（24 新 + 35 重核验），无 unknown 混入 approved。
- 费用 0；无第三方依赖新增；.env 未打印。

## 限制与未完成

- OpenAlex 全量 lookup、AGRIS 增量对比、DOAJ 全文余量下载为进行中/顺延（原因码见报告第 7 节）。
- 第 4 阶段入库（data-unify + auto-release 新 run）待 P0 数据量足够后执行，本轮未启动（不发布半成品）。
- 本记录为 AI 可见交互摘要，未含模型隐式思维链；未获取客户端正式导出。
