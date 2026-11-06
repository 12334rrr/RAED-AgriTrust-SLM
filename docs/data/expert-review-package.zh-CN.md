# 农业专家送审包（完整 100 万+ 条统一格式数据）

数据卡 / 版本：`expert-review-package-v1`
活动指针：`data/manifests/active-expert-review-package.json`
冻结产物：`data/processed/expert-review-package/expert-review-package-20261106-02/`
本机页面：`http://127.0.0.1:8767/expert-review`

## 1. 这一版解决什么问题

本会话没有农业专家，因此**不尝试替专家做实质判断**。本版只完成用户要求的第一步：把本地全部真实、去重、可追溯的农业知识片段，整理成**一份格式完全统一、字段完整、数量超过 100 万条、可直接送交外部专家评审**的数据包。

关键取舍：此前内部三层审查（来源角色 / 标题范围 / 主题范围 / 原文完整性）把冻结选中视图的 1,011,524 条筛到 802,956 条资格库。**送审包不继承这个缩减**——那 208,568 条被机器挡掉的片段，正是需要专家来判的。它们全部纳入，但机器侧结论作为证据附在每条记录里，明确标注「不计入合格」。

这不是合格数据、不是训练放行、不是评测结果：

| 标志 | 值 |
|---|---|
| `human_review_performed` | `false` |
| `expert_verified` | `false` |
| `formal_R1_qualified` | `0` |
| `formal_R1_acceptance` | `false` |
| `teacher_distillation` | `0` |
| `external_data_egress` | `false` |
| 严格就绪审计 | 未改动，仍退出码 2 |

六用途 `train / distill / redistribute / external_teacher` 逐条保持 `unknown`；`index=yes` 只表示准入知识索引，不推导任何训练或外发放行。教师门禁 `RAED_TEACHER_ENABLED` 未动，无 provider 调用、无付费、无下载、无外发。**文件只落在本机，由你自行送交专家。**

## 2. 数量与来源

| 项目 | 数量 |
|---|---:|
| 冻结选中视图全部成员 | **1,011,524** |
| 送审包实际记录 | **1,011,524**（一条不漏、不加不减） |
| 目标 | 1,000,000 |
| 超出目标 | **+11,524** |
| 其中在 802,956 冻结资格库内 | 附逐用途 / 11 条机器规则结论 |
| 其中内部三层审查排除、新纳入送审 | 208,568 |
| 来源批次 | 41 个 cohort（PMC/JATS 开放许可全文、AGRIS FAO 元数据与摘要、legacy 快照、Wikipedia 选定正文等） |

数字以 `report.json` 为准，由全量重放校验得出；`selection_sha256`、`corpus_sha256` 绑定冻结视图。所有片段来自 `selection.sqlite` 的 `selected` 表，按 `byte_offset / byte_length` 从冻结原始 JSONL 逐条取回，**没有合成、没有改写、没有把派生导出相加凑数**（`.claude/CLAUDE.md` 的"不灌水"约束）。

全量 `report.json` 实测画像（2026-11-06）：

| 维度 | 分布 |
|---|---|
| 语言 | `en` 802,551 / `zh` 208,973 |
| 机器口径 | 682,513 条任务书口径合格、120,443 条带规则隔离、208,568 条此前未评估 |
| 归一化文本 | 1,011,524 条**全部唯一**，`exact_duplicate_rows = 0` |
| 许可 | CC-BY-4.0 707,505 / CC-BY-3.0 38,088 / CC-BY-2.0 18,914 / CC-BY-SA-4.0 11,429 / CC0-1.0 7,889 / CC-BY-2.5 1,880 / **未记录 225,819** |
| 主文件 | `review-items.jsonl` 8,398,237,849 字节，SHA-256 `bc558cfc1b48890aeda20218edadf0ea5a6fce317a07b45cff2b90193c43b9ba` |
| 全套产物 | 19 GiB，含 16 分片 BM25 物理索引 |

⚠️ **225,819 条 `license=null` 必须重点送审**：它们主要来自 legacy 历史快照，冻结台账未记录逐篇许可。本包如实保留 `null`、没有推断或补写授权，且这些行的六用途仍为 `unknown`。专家评审之外还需逐篇许可核对，才能决定是否可用于训练或再分发。

重复情况如实记录在 `report.json`：归一化文本完全相同的行计入 `exact_duplicate_rows`（本次为 0），**不删除、不冒充已测语义召回**；是否语义重复是专家 8 维之一的 `semantic_duplicates` 判定项。

## 3. 统一格式

