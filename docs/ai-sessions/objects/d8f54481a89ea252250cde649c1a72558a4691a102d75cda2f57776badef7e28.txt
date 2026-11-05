# 逐用途数据基础交付（data-foundation-20261105-01）

数据卡 / 数据版本：`data-foundation-delivery-v1`
活动指针：`data/manifests/active-data-foundation.json`
冻结产物：`data/processed/data-foundation/data-foundation-20261105-01/`
本地页面：`http://127.0.0.1:8767/data-foundation`

## 这是什么

把当前**全库存 802,956 条**冻结资格记录（不是新下载、不是抽样）与逐来源六用途权利决定、不可变主题掩码、词面近重复关系、765 个评测保留来源族、最新严格就绪审计汇总为一份**可查询、可检索、可下载、可批加载**的统一工程交付。

每一行都有稳定 `chunk_id` / `row_sha256` / `text_sha256`、`record_sha256`、来源族、拆分、终态、六用途取值、判定依据、审核状态和来源引用。四种终态各自有**非空**的实际 ID 清单和 SQLite 索引。

**这不是正式 R1–R4 验收。** 全部 802,956 条记录均为 `formal_R1_qualified=false`、`human_review_performed=false`、`expert_verified=false`、`teacher_distillation=false`。`report.json` 明确写 `formal_R1_R4_completion=false`。

## 实际数量（来自 `report.json`，由全量重放校验）

| 项目 | 数量 |
|---|---|
| 扫描记录 / 去重 chunk ID | 802,956 / 802,956 |
| `accepted_auto` | 699,072 |
| `metadata_only` | 75,922 |
| `quarantine` | 25,876 |
| `duplicate_linked` | 2,086 |
| 来源族 / 批次 | 296,639 / 41 |
| `download=yes` | 777,080 |
| `index=yes` | 701,158 |
| 权利决定行 / 去重来源 | 23,780 / 23,771 |
| 主题掩码命中资格行 / 候选成员 | 162 / 162 |
| 评测保留族 / 因此隔离的行 | 765 / 3,134 |
| 关联的词面近重复关系 | 3,305（另有 999 条含数字/条件差异，不关联） |

拆分实测：`train` 有 699,072 条 `accepted_auto`；`dev`、`test` **没有任何 `accepted_auto`**，全部为 `metadata_only` 或 `quarantine`。这不是数据丢失，而是冻结资格库对 dev/test 的既有保守隔离；因此本交付**没有放行任何 dev/test 用途数据**，正式 R2/R4 仍无法据此计算。

## 状态语义

| 终态 | 判定条件 | 用途 |
|---|---|---|
| `accepted_auto` | 非隔离、无审核待定原因、无近重复关联 | `download/index` 按来源决定是否 `yes`；其余保持 `unknown` |
| `metadata_only` | 资格库 `quarantine` 且原因仅为 `not_production_index_family` / `insufficient_standalone_information` | 至多 `download=yes`；不进索引、训练或外发 |
| `duplicate_linked` | 命中**无数字/条件差异**的冻结词面近重复关系 | 关联到 canonical，不删除、不判事实等价；`train/distill/redistribute/external_teacher` 为 `unknown` |
| `quarantine` | 主题/研究主体隔离、765 评测保留族、安全/语言/语义复核待定，或其他硬隔离原因 | 六用途全部 `unknown` |

关于 `rejected`：ADR-0006 定义了 5 种终态，包含 `rejected`。本交付采用其中 4 种，因为当前冻结资格库只有 `pending_semantic_validation` / `quarantine` 两种状态，且仓库现有生产者从未产生 `rejected`；为遵守 ADR-0006 第 5 条「非空导出是完成条件」，不创建空的 `rejected` 角色。这是**更保守的收缩，没有新增任何放行**。所有原本可能属于 `rejected` 的硬隔离记录都落入 `quarantine` 并带可核查原因。

## 六用途规则

`download / index / train / distill / redistribute / external_teacher` 各自独立判定：

- `unknown` 永远不当作 `yes`；`index=yes` **不推导** `train/distill/external_teacher=yes`。
- 来源层确有 26 个 `train:eligible`、26 个 `distill:eligible`、19 个 `external_teacher:eligible` 决定，但对应片段仍处 `pending_semantic_validation`，缺少实质语义质量证据，因此**行级不放行**训练/蒸馏/外发，全部保持 `unknown`。来源层与行层数量分别记录在 `rights-report.json`，不相加、不互相替代。
- 一个用途隔离不阻断其他用途；但主题/评测保留/待复核原因是硬隔离，六用途全部 `unknown`。

