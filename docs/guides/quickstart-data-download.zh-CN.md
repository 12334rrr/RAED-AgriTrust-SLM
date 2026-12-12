# 快速上手：启动仓库并从原始源下载数据

## 克隆并启动

用有私有仓库访问权限的 SSH 账户克隆交付分支。macOS 和 Linux 用户可用 Anaconda 或 Miniconda 启动：

```bash
git clone --branch codex/raw-dashboard-recovery git@github.com:12334rrr/RAED-AgriTrust-SLM.git
cd RAED-AgriTrust-SLM
conda env create -f infra/environments/macos-reproduction-minimal.yml
bash scripts/start_frontend_anaconda.sh
```

已有 `raed-agritrust-migration` 环境时，跳过创建环境。也可直接用 Python 3.11–3.13，从项目根目录执行 `PYTHONPATH=src python -m raed_agritrust.dashboard --root .`。PowerShell 对应命令：

```powershell
$env:PYTHONPATH = 'src'
python -m raed_agritrust.dashboard --root .
```

启动后，左侧可展开「数据查阅」「图表与校验」「下载与进度」。每位同事都在自己的电脑启动，`127.0.0.1` 指向打开浏览器的那台电脑。初次启动无需加工库、旧队列、`.env` 或模型。看板可离线打开，从源站获取原件时需要联网。 [本机数据看板](http://127.0.0.1:8767/)

## 在浏览器查看和下载

1. 展开「下载与进度」并进入「数据下载」。新检出可先选 PMC 元数据、CGSpace 文本或 GOV.UK 附件样例。也可按名称或对象搜索登记来源，下载整批前可核对对象数量和容量。 [数据下载](http://127.0.0.1:8767/#download)
2. 点击「查看下载任务」，看已核验数、当前字节和失败原因。运行中可取消；重试可复用匹配分片。文件经校验后登记到本机库存。
3. 在「数据总览」核对本机文件数、来源、容量、可预览项和图片数。展开「图表与校验 → 全部图表」可切换本机原始库存与标有日期的历史加工审计。图表可放大、切换数据表并导出 PNG、CSV。 [数据总览](http://127.0.0.1:8767/#overview) · [全部图表](http://127.0.0.1:8767/#gallery)
4. 展开「数据查阅 → 原始文件与快照」。页面默认列出可读原件，取消「只看可预览」可查全部文件信息。点击文件名或行可查看内容、来源、校验及知识库和后训练状态。上方样例可直接打开 PMC 元数据、CGSpace 文本、GOV.UK CSV 或 FAOSTAT 土地利用表。FAOSTAT 归档可切换成员并查看原始行。已登记的研究图表可查看原图和像素尺寸。 [本机原始文件](http://127.0.0.1:8767/#raw)
5. 展开「数据查阅 → 研究与加工」进入资料库、资格、逐用途交付、送审或训练工具。所选工具在看板内打开，保留侧栏。工具的逐条内容和导出取决于本机对应发布版本。 [研究与加工](http://127.0.0.1:8767/#workbench)
6. 「恢复已登记的历史原件」执行网页已登记的历史原件任务。下载页同时显示含命令行批量方案的范围和整库仍缺的原版数量。 [覆盖报告](../data/raw-display-review-20261210.zh-CN.md)

要在看板查看 PMC11377699.1，先从下载区获取这篇论文的题录 JSON、PDF 与 JATS XML，再按 `PMC11377699` 搜索。在题录详情中可打开完整 PDF 或 XML，并查看知识库索引与后训练用途状态。 [下载此篇的原件](http://127.0.0.1:8767/#download?source=pmc11377699-reading-20261212)

`--download`、`--defense` 仍可直达相应分区。`--port 8790` 可另选端口，`--no-open` 只启动服务，`--foreground` 在前台运行，`--stop` 停止指定端口的项目服务。

## 发布本机预览

从已下载且合格的原件构建项目知识库，可按[项目知识库清洗与构建指南](../data/project-knowledge.zh-CN.md)运行，完成后从「研究与加工 → 项目知识库」查询。

持有已冻结的同一原始库存时，在项目根目录运行 `python scripts/build_dashboard_raw_display.py`。工具依本机文件和历史登记逐件回放 SHA-256、mtime、PMC ID、许可与撤稿状态。通过的公开元数据字段可从“可查看内容”数字卡或“只看可预览”进入。其他类型可查文件元数据和权限状态。缺少冻结原件的电脑仍可打开看板，并从下载区获取样例。 [本轮验证](../data/raw-display-review-20261210.zh-CN.md)

## 命令行复核

```bash
conda activate raed-agritrust-migration
python scripts/download_pipeline_source.py --list
python scripts/download_pipeline_source.py --source pmc-metadata-20261024 --object PMC12806879.1.metadata
python scripts/download_pipeline_source.py --source pmc-metadata-20261024 --object PMC12806879.1.metadata --verify-only
python scripts/download_pipeline_source.py --source restore-all --dry-run
```

原件按登记路径写到 `data/raw`，既有 replay 记录保留原 replay 目录。任务、校验条件和分片归属留在 `data/interim`。使用命令行下载或手动修改库存后，点击看板「刷新库存」重新扫描磁盘。接口、权限和恢复证据位置见[下载中心](../data/download-center.zh-CN.md)。

## 克隆后批量恢复原版文件

打开「下载与进度 → 数据下载」，在「恢复范围」选择全部已登记来源或单个来源族，然后点击「恢复并核验冻结库存」。全部范围目前含 **108,712 个文件、约 65.08 GiB**，其中 12 个是本轮新增的 GOV.UK 历史附件，3 个是本轮新增的 CGSpace 研究原件。完成后，任务会显示另一次从磁盘读取并逐件计算的校验结果及本地报告路径。重新运行会复用符合清单的已落盘原件。

点击任务中已核验的原件可打开详情，核对来源、路径、原件哈希和用途。已经批准阅览的原件可在详情里读内容，知识库索引和后训练分别按现有审核状态显示。冻结基线中其余 55,746 个文件仍须补获准的旧版来源或受控历史副本。单独验证新增附件时，在来源列表搜索 `govuk-frozen-20261212` 或 `cgspace-frozen-20261212` 后启动对应批次。《Farm Classification in the United Kingdom》的 PDF 和加纳混合农业基线调查的源站文本可在原件详情中打开。

在「数据下载」中找到 `public-agriculture-20261212`，点击「下载并对齐本批次」。屏幕上的 **10 / 10 已核验** 表示这批世界银行 WDI 和 USDA FoodData Central 原件都和已登记的版本一致。点击任务结果中的文件，或返回「原始文件与快照」，可查看 WDI 原始 JSON、USDA 原版 ZIP 的成员清单与内容。 [打开数据下载](http://127.0.0.1:8767/#download)

WDI 下载使用系统 `curl`（7.76 或以上），可用 `curl --version` 核对。WDI 上游可能回修数据。遇到源站字节变更时，任务会报出版本不符，原件对齐仍以登记的 SHA-256 为准。

历史库存另有独立的路径、字节和 SHA-256 验收，覆盖范围与该批次各自显示。

在独立克隆中，从仓库根目录运行。下载区的原有入口可以继续单选文件或恢复已登记批次，PMC 大批次使用下面的命令。

```bash
conda activate raed-agritrust-migration
python scripts/restore_raw_inventory.py --plan-only
python scripts/restore_raw_inventory.py --report data/interim/raw-recovery/_download.json
```

预检不发源站请求。执行时沿用原始相对路径，逐文件检查长度、SHA-256 和原件格式，并登记已恢复文件供本机看板浏览。重跑时复用已校验文件与可续传分片，新的报告应使用新文件名。可用 `--family` 选择单一来源族，例如 `--family pmc`。现有方案覆盖范围和实物比对结果见[逐来源恢复记录](../data/raw-source-recovery-20261211.zh-CN.md)。

持有受控的冻结物理 JSONL 时，可以在空环境下载后独立验收。程序先校验冻结清单的 SHA-256，再比较所有路径、大小与 SHA-256。报告中存在缺失、额外文件或字节变化时，全量验收退出码为 2。

```bash
python scripts/restore_raw_inventory.py --verify-only \
  --baseline /path/to/authorized/physical.jsonl \
  --report data/interim/raw-recovery/_acceptance.json
```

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
| `scripts/restore_raw_inventory.py` | 批量恢复原始文件与冻结库存验收 |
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

- R1–R7 任务书目标、历史盘点口径与当前状态（明确“历史盘点 ≠ 正式合格”）；
- 全量统一的规模数据、18 阶段流水线与技术路线；
- 本机实时原始文件数、字节数、顶层来源数和可下载对象数；
- 原始数据浏览、原始源下载、脚本校验的现场演示顺序。

页面只读取仓库已提交文档和 `data/raw` 实时统计，不依赖已删除的加工数据。干净克隆后没有 `data/` 也能启动：看板会自动创建空的 `data/raw`，再点击下载区即可现场演示从原始源下载。答辩时建议按“总览页 → 原始数据页 → 下载一个对象 → 展示校验报告”的顺序操作。