每条记录是**一行 JSON**，固定 **39 个顶层键**，键集合、类型、嵌套结构对所有 1,011,524 行完全一致；构建与校验都逐行断言，键集合不同的行会导致整包构建失败。完整机器可读定义见 [expert-review-package.schema.json](expert-review-package.schema.json)。

| 分区 | 主要内容 |
|---|---|
| 标识 | `schema_version`, `review_item_id`, `ordinal`, `item_sha256`, `review_status` |
| 原文 | `text`, `text_sha256`, `text_char_length`, `char_start/char_end`, `oversize`, `title_path`, `position`, `chunker_version`, `content_completeness`, `evidence_level` |
| 溯源与授权 | `chunk_id`, `record_id`, `doc_id`, `doc_version`, `source_id`, `source_family`, `source_hash`, `upstream_locator`, `snapshot_id`, `split`, `split_group_id`, `cohort`, `license`, `license_scope`, `rights_decision_ref`, `quality_decision_ref`, `source_attribution`, `boundary_repair` |
| `agricultural_context` | `language` + 作物 / 地区 / 生育期 / 时效 / 适用条件 5 项 + `field_states` |
| `machine_screening` | 是否在冻结资格库、四终态、11 条规则标志、六用途取值、内部筛查说明 |
| `provenance_verification` | 8 项逐条重放结果、父文档引用 / 字符数 / 载荷哈希、冻结 `selection_row_sha` |
| `expert_review` | **专家填写区，19 个字段全部为 `null`** |
| `status_flags` | 全部验收 / 外发 / 教师标志为 `false` |

**农业五项元数据为 null 是如实保留，不是遗漏。** 冻结父文档从未记录 `crop / region / growth_stage / validity / applicable_conditions`，`field_states` 逐项写明 `not_recorded_in_frozen_parent_metadata`。本版**没有**用规则或模型去抽取、猜测、填充；这些值留给专家在 `expert_review` 里补录。冻结协议原文也允许「null 是合法的缺失值，但须有实质审查理由」。

⚠️ **语言标签未经独立核验**：`agricultural_context.language` 继承自冻结父文档，不得当作语言金标。全量抽查可见第 1 条标为 `en` 但原文实为法语、最后一条为英文；`report.json` 的分布（en 802,551 / zh 208,973）也只是继承值统计。本版**没有**运行语言分类器或改写标签，评审区专设 `language_verified` 由专家填写。同理，`license=null` 不得推断为「无许可」或「已授权」。

`item_sha256` 绑定除 `expert_review` 之外的全部机器侧字段。专家回填时用它防篡改：机器侧字段一律不得改动，只填 `expert_review` 区块。

## 4. 专家怎么评审

`review-protocol.json` 是冻结的评审规范，逐条复用 `r1-quality-evidence-v1` 的 8 个维度：

`agricultural_relevance` / `independent_comprehension` / `faithful_source` / `conditions_and_roles` / `timeliness` / `information_density` / `safety_applicability` / `semantic_duplicates`

每维必须给 `decision`（`pass` / `fail` / `needs_clarification` / `not_applicable`）、`basis` 与基于 `text` 字符坐标的逐字 `evidence_spans`。整体 `decision` 取 `accept` / `revise` / `quarantine` / `unanswerable`。

另有农药专项：`pesticide_case` 与 `dose_fields` 的 9 项（剂型、浓度、作物、靶标、剂量单位、用法、安全间隔期、地区、日期）。**字段缺失或冲突时必须澄清或拒答，不得靠模型补全剂量**。评审人须是真实 `domain_expert`，带 `independent_identity_ref` 与 `authorization_evidence`；当前冻结 `roster.json` 为 `{}`，本包没有编造任何评审人。

`review-decisions.schema.json` 定义回填格式，`review-sheet-template.csv` 提供表头模板（表头之外只有一行 `TEMPLATE_ONLY_NOT_A_REVIEW` 说明行，不是评审数据）。

### 送审 → 回填闭环

```bash
PY=/opt/anaconda3/envs/raed-agritrust-migration/bin/python

# 1) 按序号切批，交给多位专家（每批 500 条，按需要调整 offset）
PYTHONPATH=src "$PY" scripts/release_expert_review_package.py review-batch \
  --offset 0 --limit 500 --out /tmp/review-batch-000.jsonl

# 2) 专家按 review-protocol.json 填写，产出 review-decisions.jsonl
#    （每行 review_item_id / item_sha256 / reviewer / 8 维 criteria / decision ...）

# 3) 回填校验；没有真实可问责名册时全部拒绝，不伪造评审
PYTHONPATH=src "$PY" scripts/release_expert_review_package.py import-decisions \
  --input /tmp/review-decisions.jsonl \
  --out data/interim/expert-review-package-20261106-01/import-report.json
```

