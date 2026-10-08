# 当前数据位置说明

用户原话：「目前的数据在哪里」。本记录仅整理本轮可见请求、答复摘要和实际检查，不是客户端完整聊天导出。

本轮基线提交为 `b002652df7330c9c5631aecdfc4fae1b95753d7a`。读取了仓库规则、README、需求、架构、会话证据协议及最近完成归档，按最新稳定完成审计回答位置问题。没有重新执行清洗，没有修改完成快照或放宽用途审核。

## 给用户的答复摘要

项目根目录为 `G:/Code/RAED-AgriTrust-SLM/`。当前完成运行是 `full-20261008-v3`：

| 位置（相对项目根目录） | 内容 |
|---|---|
| `data/raw/` | 原始下载数据，保留原文件 |
| `data/quarantine/full-unification/full-20261008-v3/canonical_records.jsonl` | 5,337,025 条统一规范记录，包含候选、题录、待审与拒绝状态 |
| `data/quarantine/full-unification/full-20261008-v3/candidate_chunks.jsonl` | 1,487,662 个正文精确不同的候选片段 |
| `data/quarantine/full-unification/full-20261008-v3/ordinary_qa_candidates.jsonl` | 214,734 条普通 QA 候选 |
| `data/quarantine/full-unification/full-20261008-v3/state.sqlite` | 原文存储与持久化处理状态 |
| `data/interim/full-unification/full-20261008-v3/` | 输入清单、出处关联、去重、拆分及处理台账 |
| `data/processed/full-unification/full-20261008-v3/` | 完成清单及正式出口；正式索引、训练与评测数据仍为空 |

候选数量不代表正式合格数量。来源授权、独立证据及专家签认尚待补齐；全量清洗完成不等于学生训练或课题验收完成。原文与大数据保存在本地 Git 忽略目录；私有 SSH 远端归档代码、经审阅的报告和清单。完成审计入口为 `docs/research/2026-10-08-full-unification-completed.md`。

## 实际检查与结果

在项目根目录使用 PowerShell `Get-Item -LiteralPath` 检查下列文件，均实际存在：

| 文件 | 字节数 |
|---|---:|
| `canonical_records.jsonl` | 38,504,923,563 |
| `candidate_chunks.jsonl` | 3,352,573,462 |
| `ordinary_qa_candidates.jsonl` | 113,173,879 |
| `state.sqlite` | 47,277,539,328 |
| interim 中的 `input_manifest.json` | 5,486,949 |
| processed 中的 `dataset_manifest.json` | 11,851 |
| processed 中的 `corpus/chunks.jsonl` | 0 |
| processed 中的 `training/ordinary_qa_train.jsonl` | 0 |
| processed 中的 `evaluation/r4_frozen.jsonl` | 0 |

行数引用完成审计及冻结清单，本轮没有重新逐行扫描这些大文件。`Get-ChildItem` 也确认原始目录存在 external、discovered、hf 和各已下载基准子目录。

`git status --short` 仅显示原有三个未跟踪校准报告路径，全部保留；`git rev-parse HEAD` 返回上述基线。实际运行证据检查：

```powershell
$env:PYTHONPATH = 'src'
$env:PYTHONIOENCODING = 'utf-8'
& 'G:/Languages/Anaconda/Anaconda/python.exe' -m raed_agritrust.cli verify-all --root .
```

退出码 0，输出 `Verified 22 session manifest(s), 109 archived artifact(s)`。本轮没有代码变更，无需重跑数据流水线或单元测试；没有访问新增网页，也没有外发原始数据。

本记录写入后待执行：以独立 session ID `2026-10-08-full-unification-data-locations` 运行 `record`，再检查 `verify-all`，仅暂存本说明、新清单与新内容寻址对象，检查 diff 后提交并通过配置的 SSH 远端推送。实际归档及推送结果以本轮工具输出和 Git 提交为准，包含清单的提交可用 `git log -- docs/ai-sessions/2026-10-08-full-unification-data-locations/manifest.json` 定位。
