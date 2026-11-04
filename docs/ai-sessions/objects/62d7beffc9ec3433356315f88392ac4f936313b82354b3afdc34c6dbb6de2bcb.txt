# 当前97组证据使用SFT

打开[可用训练数据](http://127.0.0.1:8767/training-data)，当前 **97组：英文94、中文3**。保留全部原55组AGROVOC定义，实际新增42组论文显式定义，来自41个PMC来源URL/41个DOI。可检索 `vernalization`、`compost maturity`、`lodging`，查看问题、完整引用句、上下文、来源、用途决定和训练messages，并下载实际文件。

当前目录 `data/processed/source-bound-training/paragraph-definition-scope-20261105-01/`：

| 文件 | 内容 |
|---|---|
| `knowledge.jsonl` | 97条原文定义，作为本批训练用证据索引 |
| `evidence-qa-train.jsonl` | 同一97组的来源限定问题、原文答案、完整上下文、引用坐标和三关规则决定 |
| `messages-train.jsonl` | 同一97组system/user/assistant训练记录；227,301字节，SHA256 `6fcafcf8ba3077caa2acbca6c082025570d9bb16a2bb204481ac12236c9321ff` |
| `source-proofs.jsonl` | 新增42组的原件、XPath、定义坐标、来源族、train拆分与来源用途决定 |
| `scope-decisions.jsonl` | 113条发布前候选逐条保留/隔离决定，其中保留原55、放行新42、隔离16 |
| `index/`、`manifest.json`、`report.json` | 实际词面索引、输入输出闭包、数量与限制 |

三种训练/知识导出是同一批97组，不相加。新定义来自现有129,548段正文，不是新增42篇原件或新增42个不重复知识库存；不与旧字符窗口或CPT累计为R1。原55组及更早23组的独立manifest保留，旧数据不覆盖。

## 实际加载与复现

在项目根目录运行，已完整执行97条、13个CPU批次、末批1条：

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/consume_source_bound_training.py --query vernalization
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/consume_source_bound_training.py --manifest data/processed/source-bound-training/paragraph-definition-scope-20261105-01/manifest.json
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/refine_paragraph_definitions.py verify --manifest data/processed/source-bound-training/paragraph-definition-scope-20261105-01/manifest.json
```

两阶段重建使用新的唯一run ID：`build_paragraph_definitions.py build --config configs/data/paragraph-definitions-20261105-01.json --run-id 新扫描编号`，再将其manifest冻结为新scope配置，用 `refine_paragraph_definitions.py build --config 新scope配置 --run-id 新发布编号`。先完整verify，再用 `verify --activate` 发布。当前前阶段113条是从未激活的候选；通用训练加载器拒绝此预发布协议及未知扩展协议，必须通过后阶段隔离再用于训练。

## 加工、拆分与用途

先复核当前CPT不可变全量审计、真实成功日志及所有输入输出哈希，再完整扫描129,548段。来源族已先拆分为train，并排除765个历次评测保留族。新增问题前再排除93个dev/test定义的主体与词面重合，以及既有55/旧23定义的重复主体与规范化全文；55和23是去重基线规模，不是本轮移除条数；第一阶段实际拒绝4个重复/既有主体关系。精确/词面检查不代表语义重复召回已测。

只识别原文明确的 `is defined as`、`refers to` 定义关系，冻结模板提问，答案逐字引用完整句子，上下文保留完整原段落。数值、单位/条件不完整、应用建议、未结束引用、指代词、混入从句/副词的主语、未展开缩写和心理/临床主题等隔离。原文不改写，缺字段不补写。不是自由问答生成，也没有教师模型调用。

本次回放每个拟放行来源的官方校验和、JATS原件、具体主许可、署名、全文版本、段落XPath/坐标与已识别数学标记；新42组为CC BY4.0 35组、3.0 4组、2.0 3组，原55组仍为CC BY3.0 IGO。只继承各来源已证明的本机index/train资格，未知用途不扩大；其他用途仍须查看逐条决定。`source_attribution.changes`保留父段落原来的提取说明，定义截取/模板处理由当前manifest及逐条proof另行记录。

## 已验证与限制

当前发布manifest SHA `133a50a8dc916242cc6affa4697fbf9d3c3cb61089ac7eea8fa19c8105b8184c`。完整验证、原55逐条保留、实际97条索引及2,339项倒排记录/词频/文档频率、三种HTTP导出、浏览器下载和97→55→97回滚均通过。962项软件测试通过；未执行模型训练或模型效果评测。

这是按用途和明确引用规则放行的证据SFT，农业事实、概念语义完整性、数学语义、语义重复与筛查误差仍未由专家校准。R2 Hit@5、R3正式接地率及区间未测；严格正式R1、R3与R4数量仍为0，不能把本批97组算作已完成≥2万教师蒸馏。R1–R4均未完成。

数据、索引、原件、失败尝试和完整大manifest留在受控本地；新Git克隆还须按本轮 `external-artifacts.json`核对和恢复原完整文件。报告见[本轮实际交付](../research/paragraph-definitions-20261105-01/progress.md)。