导入器会逐条核对 `item_sha256`、`review_item_id`、`chunk_id` 与送审包一致，校验 8 维齐全、决策合法、评审人在真实名册且具授权证据。它**不改写送审包、不授予正式 R1 资格、不改严格就绪门禁**；报告里 `formal_R1_qualified` 恒为 0。

## 5. 实际可消费出口

| 角色 | 文件 | 用途 |
|---|---|---|
| `review_items` | `review-items.jsonl` | 全量送审主文件，每行一条完整记录 |
| `review_items_db` | `review-items.sqlite` | 逐条索引：序号 / 状态 / 语言 / 批次 / 许可 / **字节偏移**，支持随机访问与切批 |
| `review_protocol` | `review-protocol.json` | 8 维评审规范与填写硬规则 |
| `review_sheet` | `review-sheet-template.csv` | 评审填报表头 |

另有 `index/shard-*.sqlite`（16 分片 BM25 物理索引）、`review-decisions.schema.json`、`quality-rules.json`、`report.json`、`delivery-index.json`（全部产物 bytes / mtime_ns / SHA-256）、`manifest.json`（冻结输入与输出绑定）。

```bash
PY=/opt/anaconda3/envs/raed-agritrust-migration/bin/python
# 全量重放校验 + 原子激活
PYTHONPATH=src "$PY" scripts/release_expert_review_package.py verify \
  --manifest data/processed/expert-review-package/expert-review-package-20261106-02/manifest.json --activate
# 总览 / 逐条查询 / 单条详情 / 下载并复核 SHA-256 / 全量有界批加载
PYTHONPATH=src "$PY" scripts/release_expert_review_package.py summary
PYTHONPATH=src "$PY" scripts/release_expert_review_package.py query --r1-state outside_qualification_scope --limit 5
PYTHONPATH=src "$PY" scripts/release_expert_review_package.py detail --ordinal 1
PYTHONPATH=src "$PY" scripts/release_expert_review_package.py export --role review_items --out /tmp/review-items.jsonl
PYTHONPATH=src "$PY" scripts/release_expert_review_package.py batches --batch-size 64
```

看板 6 个只读接口：`/api/expert-review`（总览）、`-records`、`-record`、`-report`、`-export`、`-batch`。CLI 与看板统一经 `checked_ref()` 校验活动指针自身的 bytes / mtime_ns / SHA-256，篡改即失败关闭，不回退到未核验候选。多 GB 冻结产物在 `verify` 时全量哈希，运行时用 O(1) stat 守卫，避免每次请求重算。

## 6. 逐条保真校验

构建与 `verify` 都从冻结原件重放，任一失败即整包失败：

1. 冻结 `selection.sqlite` 的 `field_signature` 与原始行一致（`View.get` 按字节偏移取回并校验）。
2. `text_sha256` 与原文 SHA-256 一致。
3. `char_end - char_start == len(text)`，坐标合法。
4. 父文档全文存在、载荷 `parent_payload_sha256` 未变。
5. `text[a:b]` 与父文档对应区间**逐字相同**。
6. 固定 39 键集合与 `item_sha256` 重放一致。
7. 导出行数、序号连续、`byte_offset / byte_length` 与 SQLite 索引逐行对齐，全文 SHA-256 一致。
8. 16 分片索引成员集合与全部 `chunk_id` 全量一致。

`verify` 另逐行断言：评审区没有任何编造值、所有验收标志为 `false`、`review_status` 为 `pending_expert_review`。

## 7. 边界与下一步

- **本包是送审材料，不是 100 万条合格数据。** 严格 R1 正式合格仍为 0；R2 真实专家 qrels 0、Hit@5 未测；R3 正式蒸馏 0；R4 正式题 0、农药候选 0。
- 1,011,524 是**当前冻结视图的物理全集**，只比目标多 11,524 条。若要求「专家筛后仍 ≥100 万条合格」，必须补新语料：本地 `dashboard-raw-extensions.json` 登记了 101,603 个原始文件，其中 30,950 个处于隔离（逐篇许可待审为主），需先取得逐篇许可证据并做正文解析，不能靠改布尔值或把候选算成合格。
- 专家评审回来后，还需真实名册、8 维校准、语义重复召回、误删/漏检率、农业事实准确率与语言金标，才可能计算正式合格数。
- 教师门禁、外发与付费授权均未被本版触碰。

复现入口：`configs/data/expert-review-package-20261106-01.json`（冻结输入绑定）、`scripts/release_expert_review_package.py`、`src/raed_agritrust/expert_review_package.py`、`tests/test_expert_review_package.py`。
