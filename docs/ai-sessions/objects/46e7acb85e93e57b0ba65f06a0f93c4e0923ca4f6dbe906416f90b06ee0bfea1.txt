# 2026-12-07 WorkBuddy 本地数据清理与已授权模型通道恢复

## 用户需求（可见原文）

> 读取项目目标 自己进行完成数据的清理工作

解读：按项目目标和 `prompts/AUTONOMOUS_DATA_CLEANING_AND_RELEASE.zh-CN.md` 的全自动路线，在本机继续做不依赖新增人工审核的数据清理与验证；模型支路只在既有授权与门禁范围内运行。

## 现场与决策

- 归档前 Git HEAD：`f60ea20bf64f0e7a06501d182cb78a04934ec832`；保留既有未提交修改与未跟踪数据。
- 统一控制器仍在运行（PID 4580），持有 `_whole-pipeline.lock`；另有 PMC 采集/筛查/发布真实进程，未停止。
- 磁盘从 81.08 GiB 降至 76.88 GiB，低于 80 GiB 冻结保护线；PMC 第 28 波按既有逻辑冻结。
- 上轮硬阻塞是 `codex` CLI 二进制缺失。依赖台账 `docs/compliance/dependencies.csv` 已登记 `codex-cli 0.169.0-alpha.11.1`、Apache-2.0、用户 2026-11-17 明确授权、ChatGPT 登录。未改任何教师门禁或 `.env`。
- 数学隔离复核：20,695 条 `source_math_flag` 中，抽样 100 条全部存在真实 JATS 数学跨度重叠；前约 974 个父级的理由为 `unvalidated_rich_math_flattening` 2,648、`numeric_base_superscript_flattening` 2,577、`numeric_unicode_superscript_flattening` 21。结论是既有隔离合理，未把候选误放行。
- 世界银行 57 GiB 观测 JSONL 有明确 `observations_sha256` 绑定；旁边的 3.8 GiB `_observations.sqlite.gz` 是 SQLite 中间态而非该 JSONL 的等价副本，未删除任何原始或冻结文件。

## 实际命令与结果

1. 恢复已授权 CLI（项目外隔离安装，不改项目代码）：

```zsh
mkdir -p /Users/wangchunbo/.raed-tools/codex-cli
cd /Users/wangchunbo/.raed-tools/codex-cli
npm install --no-save --ignore-scripts @openai/codex@0.169.0-alpha.11.1
```

   - `npm view @openai/codex@0.169.0-alpha.11.1` 返回 version `0.169.0-alpha.11.1`、license `Apache-2.0`、官方 tarball `https://registry.npmjs.org/@openai/codex/-/codex-0.169.0-alpha.11.1.tgz`，仓库 `https://github.com/openai/codex.git`。
   - 安装后 `codex --version` = `codex-cli 0.169.0-alpha.11.1`；`codex login status` = `Logged in using ChatGPT`。
   - 为让既有工作者继承的 PATH 可解析，建立两个符号链接：`/opt/anaconda3/bin/codex` 与 `/opt/anaconda3/envs/raed-agritrust-migration/bin/codex`，均指向上述固定版本二进制。项目文件与权限配置未改。

2. 复核数学修复队列（只读探针，未发布新版本）：

```zsh
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python data/interim/math-repair-recheck-20261207-01/_probe.py
```

   - 结果：100/100 有条真实重叠，0 可恢复；父级原文与 5,010 个唯一父库均可解析。

3. 恢复并跑完 R3 接地诊断（与控制器相同 run ID、冻结输入）：

```zsh
PATH=/opt/anaconda3/envs/raed-agritrust-migration/bin:$PATH PYTHONPATH=src \
  /opt/anaconda3/envs/raed-agritrust-migration/bin/python -u scripts/run_r3_grounding_spotcheck.py \
  --run-id r3-auto13-w025-diagnostic --snapshot r3-reviewed-auto-13 \
  --audit preparation-leakage-pmc-w025 --r4 r4-split-preparation-leakage-pmc-w025
```

   - 退出码 0；状态从 24/36 推进到 **36/36 verified**。
   - 36 条：两轮均支持 7、两轮均不支持 24、分歧 5；按决策 answer 20、abstain 8、clarify 8。
   - 目录 manifest 的 22 个输入/输出绑定全部有效；`formal_grounding_rate: null`、`independent_human_review: false`、`new_formal_R3_records: 0`，不冒称正式达标。

4. 生成 R3 返修队列：

```zsh
PATH=/opt/anaconda3/envs/raed-agritrust-migration/bin:$PATH PYTHONPATH=src \
  /opt/anaconda3/envs/raed-agritrust-migration/bin/python -u scripts/build_r3_grounding_repair_queue.py \
  --diagnostic r3-auto13-w025-diagnostic
```

   - 输出 `data/processed/r3-grounding-repair/r3-auto13-w025-diagnostic/`：`repair_pending=29`，非独占问题 `claim_inventory_incomplete=29`、`decision_requires_recheck=1`、`annotated_claim_unsupported=1`。没有自动伪造修订。

5. 恢复 R2 第 27 波补证：

```zsh
PATH=/opt/anaconda3/envs/raed-agritrust-migration/bin:$PATH PYTHONPATH=src \
  /opt/anaconda3/envs/raed-agritrust-migration/bin/python -u scripts/run_r2_later_pmc_review.py \
  --run-id r2-preparation-leakage-pmc-w027 --audit-run preparation-leakage-pmc-w027 \
  --previous r2-preparation-leakage-pmc-w025 --pipeline-run data-preparation-pipeline-20261118-03
```

   - 从 0 推进到 **24/129**，出现 3 个 `succeeded` 回执，输入 token 约 31,313/次。
   - 随后报告真实订阅额度上限：`try again at Dec 10th, 2026 5:11 PM`，状态 `retry_wait`、delay 300。手动续跑进程已停止，锁确认释放；统一控制器保留退避入口，到期后可续跑。
   - 未使用 DeepSeek 兜底：`DEEPSEEK_API_KEY` 未设置、`RAED_TEACHER_ENABLED` 门禁未改。

## 当前状态与限制

- R1：第 27 波审计/台账保持 `through_wave=27`；候选上限 933,002，距 100 万差 66,998；正式 R1 放行仍为 0。
- R2：第 27 波补证 24/129 后遇订阅额度冻结；正式 Hit@5 仍未测。
- R3：诊断 36/36 完成并生成 29 条返修队列；正式接地率未测，新增正式 R3 记录 0。
- R4：既有 545 题在第 27 波拆分下保持；本轮未新增正式题。
- 磁盘 76.88 GiB，低于 80 GiB 保护线；未做破坏性删除或压缩。
- 统一控制器仍在运行；到期或额度恢复后可从相同 run ID 与冻结输入继续。

## 复现与下一步

- 当前可用数据加载验证：`PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/publish_unified_candidate_data.py verify --snapshot <active-unified-tag>`。
- R3 诊断与返修产物路径：
  - `data/processed/r3-grounding-diagnostic/r3-auto13-w025-diagnostic/`
  - `data/processed/r3-grounding-repair/r3-auto13-w025-diagnostic/`
- R2 续跑路径：`data/processed/codex-retrieval-review/r2-preparation-leakage-pmc-w027/`（额度重置后）。
- 后续应按返修队列处理 29 条 grounding 问题，并在冻结样本上完成独立复核；不得把模型意见写成专家金标准。
