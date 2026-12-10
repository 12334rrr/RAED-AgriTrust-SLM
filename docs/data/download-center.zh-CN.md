# 原始数据采集下载中心

`bash scripts/start_frontend_anaconda.sh --download` 打开下载区，`--defense` 打开答辩总览。环境配置和演示顺序见[快速上手](../guides/quickstart-data-download.zh-CN.md)。

默认站点为 [http://127.0.0.1:8767/](http://127.0.0.1:8767/)。[下载区](http://127.0.0.1:8767/#download)从登记源站下载校验原件，写入浏览者本机的项目目录。[加工数据下载](http://127.0.0.1:8767/download)浏览与导出本机已有、通过既有发布校验的加工数据。具备对应展示权限的原件详情可在页面上另存预览。

## 目录和执行方式

浏览器和 `scripts/download_pipeline_source.py` 都从 `configs/acquisition/dashboard-raw-sources.json` 选择登记对象。来源注册表指向已审核的零费用计划。执行入口为 `scripts/run_public_acquisition.py`，由既有采集队列流式获取原件。历史目标和 replay 目标各自沿用冻结相对路径。每个计划对象的 `expected_bytes` 是固定长度，`max_bytes` 是流式读取上限；期望 SHA-256 与实测值分别保留。

浏览器仅提交来源 ID 与可选对象 ID。全部恢复计划按冻结覆盖表去重路径，优先校验已有目标。任务重复提交复用活动任务，同一路径的采集进程由文件锁协调。校验不通过的固定版本不会发布；校验失败的已有原件移入本机隔离位置。拥有匹配归属和版本校验条件的分片可续传。任务记录与队列保存在 `data/interim`，服务重启后的中断任务可重试。网络访问边界包括 HTTPS 主机白名单、重定向复核、字节计划、磁盘余量和上游限流。

本机恢复记录使用共享冻结登记逻辑，追加到 `data/manifests/dashboard-raw-restorations/`，记录 SHA-256、长度和实际 mtime。`data/manifests/dashboard-raw-extensions.json` 保留历史冻结条目。查看原文需要明确的展示范围和当前本机冻结记录；预览最多显示 64 KiB，使用文本节点呈现。归档及受限对象提供元数据。服务仅监听 loopback，并复核 Host、Origin 与路径范围。

## 本机接口

| 方法 | 路径 | 用途 |
|---|---|---|
| GET | `/api/raw/restore` | 基线、候选、待补文件数量、分来源统计与磁盘余量 |
| GET | `/api/raw/overview` | 当前来源与格式统计 |
| GET | `/api/raw/files?source=…&q=…&offset=0&limit=50` | 文件表、来源过滤与分页 |
| GET | `/api/raw/preview?path=…` | 获准的本机文本，path 相对 `data/raw` |
| GET | `/api/pipeline-download/sources` | 来源、版本、对象与大小 |
| POST | `/api/pipeline-download/start` | JSON `{"source_id":"…","object_id":"…"}`；整批可省略 object_id，全部恢复用 `restore-all` |
| GET | `/api/pipeline-download/status?job=…` | 单任务状态与逐对象结果 |
| GET | `/api/pipeline-download/jobs` | 磁盘任务和当前状态 |
| POST | `/api/pipeline-download/cancel`、`/api/pipeline-download/retry` | JSON `{"job_id":"…"}` |
| POST | `/api/pipeline-download/refresh` | JSON `{}`，重新盘点本机文件 |

`--verify-only` 独立读取磁盘并重新计算 SHA-256，无网络请求。`--report` 可输出机器可读结果。全量恢复状态、逐来源覆盖和现场验证见[2026-12-10 验收记录](raw-recovery-20261210.zh-CN.md)。
