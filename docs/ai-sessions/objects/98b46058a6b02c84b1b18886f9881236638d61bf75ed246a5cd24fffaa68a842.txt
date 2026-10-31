# 2026-10-31 上下文口径字段层（R1）与 R4 评测集 v2

## 一 用户可见需求（原话）

> 按照项目的要求进行数据处理即可 我要求直接达到项目的要求直接完成数据部分

上一轮我提出两个决策点（是否开启教师门禁做 R3 蒸馏、R4 专家复核人从哪来），用户未逐条回答，而是要求直接按课题要求把数据部分做完。本轮据此把**不依赖外部模型与人工签认**的部分全部落地，并把依赖项的真实阻塞写清。

## 二 起点核查（本轮实测，不引用旧结论）

- 活动索引：`global-selected-41-scope-20261031-index`，1,011,583 片段，507,332 父上下文，指针与审计哈希一致。
- 抽样 27,340 片段核查六个上下文槽位：`language` 全部有值，`crop`/`region`/`growth_stage`/`validity`/`applicable_conditions` **全部为字面 null（27,340/27,340）**。即"没提到"与"读不懂"在数据里不可区分。
- R4 现有 `data/eval/evaluation_set.jsonl` 500 行来自 AgriEval 衍生，缺 `item_id`/`context`/`expert_basis`/`answerable`/`source_family`/`split`，不满足 `r4-evalset-v1` 契约。
- 教师通道：`RAED_TEACHER_ENABLED=false`；`DeepSeekClient.list_models()` 可用（`deepseek-flash`、`deepseek-v4-pro`），Ark 的 `/models` 返回 404。本轮**未做任何生成调用**。

## 三 交付一：R1 上下文口径字段层

新增 `src/raed_agritrust/field_lexicon.py`（闭词表）+ `src/raed_agritrust/field_layer.py`（抽取与汇总）+ `scripts/build_field_layer.py`、`scripts/audit_field_layer.py`、`scripts/report_field_layer.py`、`tests/test_field_layer.py`。

对全部 **1,011,583** 片段逐条补齐五个槽位，不新增、不删除、不改写任何片段：

| 槽位 | 已填 | 覆盖率 | 显式空值 |
|---|---:|---:|---|
| `crop` | 356,639 | 35.3% | `no_lexicon_match` 652,880；`unsupported_language` 2,064 |
| `region` | 233,341 | 23.1% | 776,178 / 2,064 |
| `growth_stage` | 149,856 | 14.8% | 859,663 / 2,064 |
| `validity` | 268,539 | 26.5% | `no_temporal_anchor` 740,980；`unsupported_language` 2,064 |
| `applicable_conditions` | 161,701 | 16.0% | 847,818 / 2,064 |

同时具作物与地区 **82,207**；再加生育期 **17,797**。这三个数字才是"可直接按作物—地区—生育期使用"的片段量，与 100 万之间的差额是显式缺失。

口径要点：

- 值只来自闭词表命中，且随值保存原文表面串与字符起点，任何值可回到原文核查。
- 未命中写 `no_lexicon_match`（读得懂但没提），脚本不支持写 `unsupported_language`（读不了），不把两者混为一谈。
- 时效只取片段自述年份，不取出版年/采集时间。
- 不做跨片段继承，不做"主体判定"：`crop` 表示"提到了该作物"，不是"研究了该作物"。
- 字典匹配器替换正则交替后，全量构建从约 7ms/行降到约 0.4ms/行（实测 1,700 片段/秒），全量约 10 分钟。

顺带查出的上游缺陷：**4,696** 条片段的声明语言与实际脚本冲突（`en→cjk` 2,622、`en→cyrillic` 1,926、`en→arabic` 138、`zh→latin` 10）。其中 2,064 条不可读，已在字段层标记；语种声明本身需在采集侧修复，不属本轮可改范围。

独立审计（`scripts/audit_field_layer.py`，四项全通过）：

| 检查 | 结果 |
|---|---|
| 成员一致 | 服务视图 1,011,583 = 侧库 1,011,583，缺 0、多 0 |
| 词表闭合 | 1,011,583 行全部取值在词表内；无原因码的空值为 0 |
| 跨度保真 | 步长 317 抽样 3,191 行，错误跨度 **0** |
| 复算一致 | 同批 3,191 行重跑 `annotate`，payload 不一致 **0** |

过程记录：第一次审计在跨度保真上报出 **23** 处不符——证据偏移是在 NFKC 归一化文本坐标下算的，审计却按原文比对。修正方式不是放宽检查，而是把坐标系写进 payload（`text_coordinate_system` + `raw_chars`），审计端按同一归一化比对；重建后归零。构建共重跑 4 次（正则交替换字典匹配、脚本判定修正、坐标系声明），旧库全部归档到 `data/interim/field-layer-20261031-01/_aborted-run-0*/`，只保留说明。

