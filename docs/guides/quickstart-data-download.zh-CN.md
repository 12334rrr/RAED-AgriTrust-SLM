# 快速上手：启动仓库并从原始源下载数据

这份文档面向第一次接手本仓库的人。照下面四步做即可在本机打开看板、启动采集流水线下载原始资产，并查看进度、保存位置和校验状态。

> **先说边界**：首次克隆仓库后看板没有数据是正常状态。真实数据默认只在本机 `data/` 下。页面中的“下载数据”会调用项目自己的采集脚本，从已登记的公开原始来源流式下载到 `data/raw/`，不是从看板数据库导出。下载完成也不等于 R1–R4 正式达标；当前正式合格数仍为 0。

## 一、最快启动（推荐）

前置条件：已安装 Anaconda/Miniconda。环境不存在时先执行一次：

```bash
conda env create -f infra/environments/macos-reproduction-minimal.yml
```

之后每次使用：

```bash
cd /path/to/RAED-AgriTrust-SLM
bash scripts/start_frontend_anaconda.sh --download
```

脚本会定位 `raed-agritrust-migration` 环境、停止本脚本在 8767 端口启动的旧服务、启动只读看板，并直接打开原始数据采集页。服务只监听 `127.0.0.1`，不会上传数据。

手动访问：<http://127.0.0.1:8767/download>

## 二、看板首次无数据时怎么上手

首页顶部会出现“首次运行引导”，按四步操作：

1. 进入“原始数据采集下载”页，选择已登记来源；
2. 点击“流水线下载”，在任务卡片查看保存位置、大小、进度和速度；
3. 回到命令行按 `docs/data/continuous-preparation-pipeline.zh-CN.md` 处理 `data/raw/` 原件；
4. 刷新看板，再查看资料库、资格、逐用途交付和验收页。

看板只展示已完成的本机视图；它不会代替整理脚本，也不会把下载量写成合格量。

## 三、页面下载：每张卡片做什么

原始来源卡片先显示名称、预计大小、对象数和说明，再提供下载操作：

| 想做什么 | 在页面上怎么做 |
|---|---|
| 下载该来源全部原始对象 | 对象 ID 输入框留空，点“流水线下载” |
| 只下载一个原始对象 | 从输入框列表选择或填写 `object_id`，点“流水线下载” |
| 一次启动全部来源 | 点顶部“下载全部原始来源”并确认 |
| 查看保存路径 | 在任务卡片的“目标路径”区域查看绝对路径和相对路径 |
| 中断后继续 | 对已取消/失败任务点“重试 / 续传”，`.part` 分片会被复用 |
| 看脚本输出 | 展开任务卡片中的“采集脚本输出” |

任务状态包括：启动中、下载中、完成、失败、取消中、已取消。进行中的任务每秒刷新一次，显示已传输字节、预计总字节、百分比和当前速度。

保存位置不是看板数据库，而是看板生成的 replay 路径 `data/raw/pipeline-download/<来源>/<对象>.<后缀>`；原计划路径保留在 `dashboard_original_path` 字段中，避免克隆副本与旧冻结 mtime 冲突。采集脚本会做 HTTPS 主机白名单、字节预算、格式/哈希/大小校验，并把通过校验的原始资产登记到 dashboard 原始数据视图。

## 四、命令行直接下载

不打开浏览器也可以直接调用同一个采集脚本：

```bash
# 列出所有已登记来源
PYTHONPATH=src python scripts/download_pipeline_source.py --list

# 预览计划（不发网络请求）
PYTHONPATH=src python scripts/download_pipeline_source.py \
  --source hse-authorisation-notices-20261104-01 --dry-run

# 下载全部对象
PYTHONPATH=src python scripts/download_pipeline_source.py \
  --source hse-authorisation-notices-20261104-01

# 只下载一个对象
PYTHONPATH=src python scripts/download_pipeline_source.py \
  --source hse-authorisation-notices-20261104-01 \
  --object notice-25800-20142948
```

脚本只接受 `configs/acquisition/` 中已提交的计划 ID 和对象 ID，不接受用户传入 URL 或路径。底层执行的是 `scripts/run_public_acquisition.py --plan ... --root ...`。

## 五、接口说明（本机 GET/POST）

