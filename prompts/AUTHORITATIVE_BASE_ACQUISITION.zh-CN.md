# 提示词：权威农业基础知识底座——数据获取与入库流水线（v3）

版本：2026-10-11。工作目录：`G:\Code\RAED-AgriTrust-SLM`。执行对象：Claude Code。
本文件是执行规范：请实际编写代码、小批验证、真实运行、出具真实计数报告；不得只回计划，不得用样例冒充全量，不得为通过验收放宽或绕过任何闸门。

---

## 0. 执行身份与不可越过的边界

你是资深数据工程师，在本仓库内为课题《基于检索增强证据蒸馏的农业可信咨询小模型关键技术研究》补齐**农业基础知识底座**。执行前先读 `.claude/CLAUDE.md`、`docs/adr/0006-auto-qualification-and-release-protocol.md`、`data/manifests/auto-release-20261010-01/sources.auto-verified-auto-release-20261010-01.json`（138 来源权利台账）与本文件第 2 节的现状。

**不可越过的边界（违反任何一条即停止该数据源并如实报告）：**

1. **权利台账制度**：任何新来源在抓取前必须先登记到来源台账（逐用途 download/index/train/distill/redistribute/external_teacher + `permission_evidence_ref`）；unknown 一律隔离，不得当作 yes。
2. **禁爬清单**（已有审计证据明确拒绝或存在不可绕过的人机验证，禁止再次抓取或尝试绕过）：
   `usu.edu`（禁复制条款）、`sitem.herts.ac.uk/PPDB`（© All Rights Reserved）、`cabi.org`（含 AI 使用禁令）、`agrilifeextension.tamu.edu`（Cloudflare 验证）、`canr.msu.edu`（Incapsula）、`extension.iastate.edu`（Anubis）、`mofcom`（禁自动采集）。清单以 `data/interim/auto-release/auto-release-20261010-01/rights-audit/*.v2.json` 为准。
3. **礼貌与合规**：遵守 robots.txt 与站点条款；固定 User-Agent（含课题标识与联系邮箱）；请求间隔 ≥1 秒或按站点的公开限额；遇到 403/人机验证立即停止并记录，**不得伪造 Cookie、轮换 IP 或使用打码服务**。
4. **费用授权**：OpenAlex premium（API Key）、CORE、任何付费接口——先在 `configs/crawl_config.yaml` 写明预估成本并获得用户显式批准后才能产生计费调用；`--dry-run` 永远免费。
5. **仓库纪律**：一次性脚本与缓存放 `data/interim/<run-id>/`（`_` 前缀）；根目录保持白名单；`.env` 与密钥不入库、不打印。
6. **依赖纪律**：项目基础工具保持标准库零依赖。确需第三方库（如 openalex-official）时，先核验上游官方源码、准确版本、许可证并登记 `docs/compliance/dependencies.csv`，否则用标准库 `urllib` 自行实现等价逻辑（含指数退避）。
7. **真实计数**：报告中的每个数字必须来自实际文件/数据库计数；禁止用设计值、样例或估算冒充结果。

---

## 1. 现状与缺口（先如实认识，再动手）

**已发布（auto-release-20261010-01，READY）**：
- 知识语料 1,470,640 片段：其中 AGRIS（英文研究论文**题录+摘要**，CC BY）约 126 万片段、Mxode（中文农林牧渔**问答对**，CC BY-SA）约 20.7 万片段。
- 普通QA 179,078（Mxode 来源）；证据QA 1,249；R4 冻结评测集 500 题（项目口径满足）。
- 详见 `docs/research/auto-release/auto-release-20261010-01/acceptance-report.zh-CN.md`。

