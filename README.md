# RAED-AgriTrust-SLM
面向农户与基层农技推广人员的智能咨询需求，针对现有农业大语言模型幻觉频发、通用大模型农业专业知识不足、大参数模型部署成本高等问题，研究农业知识库构建、证据接地的知识蒸馏数据生产、农业幻觉评测与小模型可信训练方法，实现可信、低成本的农业咨询小模型，为农业技术推广提供技术支撑。

当前阶段：已有来源发现、真实材料下载、解析切块、检索与评测基线、来源用途闸门和研发证据归档。2026-10-08稳定复核的旧候选知识库为 **1,467,234行**，名义数量超过百万；首批已实际处理20,000行，形成6,573个内容候选，候选正文精确不同的chunk为10,170。**整体课题尚未达标**：首批已正确读取Mxode，但旧全量构建器/KB仍有字段错位；来源正式放行、ID唯一性、完整溯源和评测独立性仍待修复，尚无≥2万合格蒸馏及学生模型验收证据。最新情况见[当前数据与全量格式复核](docs/research/2026-10-08-data-unification-readiness.md)。目标仓库为 [12334rrr/RAED-AgriTrust-SLM](https://github.com/12334rrr/RAED-AgriTrust-SLM)，按用户要求保持私有。

## 数据来源现状

目前已下载真实候选资料；候选知识库、24,325行中间QA池、500行开发评测和100行教师改写之间存在派生关系，不能累加为总有效量。来源台账去重后137个source_id仍全部quarantine，正式用途放行0；文件数量和许可字符串不等于正式质量验收。`data/fixtures/`始终是合成工程夹具。详细数量、hash与局限见[本轮库存清单](docs/research/2026-10-07-project-data-inventory.json)。

历史的第一轮Tavily来源发现定位了68个候选（58个官方），覆盖农药法规、病虫测报、栽培指导、推广平台四类，见[发现报告](docs/research/2026-10-06-source-discovery.md)与[发现台账](data/manifests/sources.discovered-2026-10-06.json)。后续已扩展来源并下载AGRIS-ODS；当前应按最新台账和稳定审计判断。农药法规、登记和标签仍须核对适用日期、地区与修订版本，不能只检索到旧文就认为现行有效。

从候选材料进入正式使用，须完成逐用途审核并登记 `permission_evidence_ref`，依明确开放许可或实际授权将符合条件的来源放行；许可不明的材料继续隔离。访问、索引、训练、蒸馏、再分发和外部模型处理分别判断。下一步先修已有数据、授权溯源和评测，再依据有效量缺口扩充，执行[完整整改提示词](prompts/DATA_REMEDIATION_AND_ACCEPTANCE.zh-CN.md)。

## 从这里开始

| 入口 | 用途 |
|---|---|
| [完整研发总提示词](prompts/MASTER_PROMPT.zh-CN.md) | 可复制给新AI，覆盖数据选取、技术选型、蒸馏、评测、合规与复现 |
| [数据整改与完整验收提示词](prompts/DATA_REMEDIATION_AND_ACCEPTANCE.zh-CN.md) | 基于当前百万候选资料的实际缺陷，完整指导修复、三重过滤与逐项验收 |
| [全量清洗与统一格式提示词](prompts/FULL_DATA_CLEANING_AND_UNIFICATION.zh-CN.md) | 实现入口 `data-unify`；[运行配置](configs/data-full-unification.json)、[统一字段与迁移](docs/data/unified-agri-v1.md)；完成状态以具体 run manifest 为准 |
| [当前数据与全量格式复核](docs/research/2026-10-08-data-unification-readiness.md) | 当前总量、首批候选10,170个不同正文chunk、ID/权限问题及实际要求差距 |
| [现有数据首批清洗提示词](prompts/FIRST_BATCH_DATA_PROCESSING.zh-CN.md) | 首批已处理20,000行，结果须结合最新独立审计；[原计划配置](configs/data-first-batch.json)的状态不代替运行清单 |
| [2026-10-07全部数据评估](docs/research/2026-10-07-project-data-assessment.md) | 保留历史数量、指标差距与稳定审计证据 |
| [CLAUDE.md](CLAUDE.md) 与 [AGENTS.md](AGENTS.md) | Claude与Codex的仓库协作规则；采用标准大写文件名 |
| [课题要求](docs/requirements.md) | 原文指标、定义、验收映射和歧义 |
| [技术架构](docs/architecture.md) | 组件候选、数据特征对应方法、实验矩阵、两年计划与预算草案 |
| [检索评测协议 v1](docs/protocols/retrieval-evaluation-protocol.md) | **已冻结**的指标口径、防泄漏规则与报告要求 |
| [R4评测集协议 v1](docs/protocols/r4-evalset-protocol.md) | **已冻结**的幻觉/农药安全评测集契约、剂量规则与三重过滤口径 |
| [RAG研究](docs/research/2026-10-05-rag-research.md) | 官方代码、论文、技术博客与公众号查询线索 |
| [数据与合规研究](docs/research/2026-10-05-data-compliance.md) | 来源授权、农药依据、模型与数据许可 |
| [数据集调查](docs/research/2026-10-06-datasets.md) | 42 个现有农业数据集的许可核验与可用性结论 |
| [基准获取报告](docs/research/2026-10-06-benchmark-acquisition.md) | 5 个基准的下载、实测条数 vs 声称、许可矩阵 |
| [基准内容分析](docs/research/2026-10-06-benchmark-content-analysis.md) | 里面到底是什么、质量缺陷、对课题能用什么 |
| [数据获取与转化方法](docs/research/2026-10-06-data-acquisition-and-conversion-methods.md) | 六个替代方向的获取方法 × 转化方法，对齐 Chunk/R2/R4 三契约 |
| [官方数据集优先策略与实测产率](docs/research/2026-10-06-official-datasets-conversion.md) | 24,325 条官方数据集统一 QA 池 + 68 来源站内 BFS 实测（2,600 页 → 11,603 去重片段）与 R1 缺口算术 |
| [Skills研究](docs/research/2026-10-05-skills.md) | 已核验候选、适用性、许可与上传风险；本轮未安装 |
| [会话证据协议](docs/ai-sessions/README.md) | 每轮记录、脱敏、快照与复现 |

## 本地运行

无需GPU、外部API或运行依赖；Python 3.11–3.13均为支持范围。本轮本机实测Python 3.13.9。PowerShell在项目根目录执行：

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

先确认R7“幻觉检出率降低”的验收含义、合法同规模农业模型对照和可用算力；同时建立来源授权台账与小规模解析试点。检索侧已具备词法基线与评测闭环，下一步是接入真实授权语料、按来源族拆分并冻结测试集，然后加入dense与重排对照，最后实现教师三重过滤与学生训练。具体退出条件见技术架构。

许可证边界见 [NOTICE.md](NOTICE.md)，安全与证书规则见 [SECURITY.md](SECURITY.md)。本仓库未选择对外开源许可证；上游候选被引用不表示已复制、安装或获准用于本项目。
