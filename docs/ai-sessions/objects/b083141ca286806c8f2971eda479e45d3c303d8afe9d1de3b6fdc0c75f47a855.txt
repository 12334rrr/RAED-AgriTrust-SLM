# AGROVOC原批：55组完整定义

当前默认发布已接续为97组，其中原批55组完整保留，另新增42组论文定义；见[当前使用指南](paragraph-definitions.zh-CN.md)。以下55组文件与显式manifest仍可独立复现，为原批历史说明。

直接打开[可用训练数据](http://127.0.0.1:8767/training-data)。原发布 `agrovoc-definition-training-20261104-02`：**55组（中文3、英文52），36个来源作品族**。每组有知识正文、证据问答、训练messages三个视图，数量不相加。可检索“保护性农业”“livestock”“soil”，查看来源与三关，下载实际训练文件。原批浏览器下载与冻结导出已逐字节核对。

数据在本机 `data/processed/typed-definition-training/agrovoc-definition-training-20261104-02/`：

| 文件 | 实际内容 |
| --- | --- |
| knowledge.jsonl | 55条首选词及完整定义、原始RDF关系、用途、出处与许可 |
| evidence-qa-train.jsonl | 55条限定为所给词条的问答，答案逐字引用完整定义 |
| messages-train.jsonl | 55条system/user/assistant，出处与许可已写入训练内容 |
| input-definitions.jsonl、eligibility.jsonl | 全部14,075条输入及逐条放行/隔离理由 |
| split-plan.json | 先按概念、引用作品及完整定义重复合并，再拆分的全量计划 |
| raw-proofs.jsonl | 68,029个原始N-Triples行的SHA与解析结果 |
| rights-report.json、manifest.json、report.json | 许可证据、输入/输出bytes/mtime/SHA及真实统计 |
| index/ | 实际55条train知识的持久BM25；分页检索无64条截断 |

下载目录同时有 `agrovoc-definition-training-20261104-02-{knowledge,evidence-qa-train,messages-train}.jsonl`。数据原件、完整定义、索引及许可网页只留受控本机，不随Git公开上传。

## 已执行的消费与复现

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/consume_source_bound_training.py --root . --batch-size 8
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/release_typed_definitions.py verify --manifest data/processed/typed-definition-training/agrovoc-definition-training-20261104-02/manifest.json
```

实际CPU批次为8/8/8/8/8/8/7，覆盖全部55条；没有实际模型训练。新增模型训练时仍需锁定模型、tokenizer和模板。独立发布验证会从原ZIP重放RDF关系、出处与语言、全量拆分、逐条规则、所有导出、三关和实际索引ID集合，不只读取手写报告。

构建命令（已运行，禁止覆盖既有run ID；复现须用新唯一ID）：

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/release_typed_definitions.py build --config configs/data/agrovoc-definitions-20261104-02.json --run-id agrovoc-definition-training-20261104-02
```

Python加载示例：

```python
from raed_agritrust.training_data import TrainingData
data = TrainingData('/Users/wangchunbo/Code/RAED-AgriTrust-SLM')
try:
    for batch in data.batches(8):
        messages_batch = [row['messages'] for row in batch]
finally:
    data.close()
```

## 许可、质量与拆分边界

FAO的[AGROVOC官方许可范围](https://aims.fao.org/standards/agrovoc/access-agrovoc)覆盖六种FAO语言的thesaurus内容；实际采用en/zh。[CC BY 3.0 IGO法律文本](https://creativecommons.org/licenses/by/3.0/igo/legalcode)授权复制/改编，并要求署名及改动说明。[FAO通用条款](https://www.fao.org/contact-us/terms/en/)的默认范围不替代具体AGROVOC许可；第三方内容仍需隔离。

不是批量给FAO域名下所有文件授权。新出口只保留出处明确且未发现第三方/联合来源疑点的完整定义。保留FAO署名、原出处、许可链接、抽取/模板改动及不背书说明；没有翻译、模型补写或专家身份。只放行本机证据SFT与检索；教师处理、正式蒸馏和公开再分发保持unknown。

冻结主题根41项，图中可达1,032个概念；仅计完整定义，1,261,539个词项标签不计知识。初筛后发现的问题已修复并留历史：第三方嵌套引用、未来引用年份、明显截断标签、同书跨URL/语言版本归并。冻结配置和拆分种子未按最终数量调优。

最终148条通过本协议内容规则：train55、dev83、test10；另13,927条隔离，原因可重叠。**dev/test是局部协议保留侧，当前不用于正式独立评测或训练**：跨库语义近重复未测，已有PMC训练与本批dev存在同一“rhizosphere”概念，虽非逐字重复仍需核查。网页及默认导出仅含train。没有新专家金标、R2命中率、R3真实蒸馏或R4正式题数增量。

## 保留的上一版23组

上一版23组论文定义仍在原路径，原件/许可/导出/索引回放再次通过。显式消费：

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/consume_source_bound_training.py --manifest data/processed/source-bound-training/source-bound-training-20261104-02/manifest.json --batch-size 8
```

23与55是独立发布包，未声称跨包语义去重后的正式R1总量。整体R1–R4验收未完成；不能用严格验收0否认可用训练数据，也不能用规则可用数替代课题验收。
