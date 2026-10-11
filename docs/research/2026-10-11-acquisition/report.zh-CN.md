# 权威农业基础知识底座——数据获取流水线报告（acquire-20261011-01）

日期：2026-10-11。执行规范：v3 提示词（authoritative base-knowledge acquisition prompt v3）。
执行者：Claude Code（数据工程自动执行）。
所有计数均来自实际文件/数据库/日志，来源见"复算入口"。未完成项如实标注，不冒充结果。

## 0. 结论总览

| 数据源 | 优先级 | 状态 | 真实计数 |
|---|---|---|---|
| A. DOAJ 中文农业期刊 | P0 | 元数据**完成**；全文下载进行中（后台） | 期刊全表 1,043 种（8 主题词去重）；识别中文刊 23 种（达标线 ≥20）；文章元数据 33,985 篇（0 跳过）；全文链接 33,984 篇；全文已下 152 个文件（实时增长中） |
| B. OpenAlex OA 对齐 | P0 | **部分完成（IP 限流冷却中）** | 1,052,888 DOI 工作清单；已查 29,001（2.75%）；is_oa=20,296（已查切片覆盖率 69.98%，**仅为部分切片，非最终值**） |
| C. Unpaywall | P0/P1 | **路径变更（如实记录）** | 官方已停发免费全量转储（snapshot 改 api_key 制）；职责并入 B（OpenAlex 摄取 Unpaywall 数据） |
| D. AGRIS ODS 增量 | P1 | 抽取**完成**；增量对比**顺延** | 本地 1,242 XML 全量解析：4,349,040 记录（含摘要 2,902,138；带 DOI 1,217,965；去重 DOI 1,052,888）；与库内 upstream_id 基线 4,349,040 交叉一致；增量 HEAD 对比因 FAO 429 冷却顺延（脚本就绪） |
| E. ICAMA 农药登记 | P2 | 条款探测完成；批量查询未开始 | robots.txt 不存在（404）；门户无自动化禁令、无验证码；结论=受限低频查询被观测条款允许（非法律意见）；批量查询设计顺延 |
| F. agridata.cn | P2 | 申请材料就绪 | [agridata-application.zh-CN.md](agridata-application.zh-CN.md)；注册/单位证明需课题负责人实名操作 |
| G. 63+ 来源重核验 | P1 | **完成（不新增抓取）** | 65 个 rights_review 源：35 个有本地快照全部审读（18 agent，引文对抗审计）；11 个升级 metadata_only（引文审计全过）、24 个维持 quarantine、30 个无快照按 fail-closed 保持 quarantine；0 个升级 approved |

## 1. 数据源 A：DOAJ（P0-A 中文权威全文底座）

### 1.1 已完成

1. **期刊全表**：8 个实测有效主题词（Agriculture 565、Agriculture (General) 285、Plant culture 146、Animal culture 109、Veterinary Medicine 161、Aquaculture 73、Fisheries 73、Forestry 102）去重后 **1,043 种期刊**入库（SQLite + parquet）。7 个初拟主题词实测 0 命中（Agronomy、Horticulture、Soil Science、Food Science 等），已按 reason=no_result 从主题词表移除并改用 DOAJ 实际分类词。
2. **中文刊识别**：language 含 ZH 或标题/出版者含 CJK → **23 种**（含《中国兽医科学》《中国家禽》《水产学报》等），全部有 DOAJ 期刊级 license 字段（验收标准 2：许可字段 100% 入库 ✅）。
3. **文章元数据**：23 刊全量 **33,985 篇**（33,984 篇有 fulltext 链接），分页遇 DOAJ 深分页限制（page×pageSize≤1000）后改为按年细分（bibjson.year），最终 **0 跳过**。
4. **全文下载**（后台进行中，断点可续）：~1 文件/秒（全局+每 host 双限速）；403 host 记入 blocked_hosts 后跳过；失败重试 ≤3。

### 1.2 关键权利发现（影响下游用途）

23 种中文试点刊的 DOAJ 期刊级许可分布（实测）：

| 许可 | 刊数 | train/distill | redistribute |
|---|---|---|---|
| CC BY-NC-ND | **20** | no（fail-closed：改动性使用受限） | yes（仅限未改动逐字拷贝+署名+非商业） |
| CC BY-NC | 2 | yes（非商业研究） | no |
| CC BY | 1 | yes | yes |

