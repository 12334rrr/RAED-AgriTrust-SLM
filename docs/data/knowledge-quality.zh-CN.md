# 查看原文资格加工结果

打开 [原文资格加工](http://127.0.0.1:8767/quality-data)。页面先显示真实正文，可检索小麦、wheat、soil，查看来源权限、待办、原件哈希及仅含当前成员的上下文。关键词检索为真实BM25前10条，不是全量命中列表或独立咨询Hit@5。顺序浏览可连续翻页。

本页保留冻结严格审计，未应用新的JATS数学层；当前候选查询见[数学范围说明](source-math.zh-CN.md)。顶部同步显示129,548段正文和55组定义的实际训练出口。

本次 `r1-quality-evidence-20261104-02` 扫描802,956条，701,367条机器筛查候选待语义验证，101,589条隔离，正式合格0。原文来源均有index许可；18,698条具有来源层train/distill/外部教师等许可，这不是质量通过或本轮外发授权。页面按用途筛选只筛来源许可，待验证状态仍保留。

三层数量不可互换：

- `/library`：11,408条可在本机阅读、引用查找和检索实验的实际发布，自动规则放行。
- `/quality-data`：全量候选的资格工程与诊断入口。待验证候选不能进入正式训练、蒸馏或验收。
- 正式R1：只有具有完整质量、用途、原件与索引证据的实际合格ID才计数，当前没有。

## 本地文件和复现

活动入口 `data/manifests/active-knowledge-quality.json`；资格数据库、质量协议绑定、逐条风险/语言清单、1,783条冻结分层待审样本及空的正式ID/正文导出在 `data/processed/knowledge-quality/r1-quality-evidence-20261104-02/`。空正式导出是本轮真实资格结果；可读发布和候选浏览器均非空。

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/browse_knowledge_quality.py --query 小麦
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/browse_knowledge_quality.py --purpose train --query wheat
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/qualify_knowledge.py verify --root . --manifest data/processed/knowledge-quality/r1-quality-evidence-20261104-02/manifest.json
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/verify_data_readiness.py --root . --manifest data/processed/data-readiness/data-readiness-20261104-01/manifest.json
```

最后两条在当前证据下均应退出2（未达标），不是运行故障；冻结文件改变退出1，只有R1真实子集核验达到目标时第3条才退出0。最后一条目前是跨R1–R4的现状完整性/就绪核验器，不是已完成的正式R2–R4放行器。`--integrity-only`的退出0不能宣称数据完成。

## 如何提交真实质量依据

协议 `configs/data/r1-quality-evidence-20261104-01.json` 冻结农业相关性、独立可理解、原文保真、条件角色、时效、信息密度、安全适用、语义重复八项。条件允许null，但须实质说明，不能将“提及”当“适用”。审核记录绑定chunk、正文SHA、协议规范哈希、审核人、方法、带时区的过去时间；每项有passed/failed、依据和原文字面跨度。登记身份与授权文件留受控本地，不进入Git。

`human_quality_review`须真实获授权的数据质量审核人；`model_assisted_uncalibrated`明确不能放行。自动审核须独立真实质量金标、判断和预测文件、逐项证据及来源批次/语言覆盖；重算样本级八项任一错误率和Wilson95区间。当前协议最少20例、点错误率≤5%是本实现的校准准入选择，不是任务书新增指标，也不代表20例足以解决所有覆盖风险。

当前54条中文审查是AI诊断，非专家或获授权人工审核；其中药用/临床/非农用途、年代条件和数值范围问题已经逐条记录，不能改成真人署名。1,783条分层样本是诊断/后续校准样本，没有总体质量推断，质量区间仍为null。

新的合法审核输入使用 `qualify_knowledge.py build --protocol ... --reviews ... --roster ... --run-id 新编号` 全量重算，核验后原子更新活动入口，不覆盖旧run。安全命中、高风险条件未解决或评测族不能靠普通质量accept绕过。R2评测原文需专门评测用途质量适配器，当前生产train族筛选不能拿来替代它。

## 已落实的自动可用出口

已交付129,548段正文训练、55组AGROVOC定义训练，以及保留的旧23组论文定义；它们有独立用途清单和加载器，不重复累加：[正文训练入口](http://127.0.0.1:8767/text-training)、[当前正文指南](paragraph-license-recovery.zh-CN.md)、[定义问答入口](http://127.0.0.1:8767/training-data)。本页r1-quality-evidence-v1严格验收视图保留原结论；其0不再代表本机所有用途的可用数。新数据按确定规则和原始许可证明用途，不伪造人工审核/校准，也不修改旧冻结协议。
