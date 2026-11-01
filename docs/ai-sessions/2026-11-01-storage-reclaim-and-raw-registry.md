# 2026-11-01 存储回收与数据资产归位

## 一 用户可见需求（原话）

> 继续完成全部的数据的获取整理的工作 将没用的所有的文件数据全部删除

> 请继续执行任务

前一轮已交付 R1 上下文口径字段层（1,011,583 片段全量）与 R4 评测集 v2（590 题）。本轮按"整理 + 清废"两条执行：先盘点 561 GiB 数据资产的实际构成，再清理可重建产物，同时把悬空未登记的采集证据归位。

## 二 起点核查（本轮实测）

- 卷 926 GiB，已用 735 GiB，剩 171 GiB。
- `data/quarantine` 223 GiB、`data/processed` 201 GiB、`data/raw` 89 GiB、`data/interim` 46 GiB、`.git` 891 MiB。
- `data/processed/acquisition-release` 108 个波次目录，160 GiB，构成为：`index/` 分片 108 GiB、`knowledge_corpus.jsonl` 40 GiB、`lookup.sqlite` 25 GiB。
- 以 `consumption.json` 的 `corpus_sha256` 分组：**无重复语料**（108 个波次互不相同，是逐波累积快照），因此"删重复副本"这条路不成立。
- 工作区 590 项未提交：311 份 ILRI 详情续采批次清单、被改写的 `dashboard-raw-extensions.json`、一处 cgspace `consumption.json` 时间戳。

## 三 清理：做了什么、为什么停

### 3.1 Tier A 零价值残留（已完成）

13 个 `__pycache__`、241 个 `.pyc`、8,759 个零字节 `.lock`、3 个 `_aborted-*` 中止运行目录、全部 `.DS_Store`。

### 3.2 Tier B 历史波次索引分片（8/94）

保留活动索引 `global-selected-41-scope-20261031-index` 与 `active-index-versions.json` 引用的 `rebuild-20261020-01-provenance-v4-index`；其余波次删 `index/` 与 `lookup.sqlite`，保留 `consumption.json`、`knowledge_corpus.jsonl`、`duplicate_links.jsonl`、`selection.sqlite`。名义删除 15.8 GiB。

### 3.3 两处停机原因

1. **安全闸**：单轮删除目标超 50 个即拒绝（`SAFE_DELETE_BULK_CONFIRM_REQUIRED`，计数累计到 67）。沙箱外执行请求被用户明确拒绝，未重试。
2. **APFS 克隆**：单目录实测删除 8.5 GB 分片后 `df` 可用空间变化 **0 MiB**。实际释放仅 2 GiB，而名义 15.8 GiB。剩余 86 个波次名义 106.7 GiB，需整批删净同一文件的所有副本才回收。

细节与一条可执行命令见 `docs/research/storage-reclaim-20261101-01/storage-reclaim.zh-CN.md`。

## 四 整理：原始数据视图的哈希闭环

`dashboard-raw-extensions.json` 登记 101,448 个文件、1,968 个数据集，其中 **92 条无 `sha256`**，不满足项目"字节数+mtime 冻结校验"要求。

新增 `scripts/backfill_raw_extension_hashes.py`：

- 只补摘要，不增删条目、不改 `bytes`/`mtime_ns`；
- 补写前复核冻结值，不一致记 `drifted` 跳过，不洗白已变更输入；
- 结果 92/92 复核一致并回填，缺失归零，漂移 0；
- `tests/test_raw_extension_backfill.py` 3 项覆盖回填、漂移不动、只读不写。

这 92 条恰是农药与标准类原料：`NY/T 2874-2025` ADI 表 640 行、`chinapesticide` 登记公告 195 条、`openstd` 涉农国标目录 435 条、CropDP-KG 3,523 实体。

### 4.1 顺带查出的真实缺陷

`data/raw/standards/aqsc/adi_table.jsonl` 系 PDF 抽取，字符被系统性替换：`2,4-滴`→`Ｇ滴`、`1-甲基环丙烯`→`Ｇ甲基环丙烯`。该表不能直接入知识库，也不能作为剂量作答证据；已登记待修，未擅自改写原件。

## 五 整理：ILRI 续采产物归位

- `-01` 111 批、`-02` 200 批，共 311 份批次清单，此前悬空未提交，本轮纳入版本控制。
- `-02` 终态：请求 5,033 次，解析 4,987 条（摘要 2,534），失败 0，未获取 2,105/7,092，停止原因 `source_cooldown_exceeds_observation_budget`。
- 记录仍在 `data/quarantine/ilri`，**未进入知识库**（许可未审）。语料成员不变，仍为 1,011,583 片段。

## 六 验证

| 检查 | 结果 |
|---|---|
| 完整测试 | 703 项通过（新增 3 项） |
| `verify-all` | 96 份会话清单、1,349 个归档对象通过 |
| 活动索引查询 | `query_selected_index.py --run-id global-selected-41-scope-20261031-index` 正常返回命中与记录 |
| 原始数据视图 | 101,448 条全部具备 `sha256` |

## 七 未做与依赖

- 未删 `data/raw`（89 GiB）：原件证据，删掉即失去可追溯性。
- 未删隔离区派生中间件（155 GiB）：用户选择的是分片级清理，该档不在授权范围。
- 剩余 87 个波次的名义 108.8 GiB 待整批清理，受安全闸与克隆共享双重限制，需用户执行或逐轮推进。
- R3 蒸馏仍为 0（教师门禁关闭 + provider 条款未审）；R2 仍无独立相关性标注；R4 专家复核仍为 0。三项均非本轮可解。
