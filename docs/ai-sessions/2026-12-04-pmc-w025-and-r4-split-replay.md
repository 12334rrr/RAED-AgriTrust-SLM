# 第 25 波增量拆分审计与 R4 复核

## 请求与基线

接续用户保持活跃的统一全量数据准备目标。基线为 `16d3fbb`。本轮将已筛分的普通 PMC 第 25 波纳入全局闭包，并按新审计复核已有评测题。不涉及学生训练、部署或付费模型新增调用。

## 运行证据

- 实跑 `scripts/advance_preparation_leakage.py --run-id preparation-leakage-pmc-w025 --parent preparation-leakage-pmc-w024 --last-wave 25 --pesticide-snapshot codex-pesticide-20261117-01-s004`，再用 `scripts/run_preparation_audit_release.py --audit-run preparation-leakage-pmc-w025 --last-wave 25 --pesticide-snapshot codex-pesticide-20261117-01-s004 --pipeline-run data-preparation-pipeline-20261118-03` 发布。沿用旧图，仅补新来源词面关系并重算全部拆分闭包。独立重查 133 项输入和 2 项输出绑定，全部 5,008 条旧词面边保留，未发现新增词面边或旧判定变化。2,739 条新增观测包括 2,161 条候选、578 条隔离。全图覆盖 1,320,003 条观测，其中 3,484 条有拆分或保留来源族冲突。
- 自动 R1 台账去重后有 911,000 条待质量复核候选，数量距百万仍缺至少 89,000 条。第 25 波的 1,844 条经原件和许可准入后进入独立的 Codex 语义复核队列。报告见 `data/processed/r1-source-inventory/preparation-leakage-pmc-w025/report.json`，续跑队列为 `data/processed/codex-knowledge-review/r1-pmc-review-w025-w025`。
- 实跑 `scripts/revalidate_r4_split_release.py --audit preparation-leakage-pmc-w025 --pipeline-run data-preparation-pipeline-20261118-03`。重放现有 545 道题的证据位置与最新拆分图，逐题落盘，累计 215 个来源族，覆盖 4 维，143 道为历史农药题。未新增隔离。验证 8 项输入、3 项输出及保留题文件与原版字节逐项一致。独立金标、问题释义覆盖率及现行登记资格保持待核验，正式 R4 计数为零。
- 第 25 波自动接续 R2 缺证盲审，为 16 道问题找到 34 对候选，33 对一致判为无支持，1 对分歧隔离。合并后共 1,046 条判定，39 道题有部分或直接支持，其中 3 道有直接支持。没有测量正式 Hit@5。统一包 `unified-candidates-96bb5a12c3d8ded9c82d` 实测重载 R1 1,992 条、R2 1,046 条、R3 3,221 条和 R4 545 道。4,203 个来源族，跨拆分的精确问题及来源族冲突均为零。核验命令为 `scripts/publish_unified_candidate_data.py verify --snapshot unified-candidates-96bb5a12c3d8ded9c82d`。
- 统一入口已接管增量审计及 R4 重验，并重新核验采集、R1 模型审核和 R3 进程仍在运行。运行状态见 `data/interim/data-preparation-pipeline-20261118-03/_supervisor-status.json`。本轮无新增 DeepSeek 费用。

## 代码与验证

全量 1,099 项单元测试通过。实跑 `NO_PROXY=localhost,127.0.0.1,::1 no_proxy=localhost,127.0.0.1,::1 PYTHONNOUSERSITE=1 PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests`。日志在 `data/interim/data-preparation-pipeline-20261118-03/_tests-w025-r4.log`。正式数据资格和最终数据卡仍待完成。