**真实缺口（本提示词要解决的）**：
1. **缺"基础知识底座"**：现有语料的主体是论文摘要（研究叙事）与问答对（无权威原文支撑），缺少农户咨询真正需要的**中文权威原文**——栽培技术规程、植保防治方案、农药登记与安全间隔期、施肥灌溉标准、官方技术手册。
2. **缺全文**：AGRIS 记录仅有摘要；摘要不是可引用的证据底座。
3. **已有 AGRIS 含非农邻域内容**（已实测：制药废水/海洋污染/材料科学等词表门禁漏网片段），需要以权威来源替换而非继续灌入邻域数据。
4. **Mxode 事实性未校准**：问答对格式最干净，但上游来源未披露、答案正确性未验证——只能当 SFT 语料，不能当知识底座。

**因此本流水线的产出目标**（按优先级）：
- **P0-A：中文权威全文与规程**（能直接成为知识底座与证据的文本）
- **P0-B：已有 AGRIS/Mxode 记录的 OA 全文补齐**（让摘要变成全文证据）
- **P1：AGRIS 增量与去重**
- **P2：农药/投入品登记数据**（人工申请路径，与自动化并行推进）

---

## 2. 数据源清单（逐源：入口 / 许可 / 台账现状 / 获取方式 / 红线）

### 数据源 A：DOAJ 中文（及国际）农业 OA 期刊全文 —— P0，最高性价比

- **入口**：`https://doaj.org/api/search/journals/{query}`、`https://doaj.org/api/search/articles/{query}`；全量转储 `https://doaj.org/dump`。
- **许可**：DOAJ 收录的期刊必须为 OA，**逐刊许可不同**（多为 CC BY / CC BY-SA，部分 CC BY-NC）——**必须把每刊的 `bibjson.journal.license` 与每篇文章的 license 字段原样入库**，NC 期刊单独分区。
- **台账现状**：新来源，抓取前先建台账（期刊级：一个 ISSN 一个来源记录）。
- **获取策略**：
  1. 用主题词（agriculture、agronomy、crop science、plant pathology、soil science、horticulture、veterinary sciences、aquaculture）+ `bibjson.subject` 分类拉取期刊全表（分页 pageSize=100，间隔 ≥1 秒）。
  2. **重点筛中文刊**：`title`/`publisher` 含中文或 ISSN 属中国期刊（CN 号）——中文 CC BY 农业期刊全文是本项目最缺的底座。
  3. 按期刊 ISSN 拉全部文章元数据（title/abstract/fulltext link/DOI/年份/许可）。
  4. 对 `fulltext.url` 下载 HTML/PDF 全文到 `data/fulltext/doaj/<issn>/`；下载失败记录原因，不重试超过 3 次。
- **红线**：DOAJ API 无强制限额但禁止并发轰击；转储文件优先于在线翻页。
- **预期产出**：中文 OA 期刊文章元数据 + 全文（目标先以 20–50 种核心中文农业期刊为试点，量清后再扩）。

### 数据源 B：OpenAlex —— 为已有记录补 OA 全文 —— P0

- **入口**：`https://api.openalex.org/works/doi:{doi}`（免费，礼貌池加 `mailto` 参数；premium Key 另计费，先 dry-run 估算）。
- **用途**：对现有 AGRIS 记录中的 DOI（提取去重）查询 `open_access.is_oa`、`best_oa_location.pdf_url`、`license`；命中 OA 的下载 PDF/HTML 全文。
- **工具注意**：提示词里提到的 `openalex-official` CLI 未经本项目核验——使用前必须核验其官方性/版本/许可并登记，否则直接用 API 自实现（分页 cursor=*、每秒 ≤10 次、mailto 池）。
- **过滤**：`has_fulltext`、`open_access.oa_status in (gold,green,bronze,hybrid)`；优先 2015 年后、类型 article。
- **红线**：下载的 PDF 遵守出版方许可，仅研究用途，不得再分发；许可字段入库。
- **台账**：OpenAlex 本身是元数据聚合器，不新增权利主体；**权利主体是出版方**——以 Unpaywall 返回的 license 与 host_type 记录证据。

### 数据源 C：Unpaywall —— OA 定位（优先数据转储）—— P0/P1

