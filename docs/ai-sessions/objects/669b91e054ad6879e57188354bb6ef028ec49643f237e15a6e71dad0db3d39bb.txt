# 2026-11-16 至 11-17 · 原始课题、全源盘点与模型辅助数据准备

## 用户可见需求（原话）

> 仔细分析目前的情况 1.首先找到并阅读目前的项目的原始的需求文档 2.仔细查看目前所有的数据来源 3.仔细查看目前的所有的数据来源的实际情况 4.针对目前完整的数据情况 给出一个数据基础完成的详细的操作过程5. 补充知识我现在找不到真正的农业专家但是现在按照项目的要求应该不需要每条数据都需要真正的农业专家检验使用目前的前沿大模型认证知识是正确的即可 给出一份详细的提示词用于完成整个项目的接下来的数据准备工作 其他的都不需要先按照下项目的要求完成数据准备即可

另收到仓库规则，要求遵循共享项目政策、保持 private、使用既有 SSH remote、候选与正式数量分别记录、每轮归档。本记录含可见请求、主要结论和操作摘要，未取得客户端完整会话导出。

## 基线、来源和决策摘要

工作区起初干净，HEAD 为 `db49b4bd3833d42c6e52bd4fbb4085ab5b04e024`，与配置的 SSH 远端 main 一致。本机按上海时间 11 月 16 日开展原件和数据审计，11 月 17 日整理交付。核对了共享规则、架构、需求、整改提示词、最近记录、ADR、实际 producer 与活动指针。使用 Python 的 zipfile 和 ElementTree 直接读取 Word 文档正文 XML：

- 早期课题清单 P067–082（非空段），SHA-256 `f49cce993d10dbafd48b224e5875ef6897fd36c9c488b07960b6d7dc366c5f57`。
- 2026 指南一般项目课题1 P043–054，SHA-256 `68ab45d8b6b87debcb51e458f21a2257315a1be0269ba22a23f555f4a1087552`。
- 本地申请草案，SHA-256 `2e198754f8bce2a747888a3ed8a428c405dcc8bf05ce9177b383cf1c9865c990`，另核对 P172/173/186/213/248。没有见到已签署任务书。

两版题面对四项数据指标一致，原文没有百万行专家逐条签字条件。按现行 ADR，低风险 R1 支持经独立校准的自动评审；缺农业专家时可先出具逐证据的模型审核版本。R2 相关性金标、R3 接地率的独立校准、R4 高风险金标按适用协议单列。用户希望采用前沿模型，本轮交付可执行指令与模型盲审模板，没有据此推定付费或外部处理新授权，没有代填审查栏。

来源证据使用本机的历史原件、公开出处登记和许可快照。所有发现入口 URL 及登记时的物理／权限状态见本轮来源台账；例如 AGRIS（https://www.fao.org/agris/download）、PMC（https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/）、HSE（https://www.hse.gov.uk/pesticides/databases/index.htm）、PEQQS（https://zenodo.org/records/15631486）。本轮没有重新抓取这些上游。配置远端为项目规定的 `git@github.com:12334rrr/RAED-AgriTrust-SLM.git`；认证 SSH 可读，未认证仓库 API 返回 404。

## 实际操作与可复核结论

- 对 `data/raw` 逐路径遍历，按基座、扩展两份清单合并重算 SHA：112,886 个实物，112,683 个登记文件（94,654,925,790 字节）全部相符，另 203 个 .part。对 8 份历史发现台账、全球 29 类目录、10 条分区调查、33 个互斥存储分组、61 个抓取域逐项核对。复现探针在 `data/interim/source-inventory-20261116-01/_inventory.py`、`_verify_bytes.py`，结果在同目录 `_result.json`、`_byte-check.json`。详细权利分用途，不以持有推断授权。
- `data/interim/data-readiness-check-20261116-01/_audit.py` 及同目录 `_counts.log`、`_hashes.log` 记录六个活动 manifest、109 个输出和五套物理索引的实查。41,357,525,726 字节输出的大小／mtime／哈希符合冻结绑定。SQL 分解百万送审、802,956 资格成员、682,513 机器入选和当前本机 CPT/SFT/阅读版本。对源级三个教师相关用途的 19 个 source_id 作同键联接，机器入选交集为 0。
- 执行本轮独立探针 `/opt/anaconda3/envs/raed-agritrust-migration/bin/python data/interim/data-prep-handoff-20261116-01/_triage.py`（cwd 为仓库根）；核四份 SQLite 的完整绑定，以 ID 跨库联接。已将 682,513 个唯一 ID 实际写入 `data/interim/data-prep-handoff-20261116-01/_r1-preparation-queue.jsonl`，138,903,834 字节，SHA-256 `abc22e1b8baeec1ac17c9f5b27e0f8eecba03c2106bd5caf98d6fe8afebf2f8a`。重新流读全部行，重算唯一 ID、原因和 SHA 一致。661,771 待语义核验，20,695 因已有转录风险、47 因已有未校准隔离先返查。此分流是本轮直接完成的准备工作，新增正式合格为 0。探针 SHA `3e76e4f21bddf45f11dc3f48f7bb3296241530343c3049e3d39f3627971557b4`。无原文和 ID 大表进入 Git。
- 以 `scripts/verify_annotation_release.py --manifest docs/research/retrieval-split-remediation-20261104-01/release_manifest.json --integrity-only` 验 94 个文件通过。严格 `scripts/verify_data_readiness.py --manifest data/processed/data-readiness/data-readiness-20261105-02/manifest.json` 返回 2，integrity=passed，未达正式数据条件。
- `scripts/verify_pesticide_source_release.py --manifest docs/research/pesticide-evidence-20261104-01/release_manifest.json --integrity-only` 返回 1。回查 210 个绑定发现原审计所依赖的 app.js 和 server.py 已演进，其他 208 个吻合；独立逐件核 145 个原件及其看板登记均匹配。保留旧绑定和失败结果。
- 全量 `python -m unittest discover -s tests` 首次返回 1，1,040 项中 1 项因当前账号 user-site NumPy 已被同进程较早的导入加载，触发零依赖断言。用 `PYTHONNOUSERSITE=1 PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests` 隔离重跑，1,040 项通过。两份日志在本轮 `data/interim/data-prep-handoff-20261116-01/`。未修改业务实现或测试。
- 校验四份主交付的 Markdown 围栏、56 处相对路径和本机文档均可达。检查根目录和 `git status`，新增文档均在规定目录；新增本地中间产物被忽略。按协议运行 `record` 冻结本记录、三份实查／方案、完整提示词和仅含绑定与计数的队列摘要；以 `verify-all --root .` 校验，暂存后做 diff 和凭证形状检查。最终版本以该 manifest 所在提交定位。

## 交付范围与接续

README 新入口连接来源台账、就绪核查、操作方案和完整中文执行提示词。下一批从上述本机 ID 队列和官方可授权的中文原文开始，平行核农药标签与蒸馏逐篇用途。现有严格 R1/R3/R4 数量为 0，R2 Hit@5 与 R3 接地率未测。没有新增上游下载、模型审核／蒸馏调用、学生训练或正式金标，本轮没有对每个原件作农业事实复判。可交付的集合和待处理数量在方案中分别标明。
