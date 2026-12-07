# 12 月 7 日接手续做：第 27 波全局审计与级联发布

## 用户可见需求与范围

接续用户设为活跃的全量数据准备目标，在本机私有工作区 `/Users/wangchunbo/Code/RAED-AgriTrust-SLM` 实际处理、修复断点、验证并交付按用途可消费的数据，直到 R1–R4 与共同交付逐项有证据。范围限数据准备与数据验证；学生训练、部署和课题整体验收留待后续。用户原话见 `prompts/WORKBUDDY_CONTINUE_DATA_PREPARATION_20261207.zh-CN.md`；本文只记录本次可见任务、实际命令、检查结果、变更、限制与下一步。

## 基线与接手检查（2026-12-07）

- Git HEAD `068be024323bdc44b8ebb38e1f286c17feecb0fa`（`main`，与 `origin/main` 一致），交接代码基线 `cd72d2c` 之后仅多一个交接文档提交。工作区保留既有修改：`scripts/run_continuous_data_preparation.py`（R3 接地诊断/返修接入）、`data/manifests/dashboard-raw-extensions.json`，以及 AGRIS/PMC manifest 和 R3 诊断脚本等未跟踪文件；本次未改这些既有代码。
- 以项目自身 `live_lease`（OS `flock`）实测 9,123 个锁文件：**0 个活动持有者**；`pgrep` 无 Python 工作者。状态文件写于 12 月 4 日的 `running` 无进程或锁佐证，按交接要求从冻结计划恢复。
- 交接初测可用空间约 81 GiB，冻结保护线 80 GiB（`frozen_reserve_bytes=85899345920`）。
- 交接快照实跑 `PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/publish_unified_candidate_data.py verify --snapshot unified-candidates-57d39633c8caa4e7755b`，JSON 结果：R1 1,992 / R2 1,046 / R3 3,730 / R4 545，72 道检索题、143 道历史农药题、4 维、4,356 来源族、四类正式放行均为 0、正式 Hit@5 与接地率未测、跨拆分精确问题与来源族冲突均为 0。

## 实际执行的命令与结果

1. 启动统一入口：
   `PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -u scripts/run_continuous_data_preparation.py`。
   启动后复查真实进程：9 个工作者 Python 进程（含控制器、`run_data_preparation_pipeline.py`、PMC 采集/许可/筛查、R1 审核、R2 复查、R3 并行、磁盘缺口恢复）；`_whole-pipeline.lock` 的 OS 租约为真；重扫 9,471 个锁文件有 10 个真实持有者。确认没有重复启动同一工作者。
2. 核对第 26、27 波筛查：`data/processed/pmc-continuation-screen/pmc-data-screen-20261117-01-w026/manifest.json` 与 `-w027/manifest.json` 的全部 inputs/outputs 绑定逐项验证通过；报告计数分别为 `machine_screened_pending_semantics=13,866 / 8,235`，与交接一致；第 28 波无筛查 manifest。全局去重拆分审计停留在第 25 波（`_status.json` 的 `global_dedup_split` 指向 `preparation-leakage-pmc-w025`，`through_wave=25`），且 `split-audit` 无活跃工作者。
3. 实跑增量发布：
   `PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/run_preparation_audit_release.py --audit-run preparation-leakage-pmc-w027 --parent-audit preparation-leakage-pmc-w025 --last-wave 27 --pesticide-snapshot codex-pesticide-20261117-01-s004 --pipeline-run data-preparation-pipeline-20261118-03`。
   输出：审计 1,346,828 条观测（第 25 波为 1,320,003），排除 3,636 条（隔离保留族组件 2,087 / 跨拆分组件 1,549），新增第 26、27 波冲突已入账，`production_membership_changed=false`。审计 manifest 143 个输入/输出绑定与排除清单 2 个输出绑定全部验证通过；流水线状态更新为 `through_wave=27`、`audited=1346828`。
