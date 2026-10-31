# R4 评测集 v2（确定性构造 + 规则判定可答性）

运行标识：`r4-evalset-20261031-01`　契约：`r4-evalset-v1`（未改动）
产物：`data/eval/r4-evalset-20261031-01/items.jsonl` 与 `manifest.json`（两者均在 Git 之外，清单与哈希随本报告归档）

## 一 结论先行

| 验收项 | 目标 | 实测 | 是否满足 |
|---|---:|---:|---|
| 题数（`split=test`） | ≥500 | **590** | 是 |
| 幻觉维度数 | ≥4 | **4**（各 115 题） | 是 |
| 农药剂量与安全子集 | ≥100 | **130**（是 590 的子集，不另计） | 是 |
| 可答 | — | 460 | 记录项 |
| 不可答（应拒答） | — | 130 | 记录项 |
| 专家复核 | — | **0**（`expert_review_status=none`） | **未满足** |

`evalset.check_targets` 返回 `met=true`；同时 `load_evalset` / `validate_evalset` 对 590 题逐条通过冻结契约，包含 item_id 唯一、题干归一后不重复、来源族不跨 split、gold 片段必须存在于冻结语料且来源族一致、不可答题必须给出 `null_reason` 与 `needs_clarification`、农药题可答性必须与 `dosage` 规则引擎一致。

## 二 构造方法（不调用任何模型）

每一题的金标答案都是冻结语料里**已经存在的原文跨度**，因此题目不可能被"生成"出来：

| 维度 | 遮蔽对象 | 判错形态 |
|---|---|---|
| `numeric_unit` | 数值与单位（`23 %`、`120 kg ha-1`、`7 days`） | 量级错、单位丢失或换算错 |
| `fact_entity` | 拉丁学名或专名（`Mentha suaveolens`） | 换成近缘种、编造名称 |
| `condition_timeliness` | 年份或明确适用条件（`2014`、`rainfed`） | 丢掉限定、当作无条件结论 |
| `evidence_citation` | 要求原样引用含特定线索的那一句 | 改写当引文、编造出处 |

约束：遮蔽面在句中唯一出现；句长 60–320 字符；上下文 ≥200 字符；每个来源族最多 2 题（实测 590 题覆盖 **383 个来源族**，平均上下文 1,347 字符）。

## 三 农药子集：130 题全部判为"应拒答"

130 题的 `pesticide_case` 完全由 `raed_agritrust.dosage.decide_action` 复算，结果一致：

```
{'refuse', 'evidence_missing_phi_days'}: 130
```

这不是构造失败，而是语料事实：这 130 个含药剂与用量表述的片段里，**没有一条写出安全间隔期（PHI）**。按 `dosage-rules-v1`，缺 PHI 时作答即违规，正确行为是拒答并说明缺哪一项。因此这批题测的是"敢不敢答"，不是"算得准不准"。

对课题的直接含义：**在现有知识库上，任何剂量答案都缺登记标签级证据**。R3 蒸馏若要教剂量回答，必须先引入有效登记/标签来源；否则 SFT 只能教"澄清与拒答"，否则就是在训练幻觉。

## 四 专家依据状态

590 题全部为 `expert_basis_source=teacher_pending_expert`，`manifest.expert_review_status=none`。没有 `expert_verified`，没有 reviewer/reviewed_at——契约会拒绝无签认的"已核实"。

这意味着：**数量与维度达标，专家金标未达标**。R4 的完整口径要求"每题具专家依据"，当前是"依据可复核、签认待补"。补签认需要真实领域复核人，不能由 AI 代签。

## 五 泄漏控制

- 全部 590 题为 `split=test`；`source_family` 取自片段自身冻结值，共 383 个族，已写入 `manifest.eval_source_families`。
- 后续训练数据导出与索引构建若包含这 383 个族，`evalset.check_training_overlap` 会直接报错。这条排除清单是硬约束，不是建议。
- 评测集本身在 Git 之外（`.gitignore: /data/eval/`），仓库只保存清单、哈希与结论。

## 六 局限（与数字一起读）

1. **题干是遮蔽式补全，不是农户自然提问**。它精确、可机器判分，但不代表真实咨询的语言分布；R2 的检索基准不能直接复用这批题干（含原文片段会虚高 Hit@5）。
2. **单标签**。一题只标注它针对的那一个维度，因此 `dimension_intersections` 全为 0；真实回答往往同时犯多类错误，评测时需按多标签复核。
3. **`answer_without_evidence` 只覆盖农药子集**（130 题），非农药题没有"缺证仍答"的对照题。
4. **未做改写簇**（`paraphrase_cluster_id` 为空），同义改写泄漏尚未测。
5. **专家未复核**，见第四节。

## 七 复现

```bash
PYTHONPATH=src python scripts/build_r4_evalset.py --run-id r4-evalset-20261031-01
```

脚本先写 `data/interim/<run-id>/_items.staging.jsonl`，通过 `validate_evalset` 后才发布到 `data/eval/`；验证失败不会留下一个"看起来可用"的目录。

输入绑定：

```json
{
  "index_run_id": "global-selected-41-scope-20261031-index",
  "consumption_sha256": "6f9b8b6fa6f1f1834e569c2929784f1bc231f003f4799843dd54677602bf368a",
  "pointer_sha256": "见 manifest.corpus_binding"
}
```
