# 原始数据采集下载中心

本机原始数据观测台的采集下载区：<http://127.0.0.1:8767/#download>。首页滚动到“从原始 HTTPS 源下载”即可进入。开题答辩总览页：<http://127.0.0.1:8767/defense>（用 `scripts/start_frontend_anaconda.sh --defense` 直接打开）。

第一次使用请先看[快速上手与仓库文件地图](../guides/quickstart-data-download.zh-CN.md)；本文保留完整接口和安全边界。

## 启动（要求已安装 Anaconda）

```bash
bash scripts/start_frontend_anaconda.sh --download
bash scripts/start_frontend_anaconda.sh --port 8790 --no-open
bash scripts/start_frontend_anaconda.sh --foreground
bash scripts/start_frontend_anaconda.sh --stop
```

脚本检测 conda 环境 `raed-agritrust-migration`、停止本脚本在该端口启动的旧服务、启动看板、等待端口就绪并打开浏览器。默认端口 `8767`，只监听 `127.0.0.1`。

## 核心语义：下载数据 = 调用采集流水线

页面上的“流水线下载”不会从看板数据库导出数据。它会：

1. 从 `configs/acquisition/*.json` 中读取已提交、零费用、允许下载的公开来源计划；
2. 在 `data/interim/pipeline-download-ui/plans/` 生成确定性队列计划；
3. 启动 `scripts/run_public_acquisition.py`；
4. 由 `raed_agritrust.acquisition.Queue` 从原始 HTTPS 来源流式写入 replay 路径 `data/raw/pipeline-download/<来源>/<对象>.<后缀>`（原计划路径保留在 `dashboard_original_path`）；
5. 支持 `.part` 断点续传、字节预算、哈希/大小/格式校验，并把通过校验的原件登记到原始数据视图；
6. 将保存路径、大小、进度、速度、日志、取消与重试状态返回给页面。

用户在页面上只能选择来源 ID 和对象 ID，不能传入 URL、本地路径或任意命令。

## 页面功能

1. **先看来源，再下载**：每张原始来源卡片显示名称、预计大小、对象数、说明、来源配置和对象 ID。
2. **全部或单个对象**：对象 ID 留空则下载整批；填写 `object_id` 则只下载该原件。
3. **任务状态**：启动后显示保存路径、目标大小、已传输字节、百分比、速度、耗时、任务 ID。
4. **取消与续传**：进行中的任务可取消；失败或取消后可“重试 / 续传”，复用 `.part` 分片。
5. **脚本输出**：任务卡片可展开采集脚本最近输出，便于判断源站错误、预算或校验失败原因。
6. **原始文件浏览**：页面提供来源分布、路径筛选、分页和文本原文预览，所有内容只读来自 `data/raw`。

## 可下载来源（以页面实时清单为准）

来源清单来自 `configs/acquisition/*.json` 中 `schema_version=public-acquisition-queue-v1`、`spend_cap=0` 且对象 `rights.download=yes` 的计划。仓库当前包含 HSE 公开授权公告、HSE 专业用途登记原页等批次；真实对象数、字节数和对象 ID 以 `/api/pipeline-download/sources` 返回为准。

下载只表示取得原始资产。用途、时效、安全、专家金标准仍需按项目规则复核；正式 R1–R4 验收不会因下载完成而自动放行。

## 接口

| 方法 | 路径 | 用途 |
|---|---|---|
| GET | `/api/pipeline-download/sources` | 来源清单、预计大小、对象 ID、保存根说明 |
| POST | `/api/pipeline-download/start` | 启动任务，body: `{"source_id":"...","object_id":null}` |
| GET | `/api/pipeline-download/status?job=<id>` | 查询单任务：状态、路径、大小、进度、速度、日志 |
| GET | `/api/pipeline-download/jobs` | 查询全部内存任务 |
| POST | `/api/pipeline-download/cancel` | body: `{"job_id":"..."}` |
| POST | `/api/pipeline-download/retry` | body: `{"job_id":"..."}` |

原始数据观测台不再暴露 `/api/summary`、`/api/download-catalog`、`/api/download-sample`、`/api/download-file` 等加工数据接口；“下载数据”只指向采集流水线，原始文件通过 `/api/raw/*` 只读浏览。

## 安全边界

- 服务只监听 `127.0.0.1`，校验 Host 与 Origin，CSP 限制脚本/样式来源。
- 除采集流水线 POST 外，其余 POST 仍拒绝；下载请求只能传来源 ID/对象 ID，不能传 URL、路径或命令。
- 采集计划必须已提交在仓库中，且满足 schema、零费用和下载许可字段；对象 ID 必须在计划内。
- 采集目标必须位于 `data/raw/pipeline-download/...`；原计划路径只作为溯源字段保留。HTTPS 主机白名单、重定向复核、字节预算、格式/哈希/大小校验均由采集队列执行。
- 看板重启后内存任务状态清空，但 `data/raw` 文件和 `.part` 分片保留；重新提交同一对象可续传。
- 访问日志不记录数据集正文或查询/记录 ID。

## 命令行入口

```bash
PYTHONPATH=src python scripts/download_pipeline_source.py --list
PYTHONPATH=src python scripts/download_pipeline_source.py --source hse-authorisation-notices-20261104-01 --dry-run
PYTHONPATH=src python scripts/download_pipeline_source.py --source hse-authorisation-notices-20261104-01 --object notice-25800-20142948
PYTHONPATH=src python scripts/download_pipeline_source.py \
  --source hse-authorisation-notices-20261104-01 \
  --object notice-25800-20142948 --verify-only --report /tmp/raed-verify.json
```

真实下载后脚本自动校验每个目标文件的字节数、SHA-256 和格式；任一对象失败即返回非零退出码。`--verify-only` 不发网络请求，只复核当前落盘原件。

## 复现与验证

- 采集下载契约：`PYTHONPATH=src python -m unittest tests.test_pipeline_download -v`
- 落盘校验：`PYTHONPATH=src python scripts/download_pipeline_source.py --source <来源> --verify-only`
- 来源清单：`curl -H 'Host: 127.0.0.1:8767' http://127.0.0.1:8767/api/pipeline-download/sources`
- 任务清单：`curl -H 'Host: 127.0.0.1:8767' http://127.0.0.1:8767/api/pipeline-download/jobs`
- 原始文件清单：`curl -H 'Host: 127.0.0.1:8767' http://127.0.0.1:8767/api/raw/files?limit=10`
- 后端模块：`src/raed_agritrust/dashboard/pipeline_download.py`
- 采集队列：`src/raed_agritrust/acquisition.py`、`scripts/run_public_acquisition.py`
- 前端：`src/raed_agritrust/dashboard/raw_only.py`
- 启动脚本：`scripts/start_frontend_anaconda.sh`
