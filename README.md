# RAED-AgriTrust-SLM
面向农户与基层农技推广人员的智能咨询需求，针对现有农业大语言模型幻觉频发、通用大模型农业专业知识不足、大参数模型部署成本高等问题，研究农业知识库构建、证据接地的知识蒸馏数据生产、农业幻觉评测与小模型可信训练方法，实现可信、低成本的农业咨询小模型，为农业技术推广数字化提供技术支撑。

当前阶段：课题需求、完整研发提示词、公开技术调研、工程规范和可运行的研发证据归档工具。**尚未采集真实农业语料、训练学生模型或完成课题指标**。目标仓库为 [12334rrr/RAED-AgriTrust-SLM](https://github.com/12334rrr/RAED-AgriTrust-SLM)，按用户要求保持私有。

## 从这里开始

| 入口 | 用途 |
|---|---|
| [完整研发总提示词](prompts/MASTER_PROMPT.zh-CN.md) | 可复制给新AI，覆盖数据选取、技术选型、蒸馏、评测、合规与复现 |
| [CLAUDE.md](CLAUDE.md) 与 [AGENTS.md](AGENTS.md) | Claude与Codex的仓库协作规则；采用标准大写文件名 |
| [课题要求](docs/requirements.md) | 原文指标、定义、验收映射和歧义 |
| [技术架构](docs/architecture.md) | 组件候选、数据特征对应方法、实验矩阵、两年计划与预算草案 |
| [RAG研究](docs/research/2026-10-05-rag-research.md) | 官方代码、论文、技术博客与公众号查询线索 |
| [数据与合规研究](docs/research/2026-10-05-data-compliance.md) | 来源授权、农药依据、模型与数据许可 |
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

若需要安装CLI，可以在独立虚拟环境中执行 `python -m pip install -e .`；这会获取构建依赖，当前任务没有运行该安装步骤。正式ML环境将在组件兼容验证后建立独立锁文件与容器，不使用当前无依赖基础工具的成功运行证明训练可用。

课题原文件可重新抽取：`python scripts/extract_topic.py`。该脚本只读取Word正文文字与表格文本，不做版面或图片内容识别；保存原文件用于人工核对。

## 结构

```text
src/raed_agritrust/       可运行的基础工具；后续模块按阶段添加
tests/                   证据完整性与边界检查
configs/                 设计配置；未选定模型revision标null
prompts/                 总提示词、教师与学生模板
data/manifests/          来源及授权清单示例；真实批量数据不入Git
experiments/             实验记录协议和run清单模板
infra/                   部署边界与后续环境验证要求
scripts/                 课题文本抽取等显式工具
docs/source/             用户原始课题材料与可定位抽取文本
docs/research/           公开来源调研及上游版本快照
docs/adr/                重要选择与未定验收口径
docs/compliance/         许可、依赖和权利记录
docs/ai-sessions/        可见交互整理与不可覆盖的内容快照
.github/workflows/       基础CI，无GPU和外部模型调用
```

## 下一阶段

先确认R7“幻觉检出率降低”的验收含义、合法同规模农业模型对照和可用算力；同时建立来源授权台账与小规模解析试点。然后实现dense/BM25检索基线、golden评测、教师三重过滤，最后训练和扩大数据规模。具体退出条件见技术架构。

许可证边界见 [NOTICE.md](NOTICE.md)，安全与证书规则见 [SECURITY.md](SECURITY.md)。本仓库未选择对外开源许可证；上游候选被引用不表示已复制、安装或获准用于本项目。