4. 级联工件（控制器自动接续，逐项读取当前状态而非沿用旧计数）：R1 台账 `preparation-leakage-pmc-w027/report.json` 得去重候选上限 **933,002**（第 25 波 911,000），距百万候选缺 **66,998**，`semantic_review_pending=933,002`；R1 发布 `r1-reviewed-auto-preparation-leakage-pmc-w027-7` 含 774 条研究用途原文、物理索引逐条核对通过；R4 以 `r4-split-preparation-leakage-pmc-w027` 重放 545 题（普通 402 / 历史农药 143），四维、215 来源族，新增拆分隔离 0，正式放行 0。
5. 新统一包 `unified-candidates-b31b8cf093bf728235db` 已被登记为当前 `final_bundle`；实跑 `publish_unified_candidate_data.py verify --snapshot unified-candidates-b31b8cf093bf728235db`：R1 **2,012**（较交接 +20）、R2 1,046、R3 3,730、R4 545，全部可加载，跨拆分冲突 0，正式资格与指标仍未测。中间还观察到 `unified-candidates-67c33f0729d8297fdac4`、`unified-candidates-d934c4770a761db5650b` 两个重载通过的版本，最终以流水线登记版本为准。
6. 全量回归：按既有项目命令
   `NO_PROXY=localhost,127.0.0.1,::1 no_proxy=localhost,127.0.0.1,::1 PYTHONNOUSERSITE=1 PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests`，**1,101 项通过**，日志 `data/interim/data-preparation-pipeline-20261118-03/_tests-workbuddy-20261207.log`。三个未提交 R3 脚本另经 `py_compile` 通过。
7. 磁盘：初测 81.08 GiB，审计与级联工件写入后一度降至约 75 GiB。编写并短暂运行 `data/interim/workbuddy-storage-20261207-01/_compact_frozen_index_corpora.py` 尝试仓库既有的 `ditto --hfsCompression --noclone` 无损压缩；对 223 个按各自 `corpus_sha256` 逐字节验证的冻结语料实测**节省 0 字节**（已高度压缩），即停止，删除未完成临时文件，冻结输入绑定复核仍有效，未改动任何语料。该方案记录为不适用于本轮，未继续消耗 I/O。PMC 第 28 波磁盘缺口工作者自身在边界前冻结（`recover_pmc_disk_gaps.py` 检查 `reserve_bytes`），未越过保护线继续下载。

## 限制与真实断点（未宣告完成）

- **Codex CLI 缺失是硬阻塞**：`which codex`、多路径 `find`/Spotlight/`npm list -g` 均未找到可执行文件；`~/.codex/` 配置存在且当日更新，但 `scripts/run_codex_data_preparation.py:131` 的 `subprocess.run(['codex', ...])` 抛 `FileNotFoundError`。因此下列工作者本轮真实失败并以退避重试（非额度等待），日志均见 `_<job>.log`：`r1-new-pmc-review`、`r1-later-pmc-review`、`r1-pmc-review-017-024/025-025/026-027`、`r1-agris-pmc-review`、`r2-later-pmc-review`、`r3-parallel`、`r3-grounding-diagnostic`。R3 诊断仍为 24/36（两轮均支持 2、均不支持 17、分歧 5），返修队列未生成。DeepSeek 备用需要未设置的 `DEEPSEEK_API_KEY` 且 `RAED_TEACHER_ENABLED` 门禁关闭，不能绕过。下一步需由用户恢复本机 Codex CLI 与授权，再用同一 run ID/冻结输入续跑，禁止伪造回执。
- R1 候选上限 933,002 仍低于 100 万，且正式语义合格 0；第 26、27 波语义复核因上述阻塞无法推进。
- R2 无正式金标与 Hit@5；冻结 72 题中 39 题有部分或直接支持、其中 3 题直接支持；69 条缺证来源工作项继续保留。
- R3 3,730 条是研究候选，正式接地率未测；R4 545 道是模型候选，正式独立资格 0。共同交付的最终数据卡尚不能发布。
- 磁盘余量接近保护线，后续新增采集须先处理配额或存储，不能靠压缩已高度压缩的冻结语料解决。

## 变更与交付

- 未修改现有代码与已有未提交修改；新增本机临时工作目录 `data/interim/workbuddy-storage-20261207-01/`（压缩试验的冻结输入、脚本、日志）与本文会话记录。
- 数据侧实际推进：第 27 波全局审计发布、R1 台账与发布、R4 最新拆分重验、统一包 `b31b8cf0` 登记；均落在其既有数据路径，未进入 Git。
- 复现入口：统一入口命令与两项 verify 命令见上文；状态与证据在 `data/interim/data-preparation-pipeline-20261118-03/_status.json`、`_supervisor-status.json` 与 `_pipeline.sqlite`。
