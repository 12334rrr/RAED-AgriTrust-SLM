# 开题答辩看板快速上手

## 克隆与环境

使用有权访问私有仓库的 SSH 账户。在 macOS 或 Linux 的终端执行以下命令。Windows 下载演示可在 WSL2 中执行同一流程，浏览器打开终端给出的本机地址。

```bash
git clone --branch codex/raw-dashboard-recovery git@github.com:12334rrr/RAED-AgriTrust-SLM.git
cd RAED-AgriTrust-SLM
conda env create -f infra/environments/macos-reproduction-minimal.yml
```

已有 `raed-agritrust-migration` 环境时可直接启动。答辩页与下载基础链路也可使用 Python 3.11–3.13 直接运行；项目里的加工、评测等入口另有各自的环境和数据要求。激活后的 Python 运行中需要可验证源站 HTTPS 证书。

## 启动

```bash
bash scripts/start_frontend_anaconda.sh
```

打开 [本机答辩看板](http://127.0.0.1:8767/)。`--defense` 直达答辩总览，`--download` 直达下载，`--port 8790` 可另选端口，`--foreground --no-open` 可在终端前台观察启动状态。已有合适版本的 Python 时可执行 `PYTHONPATH=src python -m raed_agritrust.dashboard --root .`。

每位评委可在自己的电脑启动，`127.0.0.1` 指向打开浏览器的那台电脑。干净克隆无需旧队列、模型和加工库存。总览、帮助与本机库存可离线打开；新下载需要联网。下次启动会重新识别本机已有文件和下载记录。

## 与团队看板对齐数据

本机看板继续通过原启动脚本和默认端口 **8767** 使用。团队现有看板中的 **5,200 条 PMC 公共元数据**有一份固定文件清单。已取得团队授权的原件目录后，以包含 `data/raw` 的父目录作为 `--from-approved-root`，在自己的检出中执行：

```bash
conda activate raed-agritrust-migration
python scripts/sync_defense_inventory.py --pmc-preview \
  --from-approved-root /path/to/authorized/project-snapshot \
  --report data/interim/defense-alignment/_pmc.json
bash scripts/start_frontend_anaconda.sh
```

报告的 `matched_files` 应为 **5,200**，基线长度应为 **8,083,202 字节**。脚本逐个核对路径、字节、SHA-256 和 PMC 公开字段条件，登记后可在现有看板「数据浏览」中刷新库存。已经持有对应原件时可省略 `--from-approved-root`，只比对原件时使用 `--pmc-preview --verify-only`。已有不同字节的同名文件会保留并报告差异。

如需复现先前答辩验收的 **8 件小样本**，执行 `python scripts/sync_defense_inventory.py`，有获准的本地副本时可追加 `--from-approved-root`。8 件合计 **1,905,990 字节**。这里的获取路径按冻结版本逐件验收。Figshare 当前在线响应已发生变化，干净检出从公开源只复现了 7 件，Figshare 要用具有相同散列的获准副本。

全库逐文件一致性见下文「克隆后批量恢复原版文件」。当前本机 164,458 个基线路径均匹配已冻结物理版本。其他机器若要复原整库，还需要团队已授权的历史原件及对应冻结清单。 [历史恢复覆盖与缺口](../data/raw-source-recovery-20261211.zh-CN.md)

## 选源、预估与下载

1. 在「答辩总览」点击「开始演示」，或直接打开「数据下载」。引导可退出和重新打开。
2. 点击「选用这组样本」。PMC 文章元数据 741 字节、CGSpace 开放许可文献 3,857 字节和 GOV.UK 渔业公开报表模板 884 字节，各 1 个，空库存时预计新增 **5,482 字节**。
3. 自选时可按名称、机构和格式搜索。数量按每个来源计算。选择多个来源时，各来源应用同一起始序号与数量，预估列出实际分配；相同落盘对象只计一次。若要继续下一批，在「高级设置」调整起始序号和格式。整包按包下载，已知包内成员数单列。
4. 点击「计算预计占用」。已知长度显示精确字节；未知长度显示范围和注册上限；预计复用单列。磁盘空间检查包含文件上限和当前计划的保留余量（本轮推荐样本为 256 MiB）。任务保留原始压缩包，展开成员不落盘。超过小样本阈值的选择需要确认。数据或计划变化、预估过期时重新计算。
5. 点击「开始下载」。下载记录列出各来源自己的状态、本次已接收字节、已校验对象数和计划数。可取消运行中的任务，可重试取消、中断或失败的任务。校验合格的已知原件和受信分片按采集队列规则复用。

## 浏览、核对和保存

从完成的任务点击「查看本次获取的数据」。结果页已限定到该任务通过校验且仍在本机的文件。进入「查看原件」，核对发布入口、登记日期、实际字节和 SHA-256。可预览的格式按权限显示受限文本、表格或公共字段。点击「保存文件」可下载具有保存授权的原件，PMC「保存公开字段」导出许可允许展示的字段。缺少展示许可的记录可查文件信息和来源。通过「清除条件」回到全部本机库存。

总览显示已校验文件数、体积、来源和可浏览 PMC 元数据记录。一个归档计一个文件、一个包；可浏览的元数据条目不代表训练片段。历史登记和待校验文件可在浏览页筛选。研究资料中保留加工、评测、资格等入口。

## 两分钟答辩操作

| 时间 | 操作 |
|---|---|
| 0:00–0:30 | 打开「答辩总览」。介绍农业咨询如何使用检索证据，指向技术路线和本机库存数。 |
| 0:30–1:00 | 点击「开始演示」进入「数据下载」，选用样本，读出三源各一个对象及预估字节。 |
| 1:00–1:30 | 提交，等待下载记录显示「已完成」及已校验数量，选择一个已完成的来源。 |
| 1:30–2:00 | 点击「查看本次获取的数据」及「查看原件」，核对源站地址、时间和 SHA-256。CGSpace 文本与 GOV.UK 模板可现场保存，PMC 可保存公开字段。 |

出现源站错误时切换到另一个已登记来源，或从「数据浏览」打开提前准备的已校验库存，在详情指出其登记时间。断网且没有库存时，仍可现场讲解项目、来源配置和预估，并记录本次无法验证实时下载。

## 克隆后批量恢复原版文件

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

## 技术复核

- 历史研究主页位于 `/research`。旧首页书签的分区链接仍可直接打开，版本、页面和例外详见[验收与路由映射](defense-dashboard-acceptance.zh-CN.md)。
- 只读检查可运行 `python scripts/download_pipeline_source.py --list`。采集计划、回执、历史扩展清单和诊断路径见[下载中心](../data/download-center.zh-CN.md)。
- 正式课题要求见[验收口径](../requirements.md)。当前工程库存、阶段候选、严格资格、模型训练与正式课题验收按各自证据报告。