```bash
# 查看可下载来源
curl -fsS 'http://127.0.0.1:8767/api/pipeline-download/sources'

# 启动下载
curl -fsS -X POST 'http://127.0.0.1:8767/api/pipeline-download/start' \
  -H 'Content-Type: application/json' \
  -d '{"source_id":"hse-authorisation-notices-20261104-01","object_id":null}'

# 查询单个任务状态和进度
curl -fsS 'http://127.0.0.1:8767/api/pipeline-download/status?job=<任务ID>'

# 查询全部任务
curl -fsS 'http://127.0.0.1:8767/api/pipeline-download/jobs'

# 取消与重试
curl -fsS -X POST 'http://127.0.0.1:8767/api/pipeline-download/cancel' \
  -H 'Content-Type: application/json' -d '{"job_id":"<任务ID>"}'
curl -fsS -X POST 'http://127.0.0.1:8767/api/pipeline-download/retry' \
  -H 'Content-Type: application/json' -d '{"job_id":"<任务ID>"}'
```

接口只接受本机 Host/Origin。看板重启后内存中的任务状态会清空，但已写入的 `data/raw` 文件和 `.part` 分片仍在，重新下载同一对象可继续。

## 六、已发布样例（只读浏览，不是数据源下载）

页面底部保留六类冻结发布视图的样例浏览，每页 10 条：`library`、`text_training`、`evidence_qa`、`r1_qualification`、`data_foundation`、`expert_review`。这些样例用于理解当前已发布内容，不提供数据库导出；“下载数据”按钮不会被用来触发这类导出。

## 七、启动脚本怎么选

| 命令 | 适用场景 |
|---|---|
| `bash scripts/start_frontend_anaconda.sh --download` | **新用户首选**；启动后直接打开采集下载页 |
| `bash scripts/start_frontend_anaconda.sh` | 启动后打开看板首页，再点顶栏入口 |
| `bash scripts/start_frontend_anaconda.sh --port 8790 --no-open` | 端口冲突或不需要自动打开浏览器 |
| `bash scripts/start_frontend_anaconda.sh --foreground` | 前台运行，Ctrl+C 停止 |
| `bash scripts/start_frontend_anaconda.sh --stop` | 只停止本脚本启动的 8767 服务 |

常见问题：

- **提示找不到 conda 环境**：先创建环境，不要用系统 Python 绕过检查。
- **端口被占用**：用 `--port 8790`，或先 `--stop`；占用方不是本项目时脚本不会误杀。
- **采集任务失败**：展开任务日志看具体原因；常见为源站不可达、字节预算、磁盘预留或哈希不匹配，不要绕过校验。
- **取消后想继续**：点“重试 / 续传”，不要手工删除 `.part`。
- **看板仍无数据**：下载只是第一步，必须继续运行整理流水线并发布冻结视图。

## 八、仓库文件地图

| 路径 | 这是什么 / 什么时候看 |
|---|---|
| `README.md` | 项目总入口；顶部有本指南链接和状态摘要 |
| `AGENTS.md`、`.claude/CLAUDE.md` | AI/人工协作规则；改代码或数据前必读 |
| `docs/README.md` | 文档中心 |
| `docs/guides/quickstart-data-download.zh-CN.md` | 本指南 |
| `docs/data/download-center.zh-CN.md` | 采集下载接口、字段与安全边界 |
| `docs/data/continuous-preparation-pipeline.zh-CN.md` | 下载后如何继续整理 |
| `src/raed_agritrust/dashboard/pipeline_download.py` | 采集计划目录、任务状态、进度与取消/重试桥接 |
| `src/raed_agritrust/dashboard/static/download.*` | 原始数据采集页与样例浏览页 |
| `src/raed_agritrust/acquisition.py` | 公开采集队列：流式下载、续传、校验、登记 |
| `scripts/run_public_acquisition.py` | 采集队列执行入口 |
| `scripts/download_pipeline_source.py` | 命令行采集下载入口 |
| `scripts/start_frontend_anaconda.sh` | Anaconda 一键启动脚本 |
| `scripts/commit_and_push.sh` | 安全提交/推送；默认排除 `data/` 数据产物 |
| `configs/acquisition/` | 已登记的公开来源采集计划 |
| `data/raw/` | 原始资产保存位置；本机保留，不随 Git 分发 |
| `tests/test_pipeline_download.py` | 采集下载契约测试 |

## 九、验证是否装好

```bash
cd /path/to/RAED-AgriTrust-SLM

bash -n scripts/start_frontend_anaconda.sh
PYTHONPATH=src python -m unittest tests.test_pipeline_download -v
PYTHONPATH=src python -m unittest tests.test_download_center -v
PYTHONPATH=src python -m raed_agritrust.cli verify-all --root .
```

页面能打开、来源清单非空、启动一个下载任务后能看到路径/大小/进度/速度，并能取消或重试，即认为采集下载链路可用。
