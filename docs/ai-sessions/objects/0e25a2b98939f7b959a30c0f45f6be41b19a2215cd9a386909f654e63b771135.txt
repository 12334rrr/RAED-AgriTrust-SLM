# 2026-12-10 原始数据恢复验收记录

原始库存全量恢复仍待验收。三个现场样例已在真实 Chrome 点击下载、校验、展示，并在移出隔离库存后重新下载。完整恢复按钮已实测预检、去重提交和取消。

## 冻结库存与覆盖

基线 `raw-physical-20261210` 绑定 `8b2d0ee` 的工作区库存。北京时间 19:54:54–19:56:27 分块读取并计算 SHA-256，扫前后路径集合一致。完整落盘物理文件 164,458 个，共 98,428,037,574 B。另有 564 个 `.part`，共 1,147,755,402 B，逐件取证后排除。完整文件口径含目录页、检索回执、许可证据、归档和展开成员以及本机附属文件。一份归档和其展开成员按各自物理文件计数。空目录和每个基准展开成员的出处关系待补。

[覆盖表](../../configs/acquisition/dashboard-raw-coverage.json)给出每个来源族的基线文件、字节、候选、已发现的版本阻塞、其他待补及排除项。[可执行来源注册表](../../configs/acquisition/dashboard-raw-sources.json)列出获准计划。当前有 2,553 个按冻结 SHA-256 校验的恢复候选，共 63,022,497,888 B。已知版本不可用 12 个，其中 PMC 旧库存清单返回 404，十个 AGRIS 对象与一个 FAOSTAT 对象返回与冻结哈希不同的字节。待补 161,905 个包含这 12 个对象。HSE replay 的 `product-32113` 基线只有 `.part`，单对象重试因固定大小不符失败，没有发布文件。

基线中 106,097 个文件从历史登记或采集计划定位到来源 ID，58,361 个仍缺逐件来源证据。队列计划直接对应 7,901 个基线文件，部分缺同版本的可验证获取方式。覆盖核对使用 Git 归档的历史扩展登记、旧计划及[逐来源实物台账](../research/2026-11-16-data-source-inventory.md)，并检查现有 AGRIS、Wikimedia、PMC、CGSpace、GOV.UK 和已发现来源的采集脚本。目录或批量检索入口只能作为继续核对的线索，尤其是会分页变化的 GOV.UK 和动态检索返回。

| 仍待补的来源范围 | 当前缺口 |
|---|---|
| PMC / Europe PMC、AGRIS、Wikimedia | PMC 大部分未绑定原 fetch 版本与许可条件；AGRIS 实测存在漂移；Wikimedia 固定导出已设哈希，22 个大归档尚未全部重放 |
| CGSpace、ILRI、GOV.UK | 要将路径逐件绑定到文章/附件、目录分页、取得时间和许可。CGSpace 的两项现成 TEXT 校验计划依赖已持有分片，受限附件需合法访问 |
| FAOSTAT、AGROVOC、World Bank、Figshare、USDA | 可变 API 响应和 live 归档要绑定冻结发布或获准存档；FAOSTAT AF 已实测 |
| 国内农技、农药登记、标准、发现网页与许可证据 | 需要逐点核对原始 URL、版本、访问授权及展示例外；历史原页保留时效标注 |
| HF、AgMMU、AgriEval、The_Crop、LIVED、其他基准 | 需要固定 revision、受控原件访问和逐成员关系；含评测侧或许可未知材料的范围保持隔离 |

当前配置复用现有 HTTPS 队列。用于恢复已无法从源站取得的旧版本，需要能以相同哈希校验的上游历史发布，或团队已经批准保存和分发的受控副本。仓库访问权限与原件读取权分别核对。逐件本机清单、未映射路径、证据和对比行留在 `data/interim/raw-recovery-20261210/`，包括 `_physical.jsonl`、`_availability.jsonl` 和 `_compare-*.jsonl`。仓库保存通过审核的恢复计划、聚合覆盖及样例证据摘要。受限逐件索引的团队存储地址尚未获得授权。

