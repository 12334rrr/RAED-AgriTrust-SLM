# 检索评测协议 v1（冻结）

协议版本：`retrieval-eval-v1`。冻结日期：2026-10-05（Asia/Shanghai）。
实现位置：`src/raed_agritrust/evaluation.py`、`src/raed_agritrust/metrics.py`。

本文件定义“检索阶段”的指标口径、数据契约与防泄漏规则。它对应课题要求 R2（咨询问题 Top-5 检索相关片段命中率 ≥85%），并为本项目后续所有 dense / BM25 / hybrid / rerank 消融提供同一比较基准。

**冻结的含义**：一旦某次实验用于对外报告，其口径不得事后更改。任何口径变更都必须新建版本号（如 `retrieval-eval-v2`），并同时保留 v1 结果以便对照。修改实现而不改版本号，会使历史报告失去可比性。

本协议不覆盖答案正确率、证据接地率、农药安全违规率或幻觉指标；那些属于蒸馏与评测阶段，见 `docs/requirements.md`。

## 1. 指标定义

以下定义与 `metrics.py` 中的实现逐条对应，报告中出现同名指标即表示该定义。

| 指标 | 定义 | 说明 |
|---|---|---|
| `hit@k` | 前 k 个结果中**至少一个**相关则为 1.0，否则 0.0 | **每查询指示量**，不是前 k 中相关片段的比例 |
| `recall@k` | `\|相关集 ∩ 前k\| / \|相关集\|` | 相关集为空时未定义，实现直接报错而非返回 0 |
| `precision@k` | `\|相关集 ∩ 前k\| / min(k, 返回条数)` | 返回为空时为 0.0 |
| `mrr@k` | 前 k 中第一个相关结果的排名倒数，无则为 0.0 | |
| `ndcg@k` | 分级相关度，增益 `2^rel - 1`，折扣 `log2(位次+1)`；理想排序按增益降序截断至 k | 理想增益为 0 时返回 0.0 |

**R2 的验收量是 `hit@5` 在可答查询上的宏平均**，即 `mean(hit_at_k(q, 5) for q in 可答查询)`。

**重复片段的处理**：协议中 recall 与 precision 的分子写作集合交，因此同一 `chunk_id` 在前 k 中重复出现时只按**首次出现**计一次，`recall@k` 与 `ndcg@k` 不会因重复而超过自然上界。评测 harness 对返回重复 `chunk_id` 的检索器直接报错，而不是静默去重——重复候选属于检索器缺陷，掩盖它会让排序质量问题以指标失真的形式漏到下游。此条为对协议原文的实现澄清，不改变已定义的口径。

调研报告已经指出该指标容易被误读，这里再明确一次：**Hit@5 不是“前 5 条里有多少条相关”**。前 5 条中有 5 条相关与前 5 条中有 1 条相关，Hit@5 都是 1.0。后一种含义对应 `precision@5`，两者不得混用同一名称上报。

`ndcg@k` 使用分级相关度，因此 `qrels` 中的 `relevance` 取整数等级（示例夹具使用 0/1/2）。等级含义必须在数据卡中写明，不能事后重新解释。

## 2. 分母规则

- **可答查询**（`answerable: true`）构成 `hit@k`、`recall@k`、`precision@k`、`mrr@k`、`ndcg@k` 的分母。
- **不可答查询**（`answerable: false`）**不计入任何检索指标的分母**。课题要求明确：无可用证据的问题属于澄清或拒答场景，不是检索失败。把这类问题算作未命中会同时惩罚一个正确的拒答行为，并使 Hit@5 失去意义。
- 不可答查询单独统计“是否仍返回了候选片段”（`returned_any`）。该计数用于观察检索器在无证据时是否过度自信，**不参与验收判定**，也不得被表述为准确率。
- 报告必须同时给出可答/不可答数量与 `qrels` 行数，避免读者无法判断分母。

## 3. 防泄漏规则（实现为硬性检查）

以下任一情形，`evaluate` / `load_dataset` 直接抛出 `EvaluationError`，不产生报告：

