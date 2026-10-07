# 数据是否足够与全量清洗统一格式会话

日期：2026-10-08，Asia/Shanghai。Git基线：b72ec62。范围：可见交互整理及本轮实际审计/提示词产物，非客户端完整聊天导出。

## 用户原话

> 目前的数据量是否够用 满足项目的要求 如果够 给出一份详细的提示词用于数据清洗 将所有的数据变成满足需求的统一的格式用于后续的测试以及训练

## 决策与实际发现

完整读取AGENTS.md/CLAUDE.md、requirements、会话协议、README/architecture及新首批报告、代码和冻结协议。保留已有首批实现和用户目录，不将上一轮“首批未执行”继续当当前状态。

重新逐行读取全部1,467,234旧KB候选及20,000首批流水。结论为原始规模可开始全量清洗与试验，正式R1/R3/R4仍未满足；格式转换不能创造使用权利、独立证据和专家签认。

首批6,573候选行、3,242待审、10,185拒绝，数量守恒通过。候选对应10,284个chunk，正文精确不同10,170；全部10,304包含20个拒绝记录chunk。记录ID重复14次（benchmark_qa），chunk ID重复7次，故新独立审计最终退出2。初次脚本把质量守恒与唯一性合并，已拆开并重跑最终聚合报告。

旧KB Mxode253,039行仍有问=id/答=prompt，原始抽查20/20复现；首批正确读取不代表旧全量构建器和旧KB修好。全部来源gate正式批准仍为0；首批formal_distill=2,081由硬编码权益计算，没有实际来源gate/三关，不能计R3。现有评测500行、497归一化不同问题，citation文本匹配100/100已改善，但loader缺item_id、专家0和测试QA泄漏仍在。

原始AGRIS4,349,040记录开始标记/1,242XML、网页8,203唯一快照和QA池24,325引用首批库存，不声称本轮重新语义解析全体原文件。Mxode927,864行由本轮Parquet元数据复核。不同加工层不累加，首批分层通过率未作无权重全量外推。

## 实际命令与验证

```powershell
& 'G:\Languages\Anaconda\Anaconda\python.exe' scripts/audit_data_readiness.py --as-of 2026-10-08 --out docs/research/2026-10-08-data-unification-readiness.audit.json
python scripts/audit_first_batch_readiness.py --as-of 2026-10-08 --run-dir data/quarantine/first-batch/fb-20261007-a02be4f --out docs/research/2026-10-08-first-batch-readiness.audit.json
python -m py_compile scripts/audit_data_readiness.py scripts/audit_first_batch_readiness.py
python scripts/audit_data_readiness.py --help
git diff --check
```

全量候选审计退出0、输入稳定；首批审计按实际ID重复退出2，报告完成且输入稳定。编译、CLI help与diff检查通过。内联Python校验计划配置JSON、输入路径、prompt关键契约、拆分比例、网络全关闭及两份稳定审计事实，通过。没有另行运行全套ML实验或新增事实准确率测试。

## 变更与交付边界

新增265行全量清洗统一格式提示词、计划配置、中文评估和两份只含聚合/hash/路径的审计JSON。统一外壳区分document/qa/metadata，并分别导出检索、普通QA、R3蒸馏、框架训练及R4视图；未放行正文留quarantine，正式出口真实调用来源gate。

新增只读首批审计脚本，原全量审计仅增加显式--as-of并保留默认旧日期以兼容历史命令。README增加新入口并澄清首批与全量的状态。

本轮没有执行全量清洗、改动原始数据/旧KB、批准来源、调用外部AI、下载资料、租GPU或训练。新配置status=planned_not_executed、contract_status=proposed_not_implemented。下一步由完整提示词落实首批缺陷修复及全量流式实现，实际输出后再判断百万/2万缺口。

按协议冻结本轮可见记录、提示词、计划配置、评估、聚合审计和相关代码快照，验证完整性。仅对本轮代码/配置/经审查文档做小范围Git提交与SSH推送；不暂存.workbuddy、data/kb、data/eval或任何原始批量数据。
