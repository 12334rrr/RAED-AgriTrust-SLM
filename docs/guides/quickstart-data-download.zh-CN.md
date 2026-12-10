# 快速上手：启动仓库并从原始源下载数据

## 克隆并启动

用已有访问权限的 SSH 账户执行以下命令。首次需要安装 Anaconda/Miniconda 并创建项目环境。Python 支持 3.11–3.13。仓库读取权限与原件获取、展示和再分发权限分别判断。

```bash
git clone --branch codex/raw-dashboard-recovery git@github.com:12334rrr/RAED-AgriTrust-SLM.git
cd RAED-AgriTrust-SLM
conda env create -f infra/environments/macos-reproduction-minimal.yml
bash scripts/start_frontend_anaconda.sh --defense
```

已有 `raed-agritrust-migration` 环境时，直接执行最后一行。使用 `--download` 打开下载区，`--port 8790` 可另选端口。`--no-open` 只启动服务，`--foreground` 在前台运行，`--stop` 停止指定端口的项目服务。看板只监听本机，可离线打开。初次启动的空库存无需准备加工库、旧队列、`.env` 或模型。

## 答辩操作

1. 从 [答辩总览](http://127.0.0.1:8767/defense) 查看研究目标、R1–R7 与物理盘点。
2. 进入[下载区](http://127.0.0.1:8767/#download)，在 PMC、FAOSTAT 或 HSE 对应批次点击“下载演示样例”。也可选明确对象或整批。
3. 查看任务 ID、字节、落盘相对路径、校验和失败原因。运行中可取消。中断后用“重试”复用匹配的 `.part`。
4. 完成后来源图表和文件列表自动刷新。点击 PMC 元数据或 HSE 样例可查看原文。FAOSTAT ZIP 提供路径和校验元数据。HSE 历史登记仅用于来源核验。
5. “恢复全部原始数据”先展示版本、候选字节与缺口。启动后执行已配置部分。当前全量验收仍有阻塞，详见[覆盖报告](../data/raw-recovery-20261210.zh-CN.md)。

## 发布本机预览

持有已冻结的同一原始库存时，在项目根目录运行 `python scripts/build_dashboard_raw_display.py`。工具依本机文件和历史登记逐件回放 SHA-256、mtime、PMC ID、许可与撤稿状态。通过的公开元数据字段可从“可查看内容”数字卡或“只看可预览”进入。其他类型可查文件元数据和权限状态。缺少冻结原件的电脑仍可打开看板，并从下载区获取样例。 [本轮验证](../data/raw-display-review-20261210.zh-CN.md)

## 命令行复核

```bash
conda activate raed-agritrust-migration
python scripts/download_pipeline_source.py --list
python scripts/download_pipeline_source.py --source pmc-metadata-20261024 --object PMC12806879.1.metadata
python scripts/download_pipeline_source.py --source pmc-metadata-20261024 --object PMC12806879.1.metadata --verify-only
python scripts/download_pipeline_source.py --source restore-all --dry-run
```

原件按登记路径写到 `data/raw`，既有 replay 记录保留原 replay 目录。任务、校验条件和分片归属留在 `data/interim`。重开页面会重扫磁盘，本机手动移除原件后库存会相应减少。接口、权限和恢复证据位置见[下载中心](../data/download-center.zh-CN.md)。

## 仓库文件地图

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
