# 会话证据：看板点击下载改为调用采集流水线从原始源流式下载

- session ID：`2026-12-09-workbuddy-pipeline-source-download`
- 基线 HEAD：`fbe96c5`（本地已验证与 `origin/main` 一致）
- 工作副本：从本地已同步仓库克隆到 `RAED-AgriTrust-SLM-source-download-3`，`origin` 指向私有 SSH 远端 `git@github.com:12334rrr/RAED-AgriTrust-SLM.git`
- 环境：`/opt/anaconda3/envs/raed-agritrust-migration`，Python 3.13；`PYTHONPATH=src`

## 1. 用户请求（可见输入）

用户原话（本轮最终版）：

> 请克隆代码仓库并先核对现有采集脚本与前端下载链路。需求是：看板首次打开无数据属正常状态，需要在界面中引导用户使用整个系统；用户点击"下载数据"时，必须调用项目自身的采集流水线脚本，从原始数据源直接流式下载，不能从看板数据库导出。请按该方向修改代码，并完善常见下载体验：显示保存位置或下载路径、文件大小、进度、速度，支持断点续传、取消/重试、错误提示及必要的状态反馈。完成后进行验证，确认下载链路可用，并将变更同步到仓库。

关键澄清过程：用户先说明“数据不是通过数据库下载，而是用我们的流水线从原数据源下载”，随后取消“脚本点击”表述，明确为“不是脚本点击下载数据，使用我们的脚本直接下载下来”。据此确定方向：页面点击下载动作必须触发项目自身采集脚本，从原始 HTTPS 源流式下载落盘，不得从看板 SQLite/冻结视图导出。

## 2. 核对结论（决策依据）

- 项目已有可复用链路：`scripts/run_public_acquisition.py` + `configs/acquisition/*.json` 公开采集队列。它已实现 HTTPS 主机白名单、重定向复核、字节预算、格式/哈希/大小校验、`.part` 分片写入，并把通过校验的原始资产登记到 dashboard 原始数据视图。
- `raed_agritrust.acquisition.Queue` 是唯一允许的网络出口；现有 `download_center.py` 只是冻结发布视图导出，保留用于样例浏览，不承担“下载原始数据”。
- 决策：新增一层受控的 UI→采集桥接，把登记的采集计划复制为 UI replay 计划，通过 `download_pipeline_source.py` 调用真实采集队列；写盘路径落在 `data/raw/pipeline-download/...`，避免与冻结 manifest 中旧路径/mtime 冲突。

## 3. 实现变更

新增：

- `src/raed_agritrust/dashboard/pipeline_download.py`：来源清单、计划复制（replay）、后台任务管理器（进度/速度/状态/日志解析/取消/重试）、目标文件状态与校验。任务状态按采集队列报告判定，不只看进程退出码。
- `scripts/download_pipeline_source.py`：命令行入口，固定 `--source` / `--object`，只允许已登记来源与白名单对象，调用 `run_public_acquisition.py`，不开放任意命令执行。
- `tests/test_pipeline_download.py`：5 项契约测试（来源白名单、计划复制路径、非法对象拒绝、任务边界、replay run_id）。

修改：

- `src/raed_agritrust/dashboard/server.py`：新增
  - `GET  /api/pipeline-download/sources`、`/status`、`/jobs`
  - `POST /api/pipeline-download/start`、`/cancel`、`/retry`
  - 保留冻结样例 `download-catalog` / `download-sample` / `download-file` / `download-limited`
  - 继续强制 Host/Origin loopback 校验；写操作只走采集桥接。
- 前端 `download.html` / `download.js` / `download.css`：来源卡片、对象选择、保存路径/目标大小/已传输字节/百分比/速度/耗时、任务日志、取消、重试（复用 `.part` 续传）、错误提示；样例浏览每页 10 条保留在页尾，明确标注“非原始数据下载”。
- `index.html` / `app.js` / `style.css`：新增 `#onboarding` 首次使用引导，明确“看板首次打开无数据是正常状态”，引导进入下载中心并说明原始数据来自采集脚本而非看板数据库。
- 文档 `README.md`、`docs/README.md`、`docs/guides/quickstart-data-download.zh-CN.md`、`docs/guides/project-reference.md`、`docs/data/download-center.zh-CN.md`：改写为“流水线下载原始数据”口径，含保存路径与命令行方式。

## 4. 执行命令与验证结果

静态检查（全部通过）：

```
python -m py_compile src/raed_agritrust/dashboard/pipeline_download.py \
  src/raed_agritrust/dashboard/server.py scripts/download_pipeline_source.py
bash -n scripts/start_frontend_anaconda.sh
node --check src/raed_agritrust/dashboard/static/download.js
node --check src/raed_agritrust/dashboard/static/app.js
git diff --check
```

契约测试：

- `tests/test_pipeline_download.py`：5/5 OK。
- `tests/test_download_center.py`：在克隆副本中因缺少 `data/` 数据产物（如 `data/processed/.../manifest.json`）报 14 errors，与代码无关；该测试在含数据的原始仓库此前已通过。数据产物按项目规则不进入 Git，故克隆副本无法运行该组。

真实流式下载验证（关键证据）：在克隆副本（其 `data/raw/` 为空）执行

```
python scripts/download_pipeline_source.py \
  --source hse-authorisation-products-20261104-02 --object product-30590
```

- 从源站真实流式下载 `product-30590.html`，落盘 `data/raw/pipeline-download/hse-authorisation-products-20261104-02/product-30590.html`
- 12,315 bytes，SHA-256 `59ad4b2973540053b64e4d502d922540fd5b796772937f06ac0111b56b6f61c0`
- 校验通过后登记到 `data/manifests/dashboard-raw-extensions.json`（登记记录曾出现，下载证据有效）
- 首次暴露问题：克隆副本冻结 manifest 中旧路径 mtime 导致登记失败而底层脚本仍返回 0；已修复两点：UI 使用独立 replay 路径避免冻结冲突；任务状态解析采集报告而非只看退出码。

看板接口验证（服务 `--root` 指向含数据的原仓库，`--port 8771`）：

- `/`、`/download`、`/download.js`、`/download.css`、`/api/info`、`/api/pipeline-download/sources`（3 个来源）、`/api/pipeline-download/jobs`（0 个任务）均 HTTP 200。
- `/api/download-catalog` 加长超时后 HTTP 200，6 个数据集，`page_size=10`。（默认 15s 超时因扫描大目录偏慢，非错误。）
- 验证完成后已停止 8771 服务，端口释放。

数据产物处理：验证登记的 `data/manifests/dashboard-raw-extensions.json` 改动已还原到 HEAD；`data/` 目录无残留差异。按项目规则 `data/` 不提交。

## 5. 边界与待办

- 原始数据下载只覆盖 `configs/acquisition/*.json` 已登记来源；新增源需先补采集配置与白名单，不可任意 URL 下载。
- 正式 R1–R4 数据验收、学生训练、课题验收仍未完成；本轮不改变任何资格与门禁。
- 服务仅监听 `127.0.0.1`，不对外暴露，不上传数据。

## 6. 变更提交

提交信息与哈希见本 session manifest 与 `git log`。提交范围由 `scripts/commit_and_push.sh` 白名单控制：仅 `src scripts tests configs prompts docs README.md AGENTS.md pyproject.toml`，排除 `data/` 与 `docs/research/full-unification/*`。
