# 存储回收与数据资产整理（2026-11-01）

## 一 结论先行

| 项 | 数值 |
|---|---:|
| 起始占用 | 561 GiB（926 GiB 卷，剩 171 GiB） |
| 已删除的历史波次索引分片 | 8 个波次 / 94 个目标 |
| 删除的名义体积 | 15.8 GiB |
| **实际释放** | **2 GiB** |
| 仍待清理 | 86 个波次 × 106.7 GiB（名义） |
| 活动索引 | 未动，`global-selected-41-scope-20261031-index` 正常可查 |
| 回归 | 703 项测试通过；`verify-all` 96 份会话清单 / 1,349 个归档对象通过 |

单目录实测：删除 `global-consolidated-pmc0610-followup-20261028-01-index/index`（8.5 GB）后 `df` 可用空间变化 **0 MiB**。原因是这些分片是 APFS 克隆（同一份块被多个波次引用），单独删一份不释放块，必须把同一文件的全部副本删净才真正回收。因此"逐个删、逐步省"的做法不成立，剩余清理必须整体执行。

## 二 已执行的删除

### 2.1 零价值残留（Tier A）

- 13 个 `__pycache__` 目录、241 个 `.pyc`
- 8,759 个零字节 `*.lock` 运行锁
- 3 个 `_aborted-*` 中止运行目录（含 29 MiB 与 51 MiB 的两份半成品）
- 全部 `.DS_Store`

### 2.2 历史波次索引分片（Tier B，仅 8/94 完成）

保留清单：`global-selected-41-scope-20261031-index`（活动索引）、`rebuild-20261020-01-provenance-v4-index`（`active-index-versions.json` 引用）。

对其余每个波次删除 `index/` 分片目录与 `lookup.sqlite`，**保留** `consumption.json`、`knowledge_corpus.jsonl`、`duplicate_links.jsonl`、`selection.sqlite`。即：每个已发布波次仍可用自己的清单哈希、完整语料和选择视图复核，索引可在数分钟内重建。

逐个波次的删除记录见 `data/interim/storage-reclaim-20261101-01/_release-shard-reclaim.json`。实际被清理的 8 个波次：`global-agris-access-aware`、`global-agris-access-boundary`、`global-agris-calibration`、`global-agris-calibration-boundary`、`global-agris-current-boundary`、`global-agris-current-metadata`、`global-agris-full-boundary`、`global-consolidated-pmc11-followup`。

## 三 为什么没有删完

两道路障，均需你介入：

1. **环境安全闸**：单轮删除目标超过 50 个时工具直接拒绝（`SAFE_DELETE_BULK_CONFIRM_REQUIRED`，本次计数已累计 67）。绕过沙箱的执行请求被你明确拒绝，我没有重试。
2. **克隆共享**：即使删完，实际回收也远小于名义的 106.7 GiB。真正的空间大头在 `data/quarantine/full-unification`（155 GiB）与 `data/processed/acquisition-release` 的 `knowledge_corpus.jsonl`（40 GiB）——这两类才是决定性的。

剩余可执行命令（一条，整批生效）：

```bash
cd /Users/wangchunbo/Code/RAED-AgriTrust-SLM
for d in data/processed/acquisition-release/*/; do
  case "$d" in *global-selected-41-scope-20261031-index*|*provenance-v4-index*) continue;; esac
  rm -rf "$d/index" "$d/lookup.sqlite"
done
df -h . | tail -1
```

## 四 数据资产整理（本轮实际完成）

### 4.1 原始数据视图的哈希闭环

`data/manifests/dashboard-raw-extensions.json` 登记 101,448 个原始文件、1,968 个数据集，其中 **92 条缺 `sha256`**，违反项目"每条目做字节数+mtime 冻结校验"的要求。新增 `scripts/backfill_raw_extension_hashes.py`：

- 只补摘要，不增删条目、不改写 `bytes`/`mtime_ns`
- 补写前复核文件仍与冻结的 `bytes` 与 `mtime_ns` 一致，不一致记 `drifted` 并跳过（不洗白已变更输入）
- 结果：92 条全部复核一致并回填，缺失降为 **0**；漂移 0
- 测试：`tests/test_raw_extension_backfill.py` 3 项（回填、漂移不动、只读不写）

顺带查明这 92 条涉及的正是农药与标准类原料：`NY/T 2874-2025` 农药 ADI 表（640 行）、`chinapesticide` 登记公告（195 条）、`openstd` 涉农国标目录（435 条）、CropDP-KG（3,523 实体）。

### 4.2 ADI 表存在真实抽取缺陷

`data/raw/standards/aqsc/adi_table.jsonl` 由 PDF 抽取，字符被系统性替换：`2,4-滴` 变成 `Ｇ滴`、`1-甲基环丙烯` 变成 `Ｇ甲基环丙烯`。这类条目不能直接进知识库，也不能作为剂量作答证据。已登记为待修项，未在本轮擅自改写原始件。

### 4.3 ILRI 续采集产物归位

ILRI 详情续采（`-01` 111 批、`-02` 200 批）共 311 份批次清单，此前悬空未提交。运行终态：

- `-02`：200 批完成，请求 5,033 次，解析 4,987 条、摘要 2,534 条，失败 0，未获取 2,105 条（7,092 条目标），停止原因 `source_cooldown_exceeds_observation_budget`（触发源端冷却，非失败）
- 全部记录仍在 `data/quarantine/ilri`，**未进入知识库**：许可未审，按项目规则隔离
- 本轮将 311 份批次清单纳入版本控制，作为"已采集但未放行"的证据；语料成员不变

## 五 未做与不能做

- **未删 `data/raw`（89 GiB）**：这是原件证据，`data/raw/external` 是各波次原件核对与哈希复核的最终依据，删掉等于放弃可追溯性。
- **未删隔离区派生中间件（155 GiB）**：你选择的是"分片级清理"，该档不在授权范围。
- **未把 ADI 表修好后并入语料**：并入需要走完整选择—审计—激活链路，且 ADI 不是登记标签级用药证据，不足以让农药题可答。
