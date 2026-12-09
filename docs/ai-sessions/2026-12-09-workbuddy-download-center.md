# 2026-12-09 WorkBuddy：数据下载中心与 Anaconda 启动脚本

## 用户可见请求（原话）
“请基于当前项目整理所有现有改动，编写一份清晰的提交与推送指令脚本，并补全可运行的前端启动脚本。脚本需要求在已安装 Anaconda 的环境中执行，执行后能够启动并显示当前前端界面。前端页面应展示当前可下载的数据集列表，先显示每个数据集的名称、大小和说明，再引导用户下载；支持浏览各个数据集的样例数据，每次展示 10 条；同时支持一键下载全部数据，以及按用户指定的数据集和指定数量下载数据。请完成相应代码和脚本修改，确保流程清晰、可运行。”

## 范围与判定
只做前端下载能力、Anaconda 启动脚本、提交推送脚本与文档，不动数据产物、模型门禁或正式资格。所有下载复用已激活、逐字节绑定校验的冻结视图；不把候选或正式资格为 0 的数据冒充达标。

## 变更清单（代码/文档/脚本，共 14 项）
新增后端：
- `src/raed_agritrust/dashboard/download_center.py`：统一 6 类数据集目录。每类调用现有 fail-closed 视图（Library / ParagraphData / TrainingData / open_qualification / Foundation / Package），目录只报真实字节与真实记录数；视图不可用时仅该数据集降级为 unavailable；样例每页 ≤10；限量下载按行流式，硬上限 200 万行。
- `src/raed_agritrust/dashboard/server.py`：新增静态资源 `/download`、`/download.js`、`/download.css`；新增流式附件响应 `send_download`；新增 API `/api/download-catalog`、`/api/download-sample`、`/api/download-file`、`/api/download-limited`。沿用 loopback/Host/Origin/CSP 与只读约束。

新增前端：
- `static/download.html`：下载中心页面骨架（顶栏、批量条、数据集网格、样例弹窗）。
- `static/download.js`：加载清单、卡片显示名称/大小/说明/用途、样例每页 10 条上下页、单数据集全量下载、指定数量下载、一键下载全部（先汇总再确认）。
- `static/download.css`：沿用观测台变量的页面级样式。
- `static/index.html`：首页顶栏加入“数据下载中心”直达按钮。

新增脚本与文档：
- `scripts/start_frontend_anaconda.sh`：要求 Anaconda，定位 `raed-agritrust-migration` 环境，停止本脚本旧服务，启动只读看板，等待就绪，打开浏览器。参数 `--port/--no-open/--foreground/--stop`。
- `scripts/commit_and_push.sh`：安全提交推送；只纳入代码/文档/脚本/会话证据，排除 data/ 全部数据产物与 docs/research/full-unification 规范化产物；做根目录白名单、暂存区 data/ 路径、超大文件、凭证模式检查；支持 `--dry-run/--no-push`。
- `docs/data/download-center.zh-CN.md`：使用、复现、验证与安全边界说明。
- `tests/test_download_center.py`：5 项契约测试。

另含先前会话遗留、本次一并提交的代码：`scripts/run_continuous_data_preparation.py`（controller 改动）、`scripts/build_r3_grounding_repair_queue.py`、`scripts/run_r3_grounding_spotcheck.py`、`tests/test_r3_grounding_spotcheck.py`（此前 R3 诊断/返修队列，已随上次 1,101 项测试通过）。

## 关键实测结果

### 六类可下载数据集（清单来自 API 实测，用途不相加）
| id | 记录数 | 字节 | 文件 |
|---|---:|---:|---|
| library | 11,408 | 82,370,942 | records.jsonl |
| text_training | 129,397 | 338,887,097 | cpt-train.jsonl |
| evidence_qa | 97 | 227,301 | messages-train.jsonl |
| r1_qualification | 682,513 | 3,847,449,094 | qualified-corpus.jsonl |
| data_foundation | 802,956 | 1,278,853,153 | purpose-qualification.jsonl |
| expert_review | 1,011,524 | 8,398,237,849 | review-items.jsonl |

注：正文训练以实际导出 129,397 段为准（旧文档 129,548 为历史口径，本页不沿用未核验旧值）。R1 资格样例经 `state=qualified` 过滤，total=682,513，与清单一致。

### 端到端验证（重启前端后实测）
- 页面与资源：`/download`、`/download.js`、`/download.css` 均 HTTP 200。
- 清单：`/api/download-catalog` 返回 6 项、page_size=10。
- 样例：`/api/download-sample?dataset=evidence_qa&after=0&limit=10` → total=97，10 行，next_cursor=10。
- 限量下载：`/api/download-limited?dataset=evidence_qa&limit=5` → HTTP 200，`Content-Disposition: attachment; filename="messages-train.jsonl"`，5 行。
- 全量下载：`/api/download-file?dataset=evidence_qa` → 97 行；下载字节 227,301 与冻结导出 SHA-256 完全一致（byte_exact=True）。
- 边界拒绝：`limit=0` 返回“数量须在 1–2,000,000 之间”；样例 limit=99 返回参数错误。
- 前端静态检查：`download.js` 通过 Node `--check`；`download.html` 关键标签开闭平衡。
- 完整测试：`python -m unittest discover -s tests` → **Ran 1106 tests, OK**（新增 5 项）。

### 启动脚本
- `bash scripts/start_frontend_anaconda.sh --no-open` 实测：检测 conda 26.5.3、环境 Python 3.13.9，启动后端口 8767 就绪，输出 URL。
- 会话环境会清理 nohup 后台进程，因此功能验证改用受管后台任务启动同一命令；脚本本身在用户真实终端按标准 nohup 运行方式有效。

### 提交脚本 dry-run
`bash scripts/commit_and_push.sh -m "test" --dry-run` 预览 13 项代码/文档（当时尚未写会话记录），正确排除 data/ 与规范化数据产物；根目录白名单通过。

## 变更清单（数据）
无：未改动任何 data/ 数据产物、manifest、SQLite 或模型回执。

## 验证命令与日志
- 单元测试：`_tests-download-center-20261209.log`（1106 OK）。
- 前端日志：`data/interim/data-preparation-pipeline-20261118-03/_frontend-8767.log`。
- 下载字节核对：临时文件 `/tmp/dc-full.jsonl` 与冻结导出 SHA-256 一致（临时文件不在仓库内）。

## 限制与说明
- 前端服务仅本机 `127.0.0.1`，只读；下载不授权训练/蒸馏/外发，用途边界见各卡片与文档。
- 一键下载全部会连续触发多个大文件（合计约 14.5 GB），脚本先汇总并确认。
- 正式 R1–R4 仍为 0；正式 Hit@5 与接地率仍未测。本次未推进模型支路（Codex 额度重置时间 2026-12-10 17:11 UTC）。
