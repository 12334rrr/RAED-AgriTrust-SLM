# 当前可直接使用的数据

打开[本机数据交付首页](http://127.0.0.1:8767/library)，可分别查看和下载下面三批已加工数据。首页数量来自当前发布版本的实际核验，不使用原始文件数或候选数量。

| 数据 | 当前数量 | 可使用的范围 | 查看与下载 |
|---|---:|---|---|
| 完整农业研究正文 | 129,548段，5,461篇论文；英文 | 本机继续预训练、阅读、检索 | [正文训练页](http://127.0.0.1:8767/text-training)；首页下载 `cpt-train.jsonl` |
| 定义证据问答 | 97组；英文94、中文3 | 本机证据使用SFT、阅读、检索 | [证据问答页](http://127.0.0.1:8767/training-data)；首页下载 `messages-train.jsonl` |
| 阅读资料 | 11,408条，364篇；英文11,361、中文47 | 本机阅读、引用、检索实验 | [资料库正文列表](http://127.0.0.1:8767/library#searchForm)；首页下载阅读JSONL |

三批数据有各自的用途和版本，不能相加为百万合格R1。正文的训练JSONL与知识定位JSONL也是同一批段落的两个视图，定义问答与messages同样不重复计数。阅读资料未放行训练用途。

## 文件在什么位置

全部为受控本地文件，无需向公共服务上传：

- 正文训练：`data/processed/paragraph-cpt/pmc-paragraph-license-recovery-20261105-01/cpt-train.jsonl`，339,274,119字节；SHA256 `fc563b4dc35bcffd8e602468762baf712b8eb6ff8bfadb6a61336a40a2443c3e`。
- 正文及来源定位：同目录 `records.jsonl`，可查看原文字符坐标、出处、许可、来源哈希、用途决定与拆分。
- 定义SFT：`data/processed/source-bound-training/paragraph-definition-scope-20261105-01/messages-train.jsonl`，227,301字节，SHA256 `6fcafcf8ba3077caa2acbca6c082025570d9bb16a2bb204481ac12236c9321ff`；同目录有 `knowledge.jsonl` 和 `evidence-qa-train.jsonl`。
- 阅读资料：`data/processed/reference-library/local-reference-math-20261105-01/records.jsonl`。

活动版本分别由 `data/manifests/active-paragraph-cpt.json`、`active-source-bound-training.json`、`active-reference-library.json`绑定。首页的“发布版本”可展开查看精确manifest SHA。版本变化或核验失败时，当前请求拒绝导出旧版本，不沿用旧数量。

## 实际加载

在项目根目录执行：

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/consume_paragraph_cpt.py --batch-size 32
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/consume_source_bound_training.py --batch-size 8
```

正文已完整执行129,548条、4,049批、末批12条；当前定义问答97条、13批、末批1条。本次真实浏览器下载97组messages后，与冻结原文件逐字节SHA核对，三种HTTP导出也与原文件一致；原55组问答逐条保留。这是可消费性验证；未执行学生模型训练，模型专用tokenizer与packing尚未锁定。

## 已经通过与仍未通过

正文已按来源核对具体开放许可、原件/完整段落、来源族拆分、精确去重、主题及文本规则和已识别的原XML数学标记风险；定义问答含原55组RDF及新增42组论文显式定义，均有引用、用途和逐项决定。具体范围见[正文加工说明](paragraph-license-recovery.zh-CN.md)、[当前定义加工说明](paragraph-definitions.zh-CN.md)、[阅读加工说明](reference-library.zh-CN.md)。

这些属于按明确用途规则放行的数据。农业事实准确率、数学语义风险召回、语义近重复召回及项目专家金标仍未完成。严格R1资格审计的正式0与这些用途可用数分别统计；R1实质质量判定、资格ID与去重等工程也仍有缺口，不能全部归因于没有专家。

| 正式要求 | 当前状态 |
|---|---|
| R1 ≥100万合格片段 | 严格正式0；上述段落与旧字符窗口不能累加凑数 |
| R2 Hit@5≥85% | 专家qrels0，Hit@5和区间未测 |
| R3 ≥2万接地蒸馏、接地率≥90% | 正式教师蒸馏0，接地率和区间未测；正文训练不是教师蒸馏 |
| R4 ≥500题、≥4维、其中农药≥100 | 正式0；当前候选460题、4维、农药0，未完成真实审核 |

完整数据验收尚未通过。使用这三批已发布数据不依赖全部验收先完成；后续继续加工和补齐缺口，保持正式验收口径不变。