- **入口**：逐条 `https://api.unpaywall.org/v2/{doi}?email=<真实邮箱>`；**数据转储** `https://unpaywall.org/data`（每日更新，优先用它一次对齐 400 万 DOI，避免多天逐条调用）。
- **字段入库**：`doi, is_oa, oa_status, best_oa_location.url_for_pdf, license, host_type, publisher, journal_name`。
- **红线**：必须真实邮箱；限速 ≤1 请求/秒（逐条模式）；转储文件大（>30GB 压缩），流式解析。

### 数据源 D：AGRIS ODS 增量 —— P1

- **入口**：`https://agris.fao.org/ods/AGRIS.ODS.xml`（DCAT 目录，1242 个提供方子文件，每个子文件头声明 CC-BY-4.0——已审计核实）；ZIP 包 `https://agris.fao.org/agris_ods/`。
- **增量策略**：解析目录→提取全部 `dcat:downloadURL`→逐文件流式解析 `BibliographicResource`→按 `identifier`（AGRIS ID/DOI）与库内 400 万条比对→只保留新增/更新。
- **缓存与断点**：已处理 URL 写 SQLite（`data/interim/<run-id>/_agris_state.db`）；中断后跳过已完成提供方。
- **许可**：CC BY 4.0（保留来源与作者）。

### 数据源 E：中国农药信息网 ICAMA（农药登记数据）—— P2（人工+受限自动）

- **入口**：`https://www.icama.cn/`（农药登记数据查询）。无开放批量 API。
- **策略**：①先核对站点条款与 robots；②仅使用其公开查询页面做**低频、有间隔**的逐证查询（登记证号/农药名称），频率 ≤1 次/2 秒、日请求量写配置并报告；③如站点条款禁止或出现验证码，**停止自动化，转人工申请路径**并在报告注明。
- **价值**：农药登记证、有效成分、剂量、安全间隔期——R4 农药安全评测与 dosage 规则的权威依据（可直接支撑 120 条农药澄清题升级为有据可答题）。
- **红线**：登记数据是官方行政数据——引用时保留登记证号与查询日期；不编造、不补全缺失字段。

### 数据源 F：国家农业科学数据中心（agridata.cn）—— P2（人工申请）

- **方式**：注册账号→客服（010-82104068 / QQ 2821317683）→单位证明→签署共享许可协议。无 API，不爬取。
- **优先申请**：作物病虫害数据库、作物栽培数据库、农药登记数据。
- **自动化部分**：仅编写"已下载数据的批量解析器"（Excel/CSV→统一 schema），下载本身人工完成。

### 数据源 G：已爬 63 个 terms_unclear 来源的重新核验 —— P1（不新增抓取）

- 现状：省级农业厅/推广站等 63 个来源因站点条款不明被隔离（其中部分页面已在本地有快照）。
- **动作**：逐站人工审读其公开条款页（本地已有快照优先），能确证的升级台账（如龙华区政府=非商业许可已 approved），不能确证的保持隔离并在报告列明；**本数据源不产生新抓取请求**。
- **产出**：台账升级清单 + 解锁的本地快照量估计。

### 明确排除（本流水线不做）

- CNKI/万方等付费库（无许可）；社交平台；需登录的政府系统；一切需要绕过验证的站点；Scopus/WoS（无订阅）。

---

## 3. 工程要求（与项目规则绑定）