**含义**：本批中文刊全文主要价值是**检索证据底座**（RAG 证据、R4 佐证），不能直接进 SFT/DPO 训练集——训练语料缺口仍需 CC BY/CC BY-SA 或政府开放数据源补足。台账逐刊记录，义务字段含 `no_derivatives=true`。

### 1.3 排除项

- DOAJ 全量数据转储已改为邮件申请制（官方文档页明示 case-by-case），本项目未申请，改走公开 API（合规，礼貌池 1s/请求）。

## 2. 数据源 B+C：OpenAlex OA 对齐（部分完成，如实报告）

- **Unpaywall 路径变更**：官方 snapshot 页明示 semi-annual snapshots 停发、改 `api.unpaywall.org/feed/snapshot?api_key=` 付费/Key 制、数据改经 OpenAlex 月度快照分发。本项目不申请付费 Key，OA 对齐以 **OpenAlex**（内嵌 Unpaywall 字段：is_oa/oa_status/license/best_oa_location）承担。证据：`https://unpaywall.org/js/app.75eab46f.js`（官方前端文本）+ config 注释。
- **DOI 工作清单**：来自 AGRIS ODS 本地全量解析（1,052,888 去重 DOI，来源 CC BY 4.0）。
- **执行状态**：批量查询（50 DOI/请求，4 worker 共享 ≤8.3 rps 礼貌池）完成 29,001/1,052,888（2.75%）后，OpenAlex 对本机 IP 返回 429，`Retry-After≈70195s`（约 19.5 小时）。**根因是本会话重复启动造成多实例并发（操作失误，已如实记录）**；已修复：单实例纪律 + 429 重试可见日志 + 幂等缓存/断点。冷却后 `lookup --resume` 零重复成本续跑。
- **部分切片实测**（不外推为最终值）：已查 29,001 DOI 中 is_oa=20,296（69.98%）；最终覆盖率顺延。
- 全文下载（download 子命令）待 lookup 完成后执行。

## 3. 数据源 D：AGRIS ODS 增量（P1）

- **本地基线全量解析（本轮新做）**：1,242 个 XML（9.6GB）→ 4,349,040 记录；与 full-unification source_links 侧表（source=AGRIS-ODS）的 4,349,040 upstream_id **逐条交叉一致**；含摘要记录 2,902,138（与已发布 research_abstract 权威计数完全一致）。产出 `_agris_ods.sqlite`（records/library_upstream_ids 表）+ DOI 工作清单 parquet。
- **增量对比**：目录无逐文件修改时间 → 改 HEAD Content-Length 判据；探测开始后 FAO（Cloudflare）对本机 IP 429 冷却（与 B 同期、同因——多实例事故）。脚本就绪，冷却后 `--resume`（head_state 断点缓存已探测结果）。
- **许可**：CC BY 4.0（文件头声明，逐文件 dct:license 在库）。

## 4. 数据源 G：rights_review 来源重核验（完成，零新增抓取）

- 65 源中 35 个有本地快照（crawl-log*.jsonl 的 source_ids→snapshot 映射）。
- Workflow（18 agent：7 读取 + 11 引文审计）：逐源六用途判定，每条判定附快照逐字引文；升级提案逐引文对抗核对（audit_passed 全过才采纳）。
- **结果**：11 源升级 `metadata_only`（政府/机构站，公开可索引、训练未授权）；24 源维持 `quarantine`（版权所有类陈述或快照为无条款的加载壳）；30 源无本地证据 `quarantine`（reason=no_local_evidence）；0 源升级 `approved`。禁爬清单内源（tamu/msu）无条件保持隔离。
- 判定与引文明细：`data/interim/acquire-20261011-01/source-reverify/verdicts.json`（审读为机器查证，`human_review_performed=false`，不冒称专家签认）。

## 5. 数据源 E/F：P2（人工+受限自动）

- **ICAMA**：robots.txt 404；门户（农药数字监督管理平台，农业农村部版权）无自动化禁令、无验证码；本探测 3 请求、间隔 2s。批量逐证查询设计（≤1 次/2s、日请求量写配置）顺延到 P0 链完成后。证据：`data/interim/acquire-20261011-01/icama/icama_terms_findings.json`。
- **agridata.cn**：申请材料与承诺书模板完成（见本文档同目录）；实名注册与单位证明需课题负责人操作。

## 6. 台账变更（ADR-0006 双层规则）

新台账：`data/manifests/acquire-20261011-01/sources.acquired-20261011.json`

