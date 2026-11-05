# 任务书口径 R1 自动可核验资格层

本页说明 2026-11-05 新增的 `r1-auto-qualification-v1`。**它不是把旧计数改名，也不是正式 R1 验收通过**：它把"为什么正式合格是 0"这件事拆成可回放的证据，并按任务书原始口径（权限合格、去重、切块质量、完整溯源）逐条重新判定全库。严格就绪审计 `verify_data_readiness.py` 仍退出码 2，`formal_R1 = 0` 未被改动。

## 1. 为什么原来一条正式合格数据都没有

根因在 `src/raed_agritrust/knowledge_quality.py`：

- `semantic_review(row, review, protocol, people, root)` 在没有逐行审查记录时返回 `['semantic_quality_not_reviewed']`（第 219 行调用、审查函数内部 `if review is None: return ['semantic_quality_not_reviewed']`）。
- `status` 只有三种：`qualified`（无任何理由）、`pending_semantic_validation`（仅语义未审/未校准）、`quarantine`。
- 冻结的 `r1-zh-screen-20261104-01/roster.json` 是 `{}`（没有任何真实可问责审查人），`reviews-ai-screen.jsonl` 只有 54 行 `model_assisted_uncalibrated`，协议要求 8 个维度且带精确证据跨度。
- 因此 802,956 行中 701,367 行落 `pending_semantic_validation`、101,589 行落 `quarantine`，**`qualified` 必然为 0**。这是"逐行语义审查"这道额外内部门槛的构造性结果，不是原文、哈希或切块损坏。

小样本独立验证过这一点：对 3,000 行只跑机器规则 + 原文保真校验，原文哈希、父文档版本、父跨度、切块哈希、元数据、长度 **0 失败**，2,316 行通过。也就是说数据本身是完好的，卡住的是证据类型（可问责语义审查），不是数据质量。

## 2. 两套口径严格分离

| 维度 | 内部协议 `r1-quality-evidence-v1` | 本版本 `r1-auto-qualification-v1` |
|---|---|---|
| 判定依据 | 机器门 + **逐行可问责语义审查**（8 维、证据跨度、真实名册） | 仅**机器可回放门**：权限、来源族/评测保留/主题隔离、语言、安全、切块保真、原文溯源、元数据、精确去重 |
| 当前正式值 | `qualified = 0`（未改） | 任务书口径合格 `682,513` 条 |
| 专家/人工 | 要求；实际 0 | 明确 `human_review_performed=false`、`expert_verified=false` |
| 语义重复召回 | `not_measured` | `not_measured`（不冒充已测） |
| `formal_R1_acceptance` | false | **false** |
| 严格就绪门禁 | 退出码 2 | 退出码 2（未触碰） |

本版本所有记录都带 `internal_protocol_qualified=false`，**不能**被读作"内部协议已通过"，也**不能**替代正式 R1 验收。

## 3. 逐条重放的规则（11 条）

从冻结原件重新计算，不信任任何已保存的 status：

1. `source_permission`：来源台账有效、权限引用一致、在有效期内、`index` 用途获准。
2. `production_index_family`：生产索引来源族、`train` 拆分；765 个评测保留来源族一律隔离。
3. `safety_scope`：安全/敏感范围标记需复核的行排除。
4. `language_disposition`：语言冲突或不支持的行排除。
5. `original_provenance`：`upstream_locator.path` 与 `source_hash` 完整。
6. `minimum_information`：独立信息量 + 去空白后 ≥30 字符。
7. `chunk_text_hash`：切块文本 SHA-256 与元数据一致。
8. `parent_version`：父文档文本哈希与 `doc_version`、`source_hash` 一致。
9. `parent_span_faithful`：`char_start/char_end` 落在父文档内且切出的文本逐字相同。
10. `metadata_complete`：来源族、doc/record/position/snapshot/chunker/license/upstream/source_hash 齐全。
11. `exact_duplicate_free`：`normalize(text)` 哈希全局首次出现才合格；重复关联不删除原文。

另外传播三组冻结隔离：主题范围 `candidate-flagged.jsonl` 的 162 个成员、评测保留来源族、无数字/条件差异的词面近重复关系。结构缺字段的行由 `guarded_decision()` 直接隔离并留 `row_field_missing:*` 证据，不中断全量扫描、不静默放行。

六用途 `download/index/train/distill/redistribute/external_teacher` 逐条独立判定；`index=yes` 只表示准入知识索引，**不**推导 train / distill / external_teacher 放行。权利台账与之冲突时追加 `rights_ledger_disagrees:*` 并排除。

## 4. 真实产物与可消费出口