## 掩码与传播

- 主题掩码来自 `topic-scope-20261105-03/candidate-flagged.jsonl` 的 162 个 `chunk_id`，按 `chunk_id` 精确传播到资格库；`build` 与 `verify` 都强校验命中数等于 162，否则**构建/校验失败**。
- 命中行的原文**不改写**：`SRL-treated patients`、机构署名、伦理声明等歧义保留逐字原文（`retained-ambiguity.jsonl`）。
- 已发布的 CPT 版本 `paragraph-topic-remediation-20261105-02` 移除 151 段，剩 129,397 段、5,453 篇；SFT 97 组与阅读库 11,408 条实测 `no_member_overlap`。
- 候选看板掩码在 BM25 全局 N/DF、排序、分页、详情、上下文合并**之前**替换 `selected` 视图；隔离区间保留缺口。

## 实际产品与消费入口

`delivery-index.json` 为统一交付索引，列出每个产品的精确 bytes / mtime_ns / SHA-256。

| 角色 | 文件 | 用途 |
|---|---|---|
| `members` | `purpose-qualification.jsonl` | 全量逐条记录，流式下载 + 有界批加载 |
| — | `purpose-qualification.sqlite` | 可查询索引（state / family / split / purpose / chunk_id） |
| `accepted_ids` | `accepted-ids.jsonl` | 非空终态 ID 清单 |
| `quarantine_ids` | `quarantine-ids.jsonl` | 隔离 ID 与 `record_sha256` |
| `metadata_only_ids` | `metadata-only-ids.jsonl` | 仅元数据 ID |
| `duplicate_linked_ids` | `duplicate-linked-ids.jsonl` | 关联 ID |

报告：`data-inventory.json`（全库存文件/行/唯一 ID/来源族/角色/版本）、`rights-report.json`（六用途）、`traceability.json`（原件→记录→父文档→片段→训练/评测→索引，18 个活动指针实测 0 处 hash/bytes 不符）、`quality-revision.json`（原文保真/主题/语言/条件/切块/数值标记）、`split-leakage.json`（拆分/去重/评测保留/未测误差）、`evaluation-foundation.json`（R1–R4 工程接口）、`report.json`、`delivery-index.json`、`manifest.json`。

```bash
PY=/opt/anaconda3/envs/raed-agritrust-migration/bin/python

# 重建（必须换新的 run ID；旧 run 不可覆盖）
PYTHONPATH=src "$PY" scripts/data_foundation.py build \
  --root . --config configs/data/data-foundation-20261105-01.json \
  --run-id data-foundation-20261105-XX

# 全量重放校验 + 原子激活
PYTHONPATH=src "$PY" scripts/data_foundation.py verify \
  --manifest data/processed/data-foundation/data-foundation-20261105-01/manifest.json --activate

# 查询 / 下载 / 全量批加载
PYTHONPATH=src "$PY" scripts/data_foundation.py summary
PYTHONPATH=src "$PY" scripts/data_foundation.py query --state accepted_auto --purpose index --limit 10
PYTHONPATH=src "$PY" scripts/data_foundation.py export --role members --out /tmp/foundation.jsonl
PYTHONPATH=src "$PY" scripts/data_foundation.py batches --batch-size 64
```

HTTP（仅 127.0.0.1）：`/api/data-foundation`、`/api/data-foundation-records`、`/api/data-foundation-record`、`/api/data-foundation-report`、`/api/data-foundation-export`。查询/下载均要求 `view` 与当前 manifest SHA-256 一致，版本变化拒绝旧 view，不静默回退。

## R1–R4 状态（严格审计，未改布尔值）

| 项 | 状态 | 依据 |
|---|---|---|
| R1 | 正式合格 0，目标 ≥1,000,000 | 语义质量/实质审核证据不足；`pending_semantic_validation` |
| R2 | Hit@5 / 置信区间 **未测（null）** | 24 dev / 48 test 构造候选、1,080 待标关系、真实专家 qrels 0 |
| R3 | 正式蒸馏 0，接地率 **未测** | `RAED_TEACHER_ENABLED` 未开启、无 provider 调用、无生成回执 |
| R4 | 正式 0 | 460 候选、4 维、农药 0；缺真实领域复核人与双人裁决 |

