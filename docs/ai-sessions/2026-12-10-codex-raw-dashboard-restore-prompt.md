# 2026-12-10 原始数据看板恢复提示词

- Session ID：`2026-12-10-codex-raw-dashboard-restore-prompt`
- 基线提交：`f4db5a0683a74a78aade553df0aacde90978b6db`
- 本记录为当轮可见请求和执行结果的整理，无客户端完整导出。

## 用户可见需求

用户原话：

> 仔细查看现在的项目情况 我现在要求如下：1.阅读整个项目知道项目的目的以及目标 2.目前已有一个基础的看班功能能够展示目前的数据情况 我现在的要求是别人clone仓库后 可以下载各个数据来源的原始数据先不需要进行加工清晰只需要在开题答辩的的时候使用我们的看板展示能够获取一些数据即可 要求clone仓库后打开看板 选择数据源使用我们的脚本进行下载以及各个数据图原始数据等等等的展示。通读项目给出一个完整提示词完成这个任务 要求我们删除本地原始数据后 可以在浏览器中点击下载数据将目前的原数据删除后可以全部还原 其他人clone仓库后能达到和我一模一样的水平

当轮交付为执行提示词。提示词定义真实开题答辩演示与全量逐文件复现的两个验收结果。用当前原始库存作为待定性、待冻结的基线，完整恢复以相对路径、字节数、SHA-256 和看板统计为准。隔离环境承担恢复演练，保护主仓库原件。

## 核对与结果

- 阅读协作政策、原始课题 P067–P082、需求与架构、现有下载与答辩文档、历史来源盘点和就绪报告、数据整改提示词、12 月 7 日稳定交接和 12 月 10 日 HSE 恢复证据。确认课题主线为农业可信咨询小模型，正式 R1–R4 未完成，正式 Hit@5 与接地率未测，学生训练及单卡推理未证明。当前状态与历史工程计数分别引用。
- `git status --porcelain=v1` 显示已有 1,168 项 `data/` 跟踪文件删除及 71 项未跟踪文档目录状态。确认 `origin` 配置为项目规定的私有 SSH 地址。未恢复、暂存或移除用户现存变更，也未读取或提交凭证。
- 使用项目 Python 3.13.9 通过 `os.walk` 和文件元数据只读盘点 `data/raw/`。排除 `.part` 后有 164,458 个普通文件、98,428,037,574 字节，另有 564 个 `.part`，不做全量哈希或资产资格判定。
- 核对 `dashboard/__main__.py`、`raw_only.py`、`pipeline_download.py`、`acquisition.py`、下载 CLI、Anaconda 启动脚本及登记工具。Python 3.9.6 超出项目支持范围，直接探针因缺少 `hashlib.file_digest` 报错，已用项目解释器重新执行。通过 `catalog()`、`build_plan()`、`verify_plan()` 离线复核了 184 个计划对象，前两批各有 76/47 个因用 `max_bytes` 作为固定尺寸而失败，第三批 49 个通过，`product-32113` 仅有 `.part`。本轮未向上游发请求，原料未删改。上游漂移引用历史报告 `docs/data/pipeline-download-roundtrip-verification.zh-CN.md`。
- 执行 `git clone --local --no-hardlinks --depth 1 "file://$PWD" data/interim/raw-dashboard-prompt-20261210/_clean-clone`，Git 提示 file URL 下忽略 `--local`，本地浅克隆成功。启动前该副本无 `data/raw`，用 `bash scripts/start_frontend_anaconda.sh --defense --foreground --port 0 --no-open` 启动本地隔离服务，访问 `/`、`/defense`、`/api/info`、`/api/raw/files?limit=1`、`/api/pipeline-download/sources` 均 200。原始文件数为 0，列表为空，来源对象数 84/50/50。测试使用本地提交和本机现有 Conda 环境，通过 HTTP 核对，未测试真实浏览器点击或新的远程克隆。
- `bash -n scripts/start_frontend_anaconda.sh` 通过。`PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest tests.test_raw_only tests.test_pipeline_download tests.test_global_acquisition -q` 通过 32 项。本轮未运行全量单元测试。
- 无外部网页查询或数据外发。临时检出及采集计划均位于忽略的 `data/interim/`，主仓库根目录未新增条目。

## 交付与限制

新增 `prompts/RAW_DATA_DASHBOARD_RESTORE.zh-CN.md`。包括现有入口、全库存逐源映射、明确版本及权限、浏览器样例/来源/全量下载、原件预览、实时图表、实际恢复对账及不可恢复缺口记录。看板代码与实际下载能力未改动，尚未证明本机所有原始数据可恢复。按本记录和提示词生成不可覆盖的会话快照，再执行仓库证据校验和定向 Git 存储。