活动版本：`data/manifests/active-r1-auto-qualification.json` → `data/processed/r1-auto-qualification/r1-auto-qualification-20261105-02/manifest.json`

| 产物 | 内容 |
|---|---|
| `qualification.sqlite` | 全量逐条决策（cid / state / reasons / 11 条规则标志 / 六用途 / 行哈希 / 证据哈希），可 SQL 查询 |
| `qualified-ids.jsonl` | 合格 ID 与逐条证据，流式下载 |
| `qualified-corpus.jsonl` | 合格原文行，可完整批加载 |
| `index/shard-*.sqlite` | 16 分片 BM25 物理索引，成员与合格 ID 全量比对 |
| `quality-rules.json` / `report.json` / `delivery-index.json` | 规则阈值、逐原因计数、全部产物 bytes/mtime/SHA-256 |

本机看板：`http://127.0.0.1:8767/r1-qualification`（5 个只读 API：summary / records / record / report / export）。CLI 与看板的消费入口统一经 `r1_active_guard.checked_ref()` 校验活动指针自身的 bytes/mtime_ns/SHA-256，再打开冻结版本；篡改指针会失败关闭，不退回未核验候选计数。该守卫是独立版本化模块，冻结 producer 源码未被改动。

```bash
PY=/opt/anaconda3/envs/raed-agritrust-migration/bin/python
# 全量重放校验 + 原子激活
PYTHONPATH=src "$PY" scripts/release_r1_auto_qualification.py verify \
  --root . --manifest data/processed/r1-auto-qualification/r1-auto-qualification-20261105-02/manifest.json --activate
# 查看活动版本 / 总览 / 逐条查询
PYTHONPATH=src "$PY" scripts/release_r1_auto_qualification.py active
PYTHONPATH=src "$PY" scripts/release_r1_auto_qualification.py summary
PYTHONPATH=src "$PY" scripts/release_r1_auto_qualification.py query --state qualified --limit 5
PYTHONPATH=src "$PY" scripts/release_r1_auto_qualification.py query --state excluded --limit 5
# 下载并复核 SHA-256；完整有界批加载
PYTHONPATH=src "$PY" scripts/release_r1_auto_qualification.py export \
  --role qualified_ids --out /tmp/r1-qualified-ids.jsonl
PYTHONPATH=src "$PY" scripts/release_r1_auto_qualification.py batches --batch-size 64
```

## 5. 实测结果

- 全量扫描 `802,956` 条，任务书口径合格 `682,513` 条，隔离 `120,443` 条。
- 物理索引成员与合格 ID 全量一致；全量重放、`export` 字节与 SHA-256、`batches` 有界加载、篡改指针失败关闭与原子恢复均已实测。
- 规则拒绝分布：`production_index_family` 81,335（非生产索引族 / 非 train 拆分）、`metadata_complete` 18,698（缺 license / chunker 等元数据）、`safety_scope` 18,003、`language_disposition` 4,684、`minimum_information` 24；另有评测保留族隔离 3,134、词面近重复关联 2,278、主题隔离 162。逐原因计数见 `report.json`。

## 6. 距"数据要求全部满足"还差什么

**数量**：距 1,000,000 条仍缺 `317,487` 条**真实新片段**。当前活动完整性视图的物理上限就是 802,956 条；未审查全局也只有 1,011,524 条，且其中 208,568 条已被内部三层审查排除。按本版本实测通过率，即使把这批全部重纳也远达不到 100 万，因此**必须补新语料**，不能靠改名、放宽布尔值或把候选算成合格。

本地原料盘点（`data/manifests/dashboard-raw-extensions.json`）：已登记 101,603 个原始文件，其中 **30,950 个（30.5%）明确处于隔离状态**，原因集中在"逐篇许可待审"（ILRI 11,960、GOV.UK 7,198）、"非正文知识/目录"（ILRI 2,164、Figshare 1,406）、"用途待核验"（AGRIS 982+87）、"许可未知"（新疆中文试点 100）与评测侧占用。这是最优先的可释放原料池，但需要逐篇许可证据与正文解析，属于授权/审核工作，不能自动当成合格片段。

**证据与授权**：逐行可问责语义审查、真实领域专家、语义重复召回、误删/漏检率、农业事实准确率、语言金标均 `not_measured`；R2 真实专家 qrels 0、R3 正式蒸馏 0、R4 正式题 0；教师门禁 `RAED_TEACHER_ENABLED` 未开，无 provider 调用、无付费、无外发。

结论：**本版本完成的是"全库逐条整理 + 可核验资格证据 + 真实可消费出口"这一层，不是 R1–R4 验收完成，也不宣布数据部分完成。**
