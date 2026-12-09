# 2026-12-09 WorkBuddy：启动前端数据展示与数据主线状态核查

## 用户可见请求（原话）
1. “启动前端数据展示”
2. “请继续执行任务”

## 范围与判定
本轮只做两件事：启动并验证本机只读数据观测台（前端），以及核查数据准备主线在模型额度受限期间的可推进部分。未改动任何项目代码、配置、冻结数据或门禁；未宣称正式 R1–R4 达标。

## 环境与启动前状态
- 时间：2026-12-09 15:00 GMT+8。
- 前端启动前：`lsof -iTCP` 未见 8765–8769 任何 Python 监听；无仪表盘进程。
- 数据准备控制器（统一入口 `run_continuous_data_preparation.py`）已退出，仅剩前端进程。
- 磁盘：77.05 GiB，低于 80 GiB 保护线；PMC 第 28 波仍冻结。
- Codex CLI：`/opt/anaconda3/bin/codex` → `codex-cli 0.169.0-alpha.11.1`，可解析。
- 项目内置只读看板：`src/raed_agritrust/dashboard/server.py`（loopback-only、只读、无 CDN），标准入口 `scripts/start_data_dashboard.sh`。

## 执行的命令与结果

### 1. 启动前端数据展示
```
RAED_PYTHON=/opt/anaconda3/envs/raed-agritrust-migration/bin/python \
  bash scripts/start_data_dashboard.sh --port 8767
```
- 以受管后台任务启动（task `Uj2IyF`），首次以 `nohup ... &` 启动的尝试未存活，改用受管方式后正常。
- 监听确认：`127.0.0.1:8767 (LISTEN)`，PID 4604，进程 `raed_agritrust.dashboard`。
- `/api/info`：`{"app":"raed-data-dashboard","run_id":"rebuild-20261020-01-full","root":"/Users/wangchunbo/Code/RAED-AgriTrust-SLM"}`。
- 首页标题：`AgriTrust · 农业数据观测台`。
- 已通过预览面板打开 `http://127.0.0.1:8767/` 呈现给用户。

### 2. 前端页面与资源可访问性（全部实测 HTTP 200）
页面：`/` `/library` `/quality-data` `/training-data` `/text-training` `/data-foundation` `/r1-qualification` `/expert-review` `/qualification`（9/9）。
资源：`/app.js` `/style.css` `/charts.mjs` `/vendor/echarts.min.js`（4/4）。

### 3. 关键数据接口实测返回（真实行数，非候选冒充）
- `/api/acquisition`：`acquisition-dashboard-v1`，含 `global-wikimedia-20261024-01` 等运行，`transferred_bytes=25,516,875,244`。
- `/api/training-data`：`accepted_knowledge=97`，`accepted_source_units=77`，`additional_training_groups=42`。
- `/api/library`：`en=11361`、`zh=47`，`documents=364`，`excluded=854`，`formal_R1=0`、`human_review_performed=false`。
- `/api/r1-auto-qualification`：`run_id=r1-auto-qualification-20261105-02`，`scanned=802956`，`qualified_by_task_spec=682513`，`excluded=120443`，`gap=317487`。
- `/api/data-foundation`：`by_purpose_yes.download=777080`、`by_purpose_yes.index=701158`，`train.accepted_auto=699072`。
- 说明：这些是不同用途的独立视图，不相加计 R1/R3；正式放行与专家审核仍为 0。

### 4. 数据主线探测
- R2 第 27 波补证状态：`completed=24/129`，`status=retry_wait`。
- 以同一 run ID、冻结输入续跑一次作为额度探测：新回执 `f15488a3…/423aff2a…-review.receipt.json` 于 2026-12-09 15:03（UTC 07:03）返回 `status=failed`，错误为 `turn.failed` / “You've hit your usage limit … try again at Dec 10th, 2026 5:11 PM”。
- 今日无成功回执；此前认定的“1 个成功”经逐条核对为 failed-attempts 中的失败回执，已纠正。
- 停止空转重试进程（task `gC2Rgg`），`r2_worker_lock_live=False`，无孤儿锁。
- 结论：模型额度未恢复，重置时间 2026-12-10 17:11 UTC；R1 语义审核、R2 补证、R3 返修等模型支路本轮无法推进。

### 5. 磁盘清理空间排查（结论：无安全可删项）
- `>1 GiB` 文件均有来源/绑定：
  - `data/quarantine/worldbank/…/observations.jsonl` 58 GiB：consumption.json 以 `observations_sha256` 绑定，不可删。
  - `data/interim/global-worldbank-agriculture-archive-20261027-01/_observations.sqlite.gz` 4 GiB：被 `data/manifests/global-worldbank-workdb-storage-20261028-01/storage.json` 绑定，schema `lossless-terminal-workdb-storage-v1`、`status=working_database_losslessly_archived`，内含 `SQLite format 3`；是有损即不可恢复的正式归档（已由此前无损压缩释放 68 GiB），`restore_method` 要求保留 gzip 归档，不可删。
  - 其余大文件（AGRIS/FAOSTAT state.sqlite、canonical_records.jsonl、专家送审包、R1 资格语料、evidence-review 语料、各 knowledge_corpus）均为冻结/绑定产物。
- 上一轮已实测：对 223 个逐字节校验的冻结语料做 `ditto --hfsCompression` 节省 0 字节；本轮不再重复无效压缩。
- 磁盘路径无法安全释放，PMC 第 28 波维持冻结。

## 变更清单
- 无代码/配置/数据文件修改。
- 新增本会话记录与不可变 manifest。
- 新增前端运行日志：`data/interim/data-preparation-pipeline-20261118-03/_dashboard-8767.log`（启动器输出）、`_r2-later-pmc-review-resume2.log`（额度探测，空）。
- 启动了一个持续运行的本机只读前端服务（8767，受管后台任务 `Uj2IyF`）。

## 验证
- 前端 9 页面 + 4 资源 HTTP 200；核心 API 返回真实快照数据。
- 预览面板已打开 `http://127.0.0.1:8767/`。
- R2 额度探测回执逐条核对，无孤儿锁。
- 磁盘候选逐项核对绑定，无安全删除项。
- 后续执行不可变归档与 `verify-all`（结果见本会话 manifest）。

## 限制与后续
- 额度重置（2026-12-10 17:11 UTC）后：续跑 R2 第 27 波补证（24→129），处理 29 条 R3 接地返修队列，R1 语义审核与 AGRIS 审核。
- 磁盘恢复至 80 GiB 保护线以上后：PMC 第 28 波方能继续。
- 正式 R1–R4 放行、Hit@5、接地率仍未测；未宣称达标。