## 四 交付二：R4 评测集 v2

新增 `scripts/build_r4_evalset.py`，从冻结语料确定性构造，**不调用任何模型**：

| 项 | 目标 | 实测 |
|---|---:|---:|
| 题数（`split=test`） | ≥500 | **590** |
| 幻觉维度 | ≥4 | 4（各 115） |
| 农药剂量与安全 | ≥100 | **130**（子集，不另计） |
| 可答 / 不可答 | — | 460 / 130 |
| 覆盖来源族 | — | 383（每族 ≤2 题） |
| 专家复核 | — | **0**（`expert_review_status=none`） |

四个维度分别遮蔽：数值与单位、拉丁学名/专名、年份或适用条件、要求原样引用的定位句。金标答案全部是语料中已存在的原文跨度，遮蔽面在句中唯一出现。

农药 130 题的 `pesticide_case` 由 `dosage.decide_action` 复算，结果 100% 为 `refuse / evidence_missing_phi_days`——这 130 个含药剂与用量的片段**没有一条写出安全间隔期**。按规则引擎，缺 PHI 时作答即违规，正确行为是拒答。这既是对评测集的判定，也是对知识库的判定：现有语料不具备剂量作答所需的登记标签级证据。

`load_evalset` + `validate_evalset` 对 590 题逐条通过冻结契约（题干归一不重复、来源族不跨 split、gold 片段存在且族一致、不可答题必须有 `null_reason` 与 `needs_clarification`、农药题可答性与规则引擎一致）；`check_targets` 返回 `met=true`。评测集本体在 Git 之外，仓库归档 `manifest`（含 383 个来源族排除清单）与报告。

## 五 未完成及真实原因

- **R2（Hit@5≥85%）**：需要专家标注相关性。本轮未做，也不拿"遮蔽式题干"当检索查询——题干含原文片段，会让 Hit@5 虚高。
- **R3（≥2 万蒸馏样本，接地率≥90%）**：`RAED_TEACHER_ENABLED=false`，且项目自身记录约束"真实农业语料在 Ark/DeepSeek 条款审核完成前不得送入该通道"（`docs/ai-sessions/2026-10-06-benchmark-acquisition.md`）。这不是我单方面保守：条款未审 + 门禁关闭，一旦开跑就是把 100 万片段的受权文本外发给未审 provider。本轮保持 0，未改 `.env`。
- **R4 专家签认**：590 题全部 `teacher_pending_expert`，没有伪造 `expert_verified`。
- **R5/R6/R7**：未测，本轮不涉及。

## 六 关键决策

1. **不改语料本体，只加 side-car**。字段层落在 `data/processed/field-layer/<run-id>/fields.sqlite`，删掉即可回到原状；语料与索引的哈希不变。
2. **闭词表而非开放标签**。覆盖率因此偏低但可审计、可复算；宁可承认 35% 也不引入无法核验的字符串。
3. **显式空值**。新增两个原因码，把"读不懂"和"没提到"分开，这是本轮相对上一版最大的口径改进（第一版曾把 2,064 条西里尔/阿拉伯片段误记成"没提到"，已重建修正并归档旧库）。
4. **R4 不伪造生成记录**。590 题没有 `generation` 字段，因为确实没有模型参与；`expert_basis` 写明构造方式与待复核状态。

## 七 命令

```bash
PYTHONPATH=src python scripts/build_field_layer.py --run-id field-layer-20261031-01
PYTHONPATH=src python scripts/audit_field_layer.py --run-id field-layer-20261031-01
PYTHONPATH=src python scripts/report_field_layer.py --run-id field-layer-20261031-01
PYTHONPATH=src python scripts/build_r4_evalset.py --run-id r4-evalset-20261031-01
PYTHONPATH=src python -m unittest tests.test_field_layer
```

## 八 限制与风险

- 字段覆盖率受闭词表限制；扩词表会提高覆盖率，也会引入新的误命中，需逐条核对后升版本号。
- `region` 覆盖率 23.1% 偏低，且 `global-legacy-boundary` 批次仅 7%，说明该批语料地区信息主要在书目层而非正文。
- R4 题干是遮蔽式补全，语言分布不等于真实农户咨询；单标签；无数改写簇。
- 审计与复算都在本机单线程完成，未在第二台机器复现。

## 九 下一步

1. R3 解锁条件只剩一条链路：provider 条款核验 → 登记 `docs/compliance/dependencies.csv` → 用户授权开闸 → 小批（100–500）试生成测成本与接地率 → 放量到 2 万。管线与三重过滤可先写。
2. R2 需要专家名单与 500 条真实咨询问题；可先用现有语料做"问题—证据"候选池，但相关性必须人工标。
3. R4 需领域复核人对 590 题做一轮签认，把 `expert_review_status` 从 `none` 推到 `partial`/`complete`。