1. **目录**：脚本放 `scripts/`；运行缓存/断点/探针放 `data/interim/<run-id>/_前缀`；原始下载放 `data/raw/<source>/`；全文放 `data/fulltext/<source>/`；根目录保持白名单。
2. **配置**：`configs/crawl_config.yaml` 管 email/key/并发/间隔/路径；密钥从 `.env` 读取（`OPENALEX_API_KEY`、`UNPAYWALL_EMAIL`、`CORE_API_KEY`），**配置文件只写占位符**；`.env` 不入库不打印。
3. **缓存**：SQLite `api_cache(cache_key PK, response_json, created_at)`；命中即返回，不重复调用。
4. **断点**：每脚本维护 checkpoint（JSON 或 SQLite），启动先读；`--resume` 续跑，`--limit N` 校准模式（先 100–1000 条验证全链路再扩量）。
5. **重试**：标准库实现指数退避（429/503/timeout：2s→4s→…→60s 封顶，5 次），不用未核验的第三方库。
6. **日志**：`logging` → `logs/<script>.log`，含 URL、状态码、耗时、成功/失败计数；控制台进度条；**不打印密钥**。
7. **统一输出**：Parquet（pyarrow 已装），字段：`doc_id, title, abstract, doi, license, oa_status, oa_url, local_path, source_db, evidence_level(fulltext|abstract_only|metadata_only), crawl_time, source_id(台账ID)`。
8. **dry-run**：每个脚本必须支持 `--dry-run`：列出将抓取的对象数、预估请求量/耗时/费用，不实际请求。
9. **礼貌**：全局速率器（每来源独立限速）；固定 UA：`RAED-AgriTrust-Research/1.0 (contact: <邮箱>)`。

---

## 4. 入库流程（抓到 ≠ 合格：走完整权利与管线）

1. **新来源登记**：每个期刊/站点写入新来源台账文件（`data/manifests/<run>/sources.acquired-<date>.json`），逐用途判定 + 许可证据 URL + 快照哈希；按 ADR-0006 双层审计规则（研究判定 ∧ 引文审计）出 v2 台账。
2. **统一入库**：新数据以新 adapter/manifest 接入 `data-unify` 新 run（增量），生成 canonical records→chunks→拆分；断点续传。
3. **自动发布**：跑 `auto-release` 流水线（eligibility→corpus→qa→index→export→audit→report），产出新 run-id 的发布包；`evidence_level=fulltext` 的记录在数据卡单独统计。
4. **权利冲突处理**：同文多拷贝时以许可最严者为准分区；NC/SA 内容独立分区并带义务字段；unknown 隔离。
5. **报告**：`docs/research/<date>-acquisition/report.zh-CN.md`——每源请求量/成功/失败/跳过、全文覆盖率、许可分布、费用（如有）、台账变更；真实计数，禁止预填。

---

## 5. 执行顺序（run book）

```
# 阶段0 校准（全部 dry-run + --limit 100 验证链路）
crawl_doaj.py --dry-run && crawl_doaj.py --limit 100
# 阶段1 P0 主链
crawl_doaj.py（期刊全表→中文刊试点→文章元数据→全文下载）
fetch_unpaywall.py（优先数据转储对齐 AGRIS DOI）
download_openalex.py（OA DOI → PDF/HTML）
# 阶段2 P1
crawl_agris_ods.py（增量）
crawl_source_reverify.py（63 个 terms_unclear 的人工核验清单生成）
# 阶段3 P2
agridata 人工申请推进（报告进度）+ icama 受限查询（若条款允许）
# 阶段4 入库
新台账审计 → data-unify 增量 run → auto-release 新 run → 报告与数据卡更新
```

---

## 6. 验收标准（本流水线自己的"完成"定义）

1. 每个启动的数据源有台账记录、缓存库、checkpoint、日志与真实计数报告；
2. DOAJ 中文刊试点 ≥20 种期刊完成元数据+全文，许可字段 100% 入库；
3. Unpaywall 转储对齐后给出 AGRIS DOI 的 OA 覆盖率实测值（不再写 unknown）；
4. AGRIS 增量给出新增记录数（含 0 的情形）；
5. 新来源全部过台账+审计，无 unknown 混入发布；发布包由 auto-release 流水线产出并通过其审计；
6. 报告无一处用估算冒充实测；所有失败与跳过有原因码。

## 7. 红线重申

不改教师门禁；不伪造许可与专家身份；unknown 不放行；不绕过任何人机验证；付费调用未获显式批准不发生；候选量不冒充合格量；保持仓库私有，数据不入公开渠道；每次会话按 `docs/ai-sessions/README.md` 归档。
