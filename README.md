# RAED-AgriTrust-SLM
面向农户与基层农技推广人员的智能咨询需求，针对现有农业大语言模型幻觉频发、通用大模型农业专业知识不足、大参数模型部署成本高等问题，研究农业知识库构建、证据接地的知识蒸馏数据生产、农业幻觉评测与小模型可信训练方法，实现可信、低成本的农业咨询小模型，为农业技术推广提供技术支撑。

当前阶段：课题需求、完整研发提示词、公开技术调研、工程规范、研发证据归档工具、**可运行的检索基线与冻结评测协议**、**来源授权门禁**、**HTML 抽取与切块**，以及**已登记 68 个候选来源的发现台账**。已具备真实 dense 检索能力（经硅基流动调用 BAAI/bge-m3，1024 维）。**仍然没有可用的真实农业语料**：68 个候选全部处于 quarantine、六项用途全部 unknown，须逐项完成权利审核后才能入索引；**未训练学生模型、未达成任何课题指标**。目标仓库为 [12334rrr/RAED-AgriTrust-SLM](https://github.com/12334rrr/RAED-AgriTrust-SLM)，按用户要求保持私有。

## 数据来源现状

**目前没有任何真实农业语料。** `data/fixtures/` 是合成工程夹具，不是知识库。这是与课题要求（≥100 万有效片段、2 万条蒸馏样本、≥500 评测题）之间最大的缺口。

已完成的是**来源发现**这一层：第一轮 Tavily 实测定位了 68 个候选（58 个官方），覆盖农药法规、病虫测报、栽培指导、推广平台四类，见 [发现报告](docs/research/2026-10-06-source-discovery.md) 与 [发现台账](data/manifests/sources.discovered-2026-10-06.json)。其中最重要的一个发现是时效问题：2025-08-01 的部级规章修改决定自 2026-01-01 施行，意味着检索到的 2017/2022 年农药规章文本**已全部是修改前版本**，入库前必须叠加该决定核对现行条款。

从"已发现"到"可用"隔着**权利审核**这一道闸门，目前一条都没过：公开可访问不等于可检索、可训练、可再分发或可交外部模型处理。下一步是逐项联系权利人、登记 `permission_evidence_ref`、把个别来源从 quarantine 放行到 `approved`，然后才能谈真实语料入库。

## 从这里开始

| 入口 | 用途 |
|---|---|
| [完整研发总提示词](prompts/MASTER_PROMPT.zh-CN.md) | 可复制给新AI，覆盖数据选取、技术选型、蒸馏、评测、合规与复现 |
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

### 来源授权门禁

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
data/manifests/          来源及授权台账（示例 + 已发现的68条quarantine记录）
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
