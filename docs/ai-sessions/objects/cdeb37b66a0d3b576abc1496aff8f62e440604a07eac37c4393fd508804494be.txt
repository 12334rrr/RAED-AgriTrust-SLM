# 2026-10-06 R4 剂量规则引擎、评测集契约与三重过滤

时间基准：Asia/Shanghai。范围：本聊天中可见用户消息的原文、AI 决策、实际命令与结果。用户未提供客户端正式导出。

## 可见用户请求

> 根据以上的提示词 先下载数据 后续再按照论文中的方法自己使用大模型处理 进行出题 此外在claude.md中增加要求优先使用火山引擎进行调用 deepseek的api进行兜底使用 先下载数据生成100个问题尽心测试 将整个路跑通

> 继续完成

> 继续完成（附 workflow-authoring skill）

AI 的理解：上一轮已完成下载、核验、台账、Ark provider、100 题生成。本轮继续执行 `prompts/DATASET_BENCHMARK_PROMPT.zh-CN.md` 的**步骤 4**（R4 评测集、三重过滤、规则模块）与步骤 5 尾项（参数落 configs/），即验收清单中尚未勾选的两项。

## 开工侦察（本轮关键事实）

- **全部 96 条已登记来源均为 `quarantine`，零放行**（三份 dated manifest 9+11+68，加 example 1）。这决定了 R4 的 gold 证据不能来自"已放行来源"。
- 六用途（`download/index/train/distill/redistribute/external_teacher`）中**没有"评测"用途**——提示词早已标记的待决策项，本轮**未静默映射**，在协议中如实记录。
- `docs/adr/` 已有 0001–0003，0004 可用。
- `dosage.py`/`evalset.py`/`filters.py` 均不存在，全部新建。

## 设计与评审（工作流）

启动 19 代理工作流（6 读者 → 3 独立设计 → 9 评审 → 1 综合，1,161,695 subagent tokens，2,498 秒，0 错误）：

- **读者**测绘 `evaluation.py`/`sources.py`/`evidence.py`/`metrics.py`/`cli.py`/`text.py`/`retrieval.py`/协议文档/配置/脚本/卫生测试的精确契约。
- **设计**按"规则优先 / 管线优先 / 诚实优先"三个角度独立产出。
- **评审**按三个透镜各评一次（对抗性找算术错误、逐条核对 R4 字面要求、Windows 零依赖可实施性）。
- **综合**定稿，并修掉评审点名的缺陷。

工作流交付的核心结论：**以现有授权，run 的诚实产出是 0 条实验级条目**，只能以 `harness_validation` 范围交付规则引擎+闸门+合成夹具闭环。这与 CLAUDE.md「不得将设计值或尚未执行的结果写成已完成」一致，AI 采纳。

AI 另外发现并修正了设计稿本身的一处**算术错误**：§3 的示例「有效成分30克/亩 vs 制剂30克/亩（10%含量）→ 一致」不成立——10% 制剂 30 克/亩含有效成分仅 3 克/亩，二者实为冲突。按公式 `ai = product × content_fraction` 实现正确版本，并写成测试 `test_a_mismatched_active_against_product_conflicts` 防止错误版本回流。

## 实现

| 文件 | 内容 |
|---|---|
| `src/raed_agritrust/dosage.py` | `dosage-rules-v1`：单位表（含 1斤=500g、1两=50g）、九条换算规则、比较语义、十三条决策表 |
| `src/raed_agritrust/evalset.py` | `r4-evalset-v1` 条目契约与全部闸门 |
| `src/raed_agritrust/filters.py` | `three-way-filter-v1` 三重过滤，全部阻断判定为规则 |
| `configs/eval-set.json` | 目标、配额、过滤阈值、拆分、教师与费用上限 |
| `docs/protocols/r4-evalset-protocol.md` | 冻结协议 |
| `docs/adr/0004-r4-evalset-pipeline.md` | 新建协议理由；显式记录以 `Fraction` 实现 architecture.md 的"Decimal 单位规则"处方 |
| `tests/test_dosage.py` `test_evalset.py` `test_filters.py` | 新增测试；`test_repo_hygiene.py` 追加必需跟踪文件 |

