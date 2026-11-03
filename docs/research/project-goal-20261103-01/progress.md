# 持续项目总目标与本轮进展

2026-11-03。基线HEAD f54df2b。用户明确要求将项目完成设置为总目标，持续推进到完成；已创建active目标，范围为requirements.md中的R1–R9，不仅是某个脚本或一批数据。没有把候选量/模拟测试改成验收证据。

## 本轮实际完成

1. 新增teacher_budget.py：SQLite持久事务预算与逐请求预留，币种/金额/次数上限固定；金额以整数微货币单位记录。成功请求可在重开数据库后读缓存，同ID不同内容/模型/费率拒绝；中断保留reservation，超时记uncertain并保守占用预算，不自动重发。超出预估的实际费用如实入账并阻止后续超预算调用。权限或门禁失败发生在预留/调用前，无fallback路径可绕过。此组件仅供单次HTTP transport，不连接旧客户端隐藏重试；旧教师适配器的usage、真实费率及每次HTTP尝试接入仍待完成，不宣称已完成计费集成。
2. 实际本地mock重启运行：transport只被调用1次，成功结果重启后相同，账本仅1条；12微单位为合成测试数，真实API请求0、真实费用0。8项负例/恢复测试通过，含超时、未结算、预算不足、权限失败、实际超额、两连接竞争。
3. 修复用途审核器只追现代input链的遗漏，新增对旧inputs.consumption和inputs.v2_ledger的hash绑定追溯。41/41批解析到41份台账；全台账23,780条记录（并非全部属于活动片段），外发放行19、train/distill各26；其他用途详见rights-summary.json。不能将台账记录数作为片段资格。
4. 对活动旧库225,819条逐条核对selected行签名和物理语料hash，按本轮解析的三用途记录关联：22,632非train，186,267属于普通QA/基准排除信号，16,920仍需内容、来源许可范围与安全审查，未作为正式蒸馏输入。原文未外发；逐chunk资格结论未提升，正式R3仍0。

完整726测试通过，定向预算8项、旧台账链2项通过；本轮无新增依赖、无外部下载、无原件或活动指针改动。报告来源为本地冻结清单和实际脚本输出，无新互联网事实结论。

## 验收状态

| 项 | 当前状态 |
|---|---|
| R1 | 1,011,583工程片段，正式资格未证明 |
| R2 | 独立Hit@5及区间未测；24开发查询候选池不作为验收 |
| R3 | 正式0，接地率/区间未测；本轮增加预算基础组件和16,920待审输入关联 |
| R4 | 候选590/4维/130农药，正式专家题0 |
| R5 | ≤14B模型与真实单卡48GB验收未测 |
| R6 | 同规模底座准确率提升未测 |
| R7 | 原文歧义依ADR-0001未决，效果未测 |
| R8 | 模型/报告/专利申请/论文发表正式成果证据未齐 |
| R9 | 按两年/4万元约束继续管理；真实立项日期与到账未核实 |

总目标保持active，不以本轮提交作为完成。下一执行入口：审查16,920条待审输入的来源范围与内容类型；补真正训练契约及三关/专家校准；将单次教师传输usage/价格/重试接入持久预算；并继续R1质量、有效农药标签、独立qrels和训练资源准备。当前已有240条试点授权保留，不能误称完全无授权；实际门禁及逐用途权利仍单独核验。用户允许自主采用方法不等于第三方授予数据许可、专家已签认或验收已通过。

## 复现

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests -p test_teacher_budget.py -v
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests -p test_purpose_ledger_resolution.py -v
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/audit_active_purpose_rights.py --run-id rights-review-20261103-02
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python data/interim/project-goal-20261103-01/_budget_smoke.py
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python data/interim/project-goal-20261103-01/_map_legacy.py
PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests -v
```

以上实际执行；审核新运行需另用run ID，mock演示拒绝覆盖已有数据库。日志在data/interim/project-goal-20261103-01/_tests-final.log，研究探针与SQLite留本地。外部服务尚未接入此预算账本，无进行中的付费任务。大量待办不构成blocked，继续执行可独立工作。
