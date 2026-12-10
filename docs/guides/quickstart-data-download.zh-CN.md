# 快速上手：启动仓库并从原始源下载数据

这份文档面向第一次接手本仓库的人。照下面四步做即可在本机打开原始数据观测台、用脚本或页面启动采集流水线下载原始资产，并查看进度、保存位置和校验状态。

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

脚本会定位 `raed-agritrust-migration` 环境、停止本脚本在 8767 端口启动的旧服务、启动原始数据观测台，并直接定位到页面内的采集下载区。服务只监听 `127.0.0.1`，不会上传数据。

手动访问：<http://127.0.0.1:8767/>（采集下载区在页面底部；可直接打开 <http://127.0.0.1:8767/#download>）

## 二、首次使用怎么上手

原始数据观测台只展示 `data/raw`，按四步操作：

1. 打开首页，先看“原始数据来源分布”和“原始文件浏览”；
2. 滚动到“从原始 HTTPS 源下载”，选择已登记来源并点击“下载全部”；
3. 查看任务卡片中的保存路径、大小、进度和速度；也可用命令行脚本下载并自动校验；
4. 下载完成后刷新页面，新文件会出现在原始文件浏览和预览中。

看板只负责原始文件展示与采集入口；它不会代替整理脚本，也不会把下载量写成合格量。

## 三、页面下载：原始数据采集区做什么

“从原始 HTTPS 源下载”区域列出已登记来源 ID、对象数和主机，每行提供“下载全部”：

| 想做什么 | 在页面上怎么做 |
|---|---|
| 下载该来源全部原始对象 | 点击对应来源行的“下载全部” |
| 只下载一个原始对象 | 使用命令行脚本的 `--object` 参数 |
| 查看保存路径与结果 | 任务完成后在“原文预览”区域查看任务报告，包含目标路径和校验结果 |
| 查看原始文件 | 返回“原始文件浏览”，按来源前缀筛选或按路径搜索 |
| 中断后继续 | 用命令行脚本重跑同一对象，`.part` 分片会被复用；页面中可查询任务状态 |

任务状态包括：启动中、下载中、完成、失败、取消中、已取消。页面会轮询任务状态，显示已传输字节、预计总字节、百分比、速度和脚本输出。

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

# 不下载，只校验当前落盘原件，并写出机器可读报告
PYTHONPATH=src python scripts/download_pipeline_source.py \
  --source hse-authorisation-notices-20261104-01 \
  --object notice-25800-20142948 \
  --verify-only --report /tmp/raed-verify.json
```

脚本只接受 `configs/acquisition/` 中已提交的计划 ID 和对象 ID，不接受用户传入 URL 或路径。底层执行的是 `scripts/run_public_acquisition.py --plan ... --root ...`。每次真实下载结束后会立刻校验每个目标文件的字节数、SHA-256 和格式，任一文件不符即以非零退出码结束；`--report` 可保存 JSON 证据。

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

## 六、原始文件只读接口

原始数据观测台不提供加工数据导出，公开这些本机只读接口：

```bash
curl -fsS 'http://127.0.0.1:8767/api/info'
curl -fsS 'http://127.0.0.1:8767/api/raw/overview'
curl -fsS 'http://127.0.0.1:8767/api/raw/files?limit=10'
curl -fsS 'http://127.0.0.1:8767/api/raw/preview?path=<相对路径>'
```

`preview` 仅允许 `data/raw` 内的文本类文件，最大预览 64KB；路径越界会被拒绝。

## 七、启动脚本怎么选

| 命令 | 适用场景 |
|---|---|
| `bash scripts/start_frontend_anaconda.sh --download` | **新用户首选**；启动后定位到原始数据采集区 |
| `bash scripts/start_frontend_anaconda.sh` | 启动后打开原始数据观测台首页 |
| `bash scripts/start_frontend_anaconda.sh --port 8790 --no-open` | 端口冲突或不需要自动打开浏览器 |
| `bash scripts/start_frontend_anaconda.sh --foreground` | 前台运行，Ctrl+C 停止 |
| `bash scripts/start_frontend_anaconda.sh --stop` | 只停止本脚本启动的 8767 服务 |

常见问题：

- **提示找不到 conda 环境**：先创建环境，不要用系统 Python 绕过检查。
- **端口被占用**：用 `--port 8790`，或先 `--stop`；占用方不是本项目时脚本不会误杀。
- **采集任务失败**：展开任务日志看具体原因；常见为源站不可达、字节预算、磁盘预留或哈希不匹配，不要绕过校验。
- **取消后想继续**：点“重试 / 续传”，不要手工删除 `.part`。
- **看板仍无数据**：确认下载任务完成且校验通过；刷新页面后新文件会出现在原始文件浏览中。

## 八、仓库文件地图

| 路径 | 这是什么 / 什么时候看 |
|---|---|
| `README.md` | 项目总入口；顶部有本指南链接和状态摘要 |
| `AGENTS.md`、`.claude/CLAUDE.md` | AI/人工协作规则；改代码或数据前必读 |
| `docs/README.md` | 文档中心 |
| `docs/guides/quickstart-data-download.zh-CN.md` | 本指南 |
| `docs/data/download-center.zh-CN.md` | 采集下载接口、字段与安全边界 |
| `docs/data/continuous-preparation-pipeline.zh-CN.md` | 下载后如何继续整理 |
| `src/raed_agritrust/dashboard/pipeline_download.py` | 采集计划目录、任务状态、进度、取消/重试与落盘校验 |
| `src/raed_agritrust/dashboard/raw_only.py` | 原始数据只读观测台与采集入口页面 |
| `src/raed_agritrust/acquisition.py` | 公开采集队列：流式下载、续传、校验、登记 |
| `scripts/run_public_acquisition.py` | 采集队列执行入口 |
| `scripts/download_pipeline_source.py` | 命令行采集下载与校验入口 |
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
PYTHONPATH=src python -m unittest tests.test_raw_only -v
PYTHONPATH=src python scripts/download_pipeline_source.py --list
PYTHONPATH=src python scripts/download_pipeline_source.py \
  --source hse-authorisation-products-20261104-01 \
  --object product-30590 --verify-only
```

页面能打开、来源清单非空、脚本下载返回码为 0 且报告中每个对象的 `ok=true`，即认为采集下载链路可用。`verify-all` 属于仓库证据校验，需在完整检出环境中单独运行。

## 十、开题答辩演示入口

```bash
bash scripts/start_frontend_anaconda.sh --defense
```

脚本启动后直接打开 <http://127.0.0.1:8767/defense>。该页是静态研究与系统总览，包含：

- R1–R5 任务书目标、历史盘点口径与当前状态（明确“历史盘点 ≠ 正式合格”）；
- 全量统一的规模数据、18 阶段流水线与技术路线；
- 本机实时原始文件数、字节数、顶层来源数和可下载对象数；
- 原始数据浏览、原始源下载、脚本校验的现场演示顺序。

页面只读取仓库已提交文档和 `data/raw` 实时统计，不依赖已删除的加工数据。干净克隆后没有 `data/` 也能启动：看板会自动创建空的 `data/raw`，再点击下载区即可现场演示从原始源下载。答辩时建议按“总览页 → 原始数据页 → 下载一个对象 → 展示校验报告”的顺序操作。