官方版本及用途参考 [PMC AWS 文档](https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/) · [AGRIS ODS](https://www.fao.org/agris/download) · [Wikimedia 导出](https://dumps.wikimedia.org/) · [HSE 版权](https://www.hse.gov.uk/help/copyright.htm)。

## 私有 SSH 干净检出

使用配置的 SSH 远程验证分支 `codex/raw-dashboard-recovery`。独立浅层稀疏检出 `e60eee8` 从远端取启动所需文件，启动前没有 `data/raw`。另做完整工作树浅克隆 `f8f77b4`，使用本机 Git 对象作为 clone 加速引用。两种检出均未复制原始数据、队列、`.env`、历史加工目录或模型。Python 3.13.9 下由 Anaconda 文档脚本打开答辩、首页与下载区。浏览器确认初始库存为 0。

## 答辩现场链路

Chrome 中点选 PMC 元数据、FAOSTAT ZIP 和 HSE 登记原页。任务完成时不刷新页面即可看到本机文件数和来源分布变化。PMC 查看 JSON 原文，HSE 查看转义 HTML 文本，FAOSTAT 查看元数据和原件位置。离线复算的 PMC JSON 含版本及许可字段。FAOSTAT ZIP 七个成员通过 CRC，核对 CSV 的地区、指标、年份与值列。HSE 原页含标题，按历史登记展示。

[样例机器摘要](raw-recovery-20261210.samples.json)记录相对路径、冻结与重算哈希、字节数、任务 ID 和时长。本机截图在 `data/interim/raw-recovery-20261210/_final-browser/` 和 `_final-remote-browser/`。

## 两条路径的完整基线比对

| 路径 | 基线 | 字节级匹配 | 缺失 | 多出 | 内容变化 | 全量 |
|---|---:|---:|---:|---:|---:|---|
| 隔离样例先下载，整体移出库存，保留队列后重下 | 164,458 | 3 | 164,455 | 0 | 0 | 待验收 |
| 私有 SSH 空库存检出，从真实来源先恢复三个样例 | 164,458 | 3 | 164,455 | 0 | 0 | 待验收 |

两条路径分别比较集合、长度和重新计算的 SHA-256，并核对格式与上述原始字段。完整恢复没有建立经授权的全量测试对照。全量按钮测试在另一隔离根启动后取消，早期一次中断作业留存 13 个同哈希文件。这些文件单独计数。旧日志中的 183 个 HSE replay 是历史子集独立验收。

在已获准的隔离根可运行以下命令。比对程序在任一路径缺失、多出、内容变化或读取失败时退出 2，并输出逐件结果和分来源摘要。

```bash
python scripts/freeze_raw_inventory.py --root "$isolated_root" \
  --compare "$controlled_baseline_jsonl" --output "$controlled_report_jsonl"
```

## 故障验证

- 浏览器实测全量预检显示 2,553 个候选与 161,905 个缺口。重复提交返回同一活动任务 ID，浏览器取消成功。重启后仍可查已取消与旧版本不可用任务，重试可重新启动。
- 实测 Host、Origin 越界返回 403。带任意 URL 字段的 POST 被拒绝。HSE 已知漂移版本未发布。
- 夹具覆盖固定长度与预算上限、已有文件损坏后重下、缺失后重下、归属匹配分片、HTTP Range 回退及验证条件、限流、磁盘余量、403、归档限制和错误哈希。真实网络中断后字节区间续传及跨批多进程争抢尚未做全量压力验证。
- 当前通过落盘冻结校验发布原件。归档的完整提取映射与对应团队许可待补，浏览器目前保留已验证归档。

## 工程回归

`bash -n scripts/start_frontend_anaconda.sh`、前端 JavaScript 语法检查、38 项定向回归通过。完整工作树发现 1,127 项，1 失败、7 错误、14 跳过。失败项与使用相同 Python 的基线 `8b2d0ee` 一致。错误来自缺少可选 `mwparserfromhell`，失败来自组合回归已加载 NumPy 后的隔离断言。正式 R1–R4 验收、学生训练和单卡推理状态保持待验证。
