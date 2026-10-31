# 41 叶并集：工程片段首次跨过一百万

用户可见需求摘要：按项目要求与当前完成情况继续优化处理数据，直到整个课题要求的数据基础完成。本轮不缩小原目标（百万合格 R1、R2 独立命中率、R3 两万条接地蒸馏、R4 五百题含百题农药、学生与 48GB 实测），只把其中可独立、可核验的一段推进到底。

基线 Git HEAD 为 `9d733d9`。本轮起点为已独立审核但未激活的 39 叶视图 981,650 片段；终点为已实际激活并 HTTP 复核的 **41 叶 / 1,011,583 工程片段 / 507,332 父上下文**。这是工程数量首次越过一百万，**不是**合格 R1。

## 一 39 叶视图的激活

39 叶范围视图（`global-selected-39v3-scope-20261030-index`，981,650 片段、39 叶、506,123 父上下文）此前已完成完整闭包、结构范围和独立审核，但未切换指针。本轮先做 CAS 激活：核验审核 `status=passed`、结构排除 ID/字段/块/计数逐项相等、清单与审核 SHA 绑定，再以真实 reader 计算两条中英文 Top5 与两页分页，最后经 `activate()` 换指针并用运行中的只读服务（8767）逐项比对查询、分页、上下文与父归档，隔离成员在 context/parent 两个路由均返回 400。见 `activation-http-proof.json`。

## 二 新增两个许可叶

原 39 叶缺少第 25、26 波 PMC。第 25 波已有经独立核对的 `global-pmc-continuation25-scope-20261030-index`（15,833 片段，607 篇原件，`actual_index_ids_equal_corpus=true`）。第 26 波只有纯词面 index，没有可用于合并的 scope 叶与参考审核，因此按同一 `licensed-article-release-v2` 流程重新发布：

- 基线 40 份语料（39 叶 + 第 25 波 scope 叶），使跨叶精确重复在合并前即被发现；
- 输出 `global-pmc-continuation26-scope-20261031-index`，**14,158 片段**，随后独立重算全部跨度、原件哈希与索引 ID 一致性（`pmc26-scope-reference-audit.json`）。

两个叶合计新增 29,991 片段；并入全局后实际保留 29,962（PMC25 保留 15,804，被全局精确重复吸收 29）。

## 三 41 叶完整闭包与结构范围

| 阶段 | 数量 | 说明 |
|---|---:|---|
| 输入行 | 1,052,512 | 41 叶物理行相加，不可当唯一数 |
| 精确唯一 | 1,052,028 | 精确重复 484 |
| 预审选择 | 1,051,103 | 精确/来源族/group 闭包后 |
| 闭包后 | 1,051,045 | 新增 1 个跨拆分分量，61 成员内 58 个旧活动记录被隔离 |
| 最终范围 | **1,011,583** | 结构排除 39,462 个嵌套表格/图/媒体平铺块 |

全库词面审计实际覆盖 1,051,103 成员：1,049,140 达到 20 特征门槛，1,963 短记录单列；四分区 262,144 桶完整检查 5,735 个半径候选，得到 5,008 条关系，其中 1,014 条存在数值或条件指纹差异；发现 1 个跨拆分分量（58 成员）。独立标量 SimHash/Jaccard 与来源族/group/边闭包全部复算一致，未声称语义或跨语种翻译召回（`semantic_recall=not_measured`）。

结构范围用独立 XML 祖先遍历与显式规范兄弟序号重建，与生产检查的 39,462 个 ID、字段、块和计数完全相同；17,516 个 JATS 父、3,891 个父含 23,233 个嵌套媒体块。

三段产物均经 `audit_selected_index.py` 独立重建全部来源字段、父哈希/跨度、真实物理索引文档与词长、逻辑 JSONL SHA，并以全选择正文计算 BM25 oracle 比对两条真实查询；三次审核 `status=passed`。最终父覆盖 507,332 子跨度全部核对，零拉丁词内切界。

## 四 实际激活与线上复核

CAS 切换后经真实 HTTP 核对：`chunks=1,011,583`、`cohort_count=41`、两页不重叠且与独立 reader 逐条相同、两条查询 ID 与分数逐项相同（容差 1e-10）、上下文与独立 reader 完全一致、父归档字符覆盖完整、隔离成员两路由 400。见 `activation-http-proof.json`。回滚路径已预置但未触发。

## 五 仍未证明的部分（不得据此宣布达标）

- **R1 合格口径未建立**：1,011,583 全部 41 叶的来源用途放行针对 index/download 等已核实范围，但作物、地区、生育期、时效、适用条件五类字段对全部片段仍为显式 `null`；语言继承但未校准。数量门槛已过，事实与条件校准、分块质量规则的分层统计尚未完成，`formal_R1` 仍为 0。
- **R2**：只有实现级 oracle 等价，无独立农业 Hit@5；测试查询与专家相关判定未建立。
- **R3**：真实训练样本 0。`RAED_TEACHER_ENABLED=false`，教师门禁关闭，任何 provider 均不得调用；本地管线与三关过滤器可用，但缺授权与费用决策。
- **R4**：正式题 0。`data/eval/evaluation_set.jsonl` 仍是 2026-10-08 的 500 行开发集，缺 `item_id/context/expert_basis/answerable/source_family/split` 等冻结契约字段，且无真实专家复核；农药 ≥100 题与四维覆盖未建立。
- **R5/R6/R7**：无 48GB 显卡实测、无同规模农业基线、R7 口径仍待 ADR-0001 确认。

## 六 复现入口

```bash
# 发布第 26 波许可 scope 叶并独立审核
PYTHONPATH=src python -u data/interim/selected-41-20261031-01/_consume_pmc26_scope.py
# 41 叶闭包/结构/独立审核（约 1h44m，实际耗时见 _status.json）
PYTHONPATH=src python -u data/interim/selected-41-20261031-01/_run_pipeline.py
# CAS 激活与 HTTP 复核
PYTHONPATH=src python -u data/interim/selected-41-activation-20261031-01/_activate_41.py
# 完整测试
PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src python -m unittest discover -s tests -v
```

运行前须确认目标 run ID 未被占用；所有既有 ID 拒绝覆盖。首次启动曾被会话回收，未产生任何配置/视图/**清单**输出；其启动记录与 29MB 半成品 `selection.sqlite` 归档在 `data/interim/selected-41-20261031-01/_aborted-launch-0{1,2}/`，随后以同一不可变 ID 干净重启，详见该目录 `_note.json`。

## 七 下一轮入口

1. 逐用途权利与条件字段补齐：对 1,011,583 片段做可复核的作物/地区/生育期/时效抽取或显式缺失原因分层，形成 `data_quality_report` 与 `rights_report`。
2. R4 冻结契约与题源：先把 500 行开发集逐条分类为保留/重写/隔离，再以真实证据生成待审包，标注 `teacher_pending_expert`，不伪造专家签认。
3. R3 依赖决策：教师门禁开启与费用上限需用户明确授权，否则只能交付 mock 与本地三关验证。
4. R2：以独立专家相关判定建立可答测试查询，固定检索参数后单独测 Hit@5/Recall@5/nDCG。