- 新增 24 记录：23 个 DOAJ 期刊（逐 ISSN，`approved`，五项核心用途确定、external_teacher 如实 unknown/nc=no）+ 1 个 OpenAlex OA 总口径记录（`rights_review`，逐项 license 决定单项用途，license 缺失项 quarantine）。
- 重核验 35 记录：11 `metadata_only` + 24 `quarantine`（引文审计层通过才采纳升级）。
- 无 unknown 混入 approved；无禁爬清单源解锁。

## 7. 未完成与顺延（原因码）

| 项 | 原因码 | 恢复入口 |
|---|---|---|
| OpenAlex 全量 lookup（1,023,887 DOI 待查） | `rate_limit_cooldown`（IP 429，Retry-After≈19.5h，根因=多实例操作失误） | `scripts/download_openalex.py lookup --resume`（缓存幂等） |
| OpenAlex OA 全文下载 | `blocked_by_lookup` | lookup 完成后 `download_openalex.py download --dry-run` 先行 |
| AGRIS ODS 增量 HEAD 对比 | `rate_limit_cooldown`（FAO 429） | `scripts/crawl_agris_ods.py --resume`（head_state 断点） |
| DOAJ 全文下载余量（~33,800 文件） | `in_progress`（后台，~1/s） | `scripts/crawl_doaj.py fulltext --resume` |
| ICAMA 受限批量查询 | `deferred_p0_first` | `scripts/probe_icama_terms.py` 结论已存 |
| 第 4 阶段入库（data-unify 增量 + auto-release 新 run） | `blocked_by_acquisition_volume`（当前新数据不足以支撑一次发布） | DOAJ 全文 + OpenAlex 完成后按 ingest.source_manifest 接入 |
| Unpaywall 逐条 API 抽样校验（1000 DOI） | `no_email`（.env 未配置 UNPAYWALL_EMAIL） | 配置邮箱后运行 |

## 8. 费用与合规

- 付费调用：**0**。DOAJ/OpenAlex 免费公开 API；无 premium Key；无 GPU/云服务。
- 礼貌性：固定 UA `RAED-AgriTrust-Research/1.0 (academic research; contact: raed-automation@users.noreply.github.com)`；每来源独立限速（DOAJ 1s、OpenAlex ≤8.3rps+mailto、AGRIS 1s、ICAMA 2s、全文下载全局 1s+每 host 1s）；403/429 停止或退避；未伪造 Cookie、未轮换 IP、未绕过任何人机验证。
- 密钥：未打印、未入库（.env 未读取任何键到日志）。
- 依赖：全部标准库 + pyyaml/pyarrow（已装、已在本仓库使用）；无新增第三方依赖，`docs/compliance/dependencies.csv` 无变更需求。

## 9. 复算入口

```
# 期刊/文章/全文计数
python -c "import sqlite3;c=sqlite3.connect('data/interim/acquire-20261011-01/doaj/_doaj_state.sqlite');print(c.execute('SELECT COUNT(*) FROM journals').fetchone(),c.execute('SELECT COUNT(*) FROM articles').fetchone(),c.execute('SELECT status,COUNT(*) FROM fulltext_status GROUP BY status').fetchall())"
# AGRIS 抽取与库内一致性
python -c "import json;print(json.load(open('data/interim/acquire-20261011-01/agris-ods/extract_summary.json',encoding='utf-8')))"
# OA 对齐部分结果
python -c "import json;print(json.load(open('data/interim/acquire-20261011-01/openalex/oa_coverage_summary.json',encoding='utf-8')))"
# 台账
python -c "import json;d=json.load(open('data/manifests/acquire-20261011-01/sources.acquired-20261011.json',encoding='utf-8'));print(len(d['records']))"
# 日志
logs/crawl_doaj.*.log logs/download_openalex.*.log logs/crawl_agris_ods.log logs/probe_icama_terms.log
```

## 10. 明日续跑清单（供下一会话）

1. `download_openalex.py lookup --resume`（冷却结束后；预计 ~1-1.5h）→ `download --dry-run` → `download`
2. `crawl_agris_ods.py --resume`（HEAD 对比 + 新记录解析）
3. `crawl_doaj.py fulltext --resume`（若仍未跑完）→ `doaj_fulltext_records.parquet` 复查
4. 台账定稿 → `data-unify` 增量 run → `auto-release` 新 run → 更新本报告最终计数
5. ICAMA 受限批量查询设计与小批试点（≤1 次/2s）