1. 评测查询的 `split` 不是 `test`。评测查询集必须是冻结的测试集。
2. 任一 `qrels` 指向的片段，其所属文档的 `split` 不是 `test`。**这是核心防泄漏闸门**：相关判定不得指向曾用于调参或训练的语料。
3. 同一 `doc_id` 的片段跨多个 `split`。拆分单位是来源族/文档，不是片段。
4. `qrels` 指向语料中不存在的 `chunk_id`，或指向查询集中不存在的 `query_id`。
5. 可答查询没有任何相关判定；不可答查询带有相关判定。
6. 语料或查询集存在重复 ID。
7. 语料为空或查询集为空。

此外，语料清单若声明 `synthetic: true`，报告范围被强制为 `harness_validation`；把合成夹具标为 `experiment` 会直接报错。这一条防止夹具上的冒烟数字被当作研究结论。

## 4. 数据契约

三个 JSONL 文件，每行一个 JSON 对象，UTF-8，LF 换行。

`retrieval-corpus.jsonl`：

```text
chunk_id   str   形如 "<doc_id>#c<NNN>"
doc_id     str   形如 "doc<NNN>"
text       str   片段正文
split      str   "train" | "dev" | "test"，按文档整体分配
source_id  str   来源标识，须能回到授权台账
title_path list  标题路径
position   obj   {"section": int, "paragraph": int}
```

`retrieval-queries.jsonl`：

```text
query_id   str
question   str
split      str   评测集恒为 "test"
answerable bool
crop       str | null
region     str | null
notes      str
```

`retrieval-qrels.jsonl`：

```text
query_id   str
chunk_id   str   必须存在于语料且属于 test split
relevance  int   分级相关度，等级含义写在数据卡
```

## 5. 报告要求

报告是 JSON，至少包含：`protocol_version`、`result_scope`、`synthetic_corpus`、`dataset` 计数、`k_values`、`primary_k`、`tokenizer_id`、每个检索器的 `retriever_id` 与指标、`config_sha256`、`git_sha`、`limitations`。

- `result_scope` 取 `harness_validation` 或 `experiment`。前者只用于验证代码路径，**不得作为研究结果上报**。
- `tokenizer_id` 必须记录。分词方案变化会改变 BM25 结果，不记录就无法复现。
- `config_sha256` 是配置字典的规范化哈希，用于确认两次运行使用同一配置。
- `git_sha` 记录代码版本；工作区有未提交改动时该字段不足以证明代码状态，实验清单须另行记录 dirty diff。
- 报告**不含**时间戳字段时即为逐字节可复现；`--generated-at` 显式传入才会写入。

## 6. 置信区间

`bootstrap_mean_ci` 使用固定种子的百分位 bootstrap（默认 `seed=42`、`iterations=2000`），对 `hit@5` 与 `ndcg@5` 给出区间。`paired_bootstrap_delta` 给出配对差值的区间。

三点必须如实说明：

1. 区间是**估计区间，不是显著性检验**，`paired_bootstrap_delta` 不产生 p 值。
2. 课题给出的是点指标；是否要求区间下界过线由验收方确定，本协议不擅自加码。
3. 区间宽度直接反映查询集规模。示例夹具只有 16 条可答查询，区间会非常宽；**夹具上的区间没有统计意义**，只是机制验证。

## 7. v1 明确不包含的内容

- dense 检索的真实基线：BGE-M3 权重 revision 尚未锁定、尚未下载（见 `docs/compliance/model-fetch.md`）。`retrieval.py` 已提供 `VectorIndex` / `DenseRetriever` 与 `embedding.py` 适配器，但 v1 报告不得声称已跑过真实 dense 结果。
- rerank 阶段：需先有 reranker 权重与许可。
- 答案级指标、接地率、农药安全：属于蒸馏与评测阶段。
- 百万片段规模压测：当前仅有夹具与基线实现，规模结论须来自真实快照压测。

## 8. 变更控制

提出变更时，在 `docs/adr/` 新增 ADR，说明触发问题、影响的历史结果、以及新旧口径能否并列比较。不要直接编辑本文件来改变口径。