### 实现中 AI 自查发现并修复的真实缺陷

1. **区间经非线性换算时按低端缩放是错的**：`800~1000倍` 折算成百分比是 `[100/1001, 100/801] ≈ [0.09990%, 0.12484%]`，含 0.1%；按低端×比例会得到 `[0.12484%, 0.15605%]`，把一致判成冲突。改为区间两端分别换算并重排。
2. **`match.group("unit")` 对稀释模式抛 `IndexError`**（该模式无 unit 组），导致所有"倍"解析失败。
3. **`g/L`、拌种用量的复合单位未拼回**，单位表查不到。
4. **`per_seed_mass` 不要求字面 100**，把 `3g/kg` 误判为拌种用量（差 100 倍）。
5. **NFKC 折叠后全角逗号变 ASCII 逗号**，而排除类只写了全角形式，导致 `每公顷施用两次，每次30克` 跨句误配。改为列出折叠后的形式。
6. **主体词共现检查可被"每亩"满足**，加停用词表，使 `稻飞虱45克` 不会因证据里的 `二化螟45克` 而通过。
7. **相似簇比对以原题问句为基准无效**（问句通常不含剂量），改为与簇内金标答案比对。

### 关键设计决定

- **剂量算术用 `fractions.Fraction`**，不用 `Decimal`：稀释约定使制剂占比恒为 `1/(N+1)`，800 倍即 100/801，是无限循环小数；`Decimal` 必须选精度，任何精度都会改变区间比较边界。已在 ADR-0004 记录这一对 architecture.md 处方的显式偏离。
- **容差以字符串分数存储**：`Fraction(0.01) ≠ Fraction(1,100)`，浮点字面量会改变判定。
- **不可比即不可比**：无规则换算路径时返回 `incomparable`，绝不返回 `consistent`。
- **拒绝而非补全**：缺亩用水量/含量/密度时抛错，不设"通常30升/亩"默认值。
- **专家依据不得编造**：无来源放行时合法取值只有 `benchmark_reference` 与 `teacher_pending_expert`；声称 `expert_verified` 必须带 `reviewer`+`reviewed_at`。
- **可答性由规则引擎派生**：`answerable_source` 白名单只有 `rule_engine`/`manual_adjudication`，教师自报仅存审计字段。
- **LLM 判定永不决定 pass/fail**：judge/教师输出只进 `Verdict.signals`。

## 测试

**331 项通过**（本轮从 196 → 331，新增 135 项），全部 unittest、零运行依赖：

```
Ran 331 tests in 3.526s
OK
```

`verify-all` 通过（7 份会话清单、22 份快照）；`sources-check` 对基准台账 0 错误。

## 限制与未完成

- **冻结集中实验级条目为 0**：96 条来源全 quarantine，无 gold 证据可依。R4 的达成主张（≥500 条、≥100 农药条、接地率）悬置于来源放行与专家复核之后。
- **`expert_verified` 子集为空**：教师生成条目一律标 `teacher_pending_expert`，不得包装。
- **未实现**：`scripts/build_eval_set.py` 五阶段管线、`evalset-check`/`dose-check`/`r4-answer-eval` CLI 子命令、`answer_metrics.py` 九指标、`hallucination_eval.py` 报告层、合成夹具。协议与契约已冻结，这些是下一轮的实现对象。
- **待领域专家签认三项**：666.7 仅作显示舍入；稀释约定 `product:water`（100/(N+1)%）；稀释内比在本版显式缺席。
- **待决策**：评测用途在六用途字段中的映射方式（当前无对应用途，未静默映射）；LIVED 完整版授权；Ark/DeepSeek 条款审阅。

## 复现入口

```powershell
$env:PYTHONPATH = 'src'
python -m unittest discover -s tests -v
python -m raed_agritrust.cli verify-all --root .
python -m raed_agritrust.cli sources-check --ledger data/manifests/sources.benchmarks-2026-10-06.json
```