`evaluation-foundation.json` 只登记**真实存在**的工程接口脚本（检索标注池、查询冻结、复核导入、农药来源包、蒸馏审计、就绪审计），不伪造专家身份、qrels、教师生成或正式计数。

## 明确未测 / 仍缺授权

- 误删率、漏检率、语义重复召回、农业事实准确率、数学语义正确率、语言金标、自动判定误差：全部 `not_measured`。
- 真实领域专家（尤其农药双人复核与分歧裁决）、正式任务书、48GB 单卡、批量付费 API 与数据外发授权：仍缺，保持隔离，未伪造。
- 未开启教师门禁、未改 `.env`、未调用 Ark/DeepSeek、未付费、未外发数据、未新增外部下载。
- dev/test 无放行数据。词面簇清单中的 36 个 `potential_cross_split_members` 已如实登记；实测这 36 个 ID **均不在**本交付的 802,956 行 population 内（词面簇清单覆盖更宽的 962,096 行），因此本交付没有放行任何跨拆分成员。这不等于跨拆分泄漏已被全局测量，语义重复召回仍为 `not_measured`。
- 未锁定模型 tokenizer / packing，不把字符限制写成 token 限制。

## 复现绑定

`configs/data/data-foundation-20261105-01.json` 绑定 7 个冻结输入的 bytes/mtime/SHA-256；`manifest.json` 再绑定全部输入（含两个 manifest 的 15 个输出）、配置、producer 源码与全部 15 个输出。`verify` 逐条重放 802,956 行决策并比对 JSONL、SQLite、四种 ID 清单、报告计数和交付索引。环境：Python 3.13.9，`/opt/anaconda3/envs/raed-agritrust-migration/bin/python`。

## 本轮实测验证（全部退出码 / 结果留在本机日志）

| 检查 | 实测结果 |
|---|---|
| 全量 build | exit 0，90 秒，15 个产物约 4.9 GB |
| 全量 verify + 原子激活 | exit 0，802,956 行逐条重放一致，`active-data-foundation.json` SHA `0b79ce29…` |
| 完整批加载 | 802,956 行 / 12,547 个 batch / 末批 12 行 / 3.971 秒，`count == population` |
| 下载校验 | `accepted_ids` 140,513,472 bytes，复制后 SHA-256 与 manifest 一致 |
| 逐用途查询 | `accepted_auto+index` 699,072；`quarantine+train` 0；`external_teacher=yes` 0；`metadata_only+dev` 38,274 |
| 失败关闭 | 篡改 manifest / 非法分页 / 非法用途 / 旧 view 全部拒绝 |
| 回滚恢复 | 活动指针被篡改为错误 SHA 时 CLI 与 HTTP 同时拒绝；原子恢复后字节完全一致、两者重新可用 |
| 完整回归 | 991 项 unittest，exit 0，OK；`git diff --check` exit 0 |
| HTTP | `/data-foundation`、5 个 API、`/api/data-foundation-export` 流式下载与 SHA 校验全部通过 |
| 候选掩码（真实冻结语料） | `engineering` 1,011,524（不掩码基线）；`agri_candidate` 802,794（= 802,956 − 162）；`math_safe_candidate` 778,757（原 778,915）；`topic_scope_review` 162。`total_length` 同步变化，证明掩码在 N/DF 之前生效。主题隔离 ID 在默认范围的上下文接口被拒绝，在复核范围可读 |
| 严格就绪审计 | `integrity=passed`，退出码 2，正式 R1–R4 未完成（**未改门禁、未改计数**） |

### 本轮修复的真实缺陷

`topic_scope.py` 从 `selection_view` 导入了 `verify`（接收绑定 ref、返回已校验 Path），但同模块后面又定义了 `verify(root, manifest)` 做发布校验，后者遮蔽了前者，导致 `apply_candidate_mask` 把 dict 当路径传入并抛 `TypeError`，看板候选范围返回 503。因 `topic_scope.py` 被 5 个不可变发布版本绑定为冻结证据，**没有改动它**；新增 `src/raed_agritrust/topic_scope_mask.py` 作为带版本的修正适配器，复用同一份冻结 `candidate-flags.sqlite` 与同样的掩码顺序，并补充真正调用掩码实现的回归测试（`tests/test_topic_scope_mask.py`）。`dashboard/candidates.py` 改为使用该适配器，且活动主题指针缺失时明确失败关闭，不回退到未掩码候选。旧的冻结 producer 与历史版本全部保持可验证。
