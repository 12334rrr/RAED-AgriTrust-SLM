# 项目详细参考与历史数据说明
面向农户与基层农技推广人员的智能咨询需求，针对现有农业大语言模型幻觉频发、通用大模型农业专业知识不足、大参数模型部署成本高等问题，研究农业知识库构建、证据接地的知识蒸馏数据生产、农业幻觉评测与小模型可信训练方法，实现可信、低成本的农业咨询小模型，为农业技术推广提供技术支撑。

当前本机版本（2026-10-20）：迁移种子已恢复，两个目录已合并为一个标准项目 `RAED-AgriTrust-SLM`。基于当前可获取的输入完成清洗、资格审核和自动发布：**1,106,393 条输入、1,103,392 条规范记录、271,094 个候选片段**；自动协议 v2 发布 **254,241 个检索片段、179,078 条普通 QA、1,249 条证据 QA**。机器自动审核不等于专家审核，正式课题验收及学生模型训练尚未完成。AGRIS 计划尚缺 1,155 个文件，本机不是原电脑 240 GB 数据的字节级复刻。

当前结果见[macOS 复现报告](../research/2026-10-20-macos-reproduction.md)与[目录整合及交付记录](../research/2026-10-20-project-consolidation.md)。下文 2026-10-08 的 534 万输入为历史快照，不代表本机现有数据。目标仓库 [12334rrr/RAED-AgriTrust-SLM](https://github.com/12334rrr/RAED-AgriTrust-SLM) 保持私有。

## 本机快速开始（macOS / Linux）

只想启动并从原始源下载数据的人请先读[快速上手：启动仓库并从原始源下载数据](quickstart-data-download.zh-CN.md)；本节保留历史通用命令。

```bash
conda activate raed-agritrust-migration
bash scripts/start_data_dashboard.sh
# 打开 http://127.0.0.1:8765
```

启动脚本自动定位项目根目录，默认读取 `rebuild-20261020-01-full`。可用 `--run-id RUN_ID --port 8766` 选择其他已完成快照，终端按 Ctrl+C 停止。

```bash
PYTHONPATH=src python -m raed_agritrust.cli auto-release-status --run-id rebuild-20261020-01-release
PYTHONPATH=src python -m raed_agritrust.cli auto-release-query --run-id rebuild-20261020-01-release --query '水稻稻瘟病的症状' --top-k 5
PYTHONPATH=src python -m raed_agritrust.cli auto-release-load --run-id rebuild-20261020-01-release --role ordinary_qa --limit 3
PYTHONPATH=src python -m unittest discover -s tests -v
PYTHONPATH=src python -m raed_agritrust.cli verify-all --root .
```

新环境使用 `conda env create -f infra/environments/macos-reproduction-minimal.yml`。这只安装本轮最小复现依赖，不代表完整 Windows/GPU 环境。实际运行配置的原样副本位于 `configs/reproduction/20261020/`；重新处理必须选择新 run_id，不覆盖已完成快照。Git 保存代码、配置、来源台账和报告；原始/处理数据、迁移包、密钥、`.env` 及用户原文档留在本地，单独克隆仓库不会自动获得这些材料。

## 历史数据来源现状（2026-10-08）

现有材料已按原始输入和派生诊断分开盘点；旧候选知识库、24,325 行中间 QA 池、500 行开发评测和100行教师改写不重复累计。全量规范记录中的基准/测试来源有 50,086 条，禁止正式训练或咨询索引；旧500行评测安全去重为497个问题，再补3个原始基准候选，共500个待审问题。来源台账137个source_id仍全部quarantine，专家签认0，教师调用0；`data/fixtures/`始终是合成工程夹具。分来源、语种、风险与规则局限见[全量实测汇总](../research/full-unification/full-20261008-v3/reviewed-summary.json)，历史库存保留于[2026-10-07清单](../research/2026-10-07-project-data-inventory.json)。

历史的第一轮Tavily来源发现定位了68个候选（58个官方），覆盖农药法规、病虫测报、栽培指导、推广平台四类，见[发现报告](../research/2026-10-06-source-discovery.md)与[发现台账](../../data/manifests/sources.discovered-2026-10-06.json)。后续已扩展来源并下载AGRIS-ODS；当前应按最新台账和稳定审计判断。农药法规、登记和标签仍须核对适用日期、地区与修订版本，不能只检索到旧文就认为现行有效。

从候选材料进入正式使用，须完成逐用途审核并登记 `permission_evidence_ref`，依明确开放许可或实际授权将符合条件的来源放行；许可不明的材料继续隔离。访问、索引、训练、蒸馏、再分发和外部模型处理分别判断。全量格式清洗后的下一阶段，执行[候选数据授权、证据、专家审核与正式导出提示词](../../prompts/CANDIDATE_DATA_QUALIFICATION.zh-CN.md)：以现有分层待审包建立增量资格流水线，完成可自动核验的来源授权和证据关联，导入真实专家结果，再按正式有效量缺口决定是否扩充。完整课题验收仍见[完整整改提示词](../../prompts/DATA_REMEDIATION_AND_ACCEPTANCE.zh-CN.md)。

## 从这里开始

| 入口 | 用途 |
|---|---|
| [完整研发总提示词](../../prompts/MASTER_PROMPT.zh-CN.md) | 可复制给新AI，覆盖数据选取、技术选型、蒸馏、评测、合规与复现 |
| [小于1GB的新电脑重建迁移](../data/compact-reproduction.zh-CN.md) | 当前迁移入口：原.env加密携带、代码/历史/关键种子保留，大数据重新下载和计算；用户已接受不保证字节一致；[详细Codex/Anaconda提示词](../../prompts/REPRODUCE_COMPACT_ON_ANACONDA.zh-CN.md) |
| [全量私有迁移与Anaconda复现](../data/project-migration.zh-CN.md) | 本地加密分卷包含完整项目及原.env，密钥独立保管；[另一台电脑Codex复现提示词](../../prompts/REPRODUCE_ON_ANACONDA.zh-CN.md)；加密包/密钥不进Git |
| [Claude Code全自动清洗与可用数据交付提示词](../../prompts/AUTONOMOUS_DATA_CLEANING_AND_RELEASE.zh-CN.md) | 用户选择不新增人工审核：建立新自动协议，未知材料隔离，实作非空数据导出、索引与消费；[复制执行入口](../../prompts/AUTONOMOUS_DATA_CLEANING_AND_RELEASE.START.zh-CN.txt)。提示词不代表流程已实现 |
| [自动资格与发布协议 ADR-0006](../adr/0006-auto-qualification-and-release-protocol.md) | v2 自动协议（`auto-agri-qualification-v2`/`auto-agri-evidence-v2`/`auto-agri-release-v2`）：无新增人工、fail-closed、非空导出为完成条件；运行配置 [configs/auto-release.json](../../configs/auto-release.json) |
| [权威基础知识底座获取提示词](../../prompts/AUTHORITATIVE_BASE_ACQUISITION.zh-CN.md) | 补齐中文权威原文底座（DOAJ 中文 OA 刊/Unpaywall 转储/OpenAlex 全文/AGRIS 增量/农药登记人工申请），绑定权利台账与禁爬清单 |
| [当前数据达标复核与减少人工审核](../research/2026-10-09-current-data-acceptance-review.md) | 独立复核最新资格运行：正式量仍0、9,966条来源未映射、蒸馏准备未生成；区分原文指标与项目审核策略，说明自动化和已有金标路径 |
| [候选数据资格审核执行提示词](../../prompts/CANDIDATE_DATA_QUALIFICATION.zh-CN.md) | 全量清洗后的具体任务：六用途授权核验、独立证据、真实专家导入、增量门禁与正式导出；本提示词不代表任务已执行 |
| [数据整改与完整验收提示词](../../prompts/DATA_REMEDIATION_AND_ACCEPTANCE.zh-CN.md) | 基于当前百万候选资料的实际缺陷，完整指导修复、三重过滤与逐项验收 |
| [全量清洗与统一格式提示词](../../prompts/FULL_DATA_CLEANING_AND_UNIFICATION.zh-CN.md) | 实现入口 `data-unify`；[运行配置](../../configs/data-full-unification.json)、[统一字段与迁移](../data/unified-agri-v1.md)；完成状态以具体 run manifest 为准 |
| [全量清洗完成审计](../research/2026-10-08-full-unification-completed.md) | 5,340,026 输入、1,487,662 唯一候选片段、正式出口0；[审计 JSON](../research/2026-10-08-full-unification-completion-audit.json)与完整复现入口 |
| [清洗前格式复核](../research/2026-10-08-data-unification-readiness.md) | 历史缺陷与旧首批10,170个候选chunk；不代替全量 v3 的结果 |
| [现有数据首批清洗提示词](../../prompts/FIRST_BATCH_DATA_PROCESSING.zh-CN.md) | 历史首批20,000行；统一算法另作[冻结样本原始重建校准](../research/2026-10-08-full-unification-calibration.md)，候选6,565片段；[原计划配置](../../configs/data-first-batch.json)不代替运行清单 |
| [2026-10-07全部数据评估](../research/2026-10-07-project-data-assessment.md) | 保留历史数量、指标差距与稳定审计证据 |
| [CLAUDE.md](../../.claude/CLAUDE.md) 与 [AGENTS.md](../../AGENTS.md) | Claude与Codex的仓库协作规则；规则入口按工具目录归档 |
| [课题要求](../requirements.md) | 原文指标、定义、验收映射和歧义 |
| [技术架构](../architecture.md) | 组件候选、数据特征对应方法、实验矩阵、两年计划与预算草案 |
| [检索评测协议 v1](../protocols/retrieval-evaluation-protocol.md) | **已冻结**的指标口径、防泄漏规则与报告要求 |
| [R4评测集协议 v1](../protocols/r4-evalset-protocol.md) | **已冻结**的幻觉/农药安全评测集契约、剂量规则与三重过滤口径 |
| [RAG研究](../research/2026-10-05-rag-research.md) | 官方代码、论文、技术博客与公众号查询线索 |
| [数据与合规研究](../research/2026-10-05-data-compliance.md) | 来源授权、农药依据、模型与数据许可 |
| [数据集调查](../research/2026-10-06-datasets.md) | 42 个现有农业数据集的许可核验与可用性结论 |
| [基准获取报告](../research/2026-10-06-benchmark-acquisition.md) | 5 个基准的下载、实测条数 vs 声称、许可矩阵 |
| [基准内容分析](../research/2026-10-06-benchmark-content-analysis.md) | 里面到底是什么、质量缺陷、对课题能用什么 |
| [数据获取与转化方法](../research/2026-10-06-data-acquisition-and-conversion-methods.md) | 六个替代方向的获取方法 × 转化方法，对齐 Chunk/R2/R4 三契约 |
| [官方数据集优先策略与实测产率](../research/2026-10-06-official-datasets-conversion.md) | 24,325 条官方数据集统一 QA 池 + 68 来源站内 BFS 实测（2,600 页 → 11,603 去重片段）与 R1 缺口算术 |
| [Skills研究](../research/2026-10-05-skills.md) | 已核验候选、适用性、许可与上传风险；本轮未安装 |
| [会话证据协议](../ai-sessions/README.md) | 每轮记录、脱敏、快照与复现 |

## 本地运行

### 自动发布数据包（v2，可直接加载）

本机 `rebuild-20261020-01-release` 运行按 ADR-0006 自动协议产出真实非空数据（机器自动审核，
`human_review_performed=false`，不冒称专家验证，不构成课题验收）：

| 角色 | 数量 | 入口 |
|---|---:|---|
| 知识语料（corpus/chunks.jsonl） | 254,241 | `auto-release-load --role knowledge_corpus` |
| 检索语料 + 分片 BM25 索引 | 254,241 / 48片 | `auto-release-query --query '...'` |
| 普通QA训练（Mxode，CC BY-SA 4.0） | 179,078 | `--role ordinary_qa` |
| 证据QA训练（span精确引用+三关） | 1,249 | `--role evidence_qa` |
| messages 消费视图 | 180,327 | `--role messages_train` |
| 自动评测（500题+120扰动） | 500 | `--role automatic_eval` |
| 教师蒸馏 | skipped | 门禁关闭（RAED_TEACHER_ENABLED），R3 保持 0 |

```powershell
$env:PYTHONPATH = 'src'
python -m raed_agritrust.cli auto-release-status --run-id rebuild-20261020-01-release
python -m raed_agritrust.cli auto-release-query --run-id rebuild-20261020-01-release --query '水稻稻瘟病的症状' --top-k 5
python -m raed_agritrust.cli auto-release-load --run-id rebuild-20261020-01-release --role ordinary_qa --limit 3
```

限制：普通QA事实正确性未校准（规则核验）；检索指标为自动测量（当前自动查询构造退化，
Hit@5=0.0588 如实报告）；65 来源仍 rights_review；许可义务（署名/ShareAlike/NC）见
`provenance/source_and_license_refs.jsonl`。看板 `http://127.0.0.1:8765/#release` 有只读视图。

### 数据可视化与原始 JSON 分页

macOS/Linux 运行 `bash scripts/start_data_dashboard.sh`；Windows 在项目根目录运行 `.\scripts\start_data_dashboard.ps1 -RunId rebuild-20261020-01-full`，打开 `http://127.0.0.1:8765`。本机看板提供 41 张图、29 种图形表现、首页真实示例、规范 JSON 与原始 JSON 分页、出处定位和 R1–R7 达标情况；不加载整份大文件。原始 JSON / JSONL 保留字段，Parquet / XML / HTML 标注转换视图。正式合格出口仍为 0。启动、停止、字段截断和统计口径见[看板说明](../data/dashboard.zh-CN.md)，实测与局限见[验证报告](../research/2026-10-09-data-dashboard-validation.json)。

基础 CLI 无需 GPU、外部 API 或额外运行依赖；真实 Parquet 数据与本机看板使用上述最小环境中的 pyarrow。Python 3.11–3.13 均为支持范围。本轮本机实测Python 3.13.9。PowerShell在项目根目录执行：

```powershell
$env:PYTHONPATH = 'src'
python -m unittest discover -s tests -v
python -m raed_agritrust.cli verify-all --root .
```

Linux/macOS：

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
PYTHONPATH=src python -m raed_agritrust.cli verify-all --root .
```

### 检索评测闭环

`data/fixtures/` 下的语料是**合成工程夹具**，不是农业数据，也不是评测结果；任何由它算出的指标只是代码路径冒烟验证。清单中的 `synthetic: true` 会把报告强制标记为 `harness_validation`，标成 `experiment` 会直接报错。

```powershell
$env:PYTHONPATH = 'src'
python -m raed_agritrust.cli retrieval-eval `
  --corpus  data/fixtures/retrieval-corpus.jsonl `
  --queries data/fixtures/retrieval-queries.jsonl `
  --qrels   data/fixtures/retrieval-qrels.jsonl `
  --manifest data/fixtures/manifest.json `
  --config  configs/retrieval-baseline.json `
  --retrievers bm25,hybrid
```

### 全量数据统一与首批回归

使用已安装 pyarrow 21.0.0 的 Anaconda Python；基础 CLI 和其他测试继续保持零额外运行依赖。所有新数据写 Git 忽略的 run_id 目录，旧 KB、评测与首批原文件保留。

```powershell
$env:PYTHONPATH = 'src'
$env:PYTHONIOENCODING = 'utf-8'
# 全局排序会产生大型临时文件；放在空间充足且受控的项目磁盘
$env:TEMP = Join-Path (Get-Location).Path 'outputs/sqlite-temp'
New-Item -ItemType Directory -Path $env:TEMP -Force | Out-Null
$env:TMP = $env:TEMP
$env:SQLITE_TMPDIR = $env:TEMP
& 'G:/Languages/Anaconda/Anaconda/python.exe' -m raed_agritrust.cli data-unify --run-id NEW_FULL_RUN
& 'G:/Languages/Anaconda/Anaconda/python.exe' scripts/process_first_batch.py --run-id NEW_CALIBRATION_RUN
# 仅对未完成且输入/配置/代码版本一致的 run 续跑
& 'G:/Languages/Anaconda/Anaconda/python.exe' -m raed_agritrust.cli data-unify --run-id INCOMPLETE_RUN --resume
# 对完成快照只读核验全部出口及原文存储 hash
& 'G:/Languages/Anaconda/Anaconda/python.exe' -m raed_agritrust.cli data-unify --run-id COMPLETED_RUN --verify-only
```

`--dry-run` 只显示执行路径；`--limit`/`--sample-manifest` 不能写全量完成标记。当前正式授权及专家证据缺失时，accepted 出口为空且冻结 loader 的空集失败会原样记录。候选数不等于 R1/R3/R4 合格数。旧 `scripts/build_knowledge_base.py` 入口也转到此管线，禁止覆盖历史 KB。

### 来源授权门禁（运行命令）

```powershell
python -m raed_agritrust.cli sources-check --ledger data/manifests/sources.example.json
python -m raed_agritrust.cli sources-check --ledger data/manifests/sources.discovered-2026-10-06.json
```

校验来源台账的字段、六项用途权限（`download/index/train/distill/redistribute/external_teacher`）、证据要求与 quarantine 规则。缺失字段不等于 `yes`，`unknown` 一律不放行。

### 真实 dense 检索（需要 .env）

BGE-M3 权重未在本地下载，dense 基线通过硅基流动的 OpenAI 兼容接口调用。向外部服务发送文本属于数据外发，因此必须显式加 `--allow-network`；`RAED_TEACHER_ENABLED=false` 时教师生成被硬性拒绝。

```powershell
$env:PYTHONPATH = 'src'
python -m raed_agritrust.cli retrieval-eval `
  --corpus  data/fixtures/retrieval-corpus.jsonl `
  --queries data/fixtures/retrieval-queries.jsonl `
  --qrels   data/fixtures/retrieval-qrels.jsonl `
  --manifest data/fixtures/manifest.json `
  --retrievers bm25,dense,hybrid-dense `
  --embedder siliconflow --allow-network
```

变量名见 `.env.example`。`.env` 已被 Git 忽略，密钥永不入库；任何曾经贴进聊天、截图或工单的 key 都应视为已泄露并轮换。

若需要安装CLI，可以在独立虚拟环境中执行 `python -m pip install -e .`；这会获取构建依赖，当前任务没有运行该安装步骤。正式ML环境将在组件兼容验证后建立独立锁文件与容器，不使用当前无依赖基础工具的成功运行证明训练可用。

课题原文件可重新抽取：`python scripts/extract_topic.py`。该脚本只读取Word正文文字与表格文本，不做版面或图片内容识别；保存原文件用于人工核对。

## 结构

```text
src/raed_agritrust/       证据归档、分词、指标、检索、评测、来源门禁、HTML抽取切块、外部provider、剂量规则、R4契约、三重过滤
tests/                   单元测试：证据、分词、指标、检索、评测防泄漏、来源门禁、provider契约、剂量规则、R4闸门、三重过滤
configs/                 设计配置与可运行检索配置；未选定模型revision标null
prompts/                 总提示词、教师与学生模板
data/fixtures/           合成工程夹具；非农业数据，synthetic=true
data/manifests/          来源及用途授权台账；正式放行状态以最新审计为准
experiments/             实验记录协议、run清单与已落成的夹具运行记录
infra/                   部署边界与后续环境验证要求
scripts/                 课题抽取、模型获取、发现清单转台账、教师出题等显式工具
docs/source/             用户原始课题材料与可定位抽取文本
docs/protocols/          冻结的评测协议（口径变更须新建版本）
docs/research/           公开来源调研、上游版本快照、来源发现报告
docs/adr/                重要选择与未定验收口径
docs/compliance/         许可、依赖和权利记录
docs/ai-sessions/        可见交互整理与不可覆盖的内容快照
.github/workflows/       基础CI，无GPU和外部模型调用
```

## 下一阶段

在已完成的全量规范化快照上，按候选数据资格审核提示词核验逐来源用途授权、补主张证据、组织真实专家审核，并增量导出合格片段、QA 与评测题。专家或外部调用条件缺失时继续完成不依赖它们的工程和待审包。随后在真实授权语料上验证词法检索，再按实际许可与资源加入 dense、重排、证据蒸馏和学生训练；同时确认 R7 验收含义、合法同规模农业对照和可用算力。具体退出条件见技术架构与课题要求。

许可证边界见 [NOTICE.md](../compliance/NOTICE.md)，安全与证书规则见 [SECURITY.md](../../.github/SECURITY.md)。本仓库未选择对外开源许可证；上游候选被引用不表示已复制、安装或获准用于本项目。
