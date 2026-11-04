# 首批23组训练数据的保留版本

当前默认已更新为[55组中英文定义训练包](agrovoc-training.zh-CN.md)。本页保留23组首批版本的处理和使用记录；加载旧版须显式指定本文末尾的manifest参数。

[打开可用训练数据](http://127.0.0.1:8767/training-data)。保留版本 `source-bound-training-20261104-02` 有 **23组英文证据训练数据，来自20篇农业论文**，每组同时提供知识、问答和训练messages三个视图；数量不相加。它已经是非空、可加载的本机数据包，不再只是阅读候选或空正式出口。

用途是学习依据给定农业证据回答并引用原文。答案由确定规则抽取整句，保留术语、条件、版本及精确原文跨度。逐篇复核CC BY 4.0后，新增本机train用途，署名/来源/许可保留。人工审核为false；没有教师调用、没有把规则QA计入R3。原文事实准确率与模型训练效果未测，不能据此宣布整个项目验收通过。

## 文件

位于 `data/processed/source-bound-training/source-bound-training-20261104-02/`：

- `knowledge.jsonl`：23条定义原文，独立派生ID、来源、字符跨度和新用途决定。
- `evidence-qa-train.jsonl`：23条问题、答案、完整源chunk上下文、引用及实际三关判定。
- `messages-train.jsonl`：23条system/user/assistant，训练时的原文和引用已经写入内容，不依赖丢失的sidecar。
- `source-contexts.json`、`sources.researched.json`、`sources.auto-verified.json`、逐篇rights-audit：原始关系、具体许可和新有效用途证据。
- `index/`：只收录23条已接纳定义的实际BM25；`quarantined-definitions.jsonl`记录1条未放行关系。
- `manifest.json`、`report.json`：输入/输出SHA、bytes、mtime及真实数量；活动入口 `data/manifests/active-source-bound-training.json`。

网页可下载上述前三个文件，浏览原句和训练内容；关键字检索例如 `rhizosphere`、`chlorophyll`。三关是本协议的确定规则核验，未测广泛事实正确率或专家校准接地率。

## 已运行的消费命令

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/consume_source_bound_training.py --root . --batch-size 8
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/consume_source_bound_training.py --root . --query rhizosphere --preview
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/release_source_bound_training.py --root . --manifest data/processed/source-bound-training/source-bound-training-20261104-02/manifest.json
```

实际CPU加载23条为8/8/7三个批次，完整检查行哈希、角色、非空内容、split及证据关联；离线发布核验另回放原始文章/父文档、版权、定义关系、三关、全部QA/messages及实际索引集合。退出0只表示本协议用途交付完成，不是GPU训练或全部R1–R4通过。

Python直接消费：

```python
from raed_agritrust.training_data import TrainingData

data = TrainingData("/Users/wangchunbo/Code/RAED-AgriTrust-SLM")
try:
    for batch in data.batches(8):
        messages_batch = [row["messages"] for row in batch]
        # 将messages_batch交给已选定模型的聊天模板/训练器。
finally:
    data.close()
```

最后一段是加载示例，没有实际执行模型训练；尚未锁定模型tokenizer，不声明token预算或模型效果。数据包适合验证证据使用训练流程，23组不代表完整农业模型所需训练规模。

## 范围与接续

本批按24个预先冻结关系处理，23条通过；SSI定义含“not all”等限定，被保守规则隔离，未证实原文错误，也未为凑数放宽规则。其他阅读记录不在本批声明范围，没有批量升级为训练合格。所有实际输入关系已有终态，无新增人工名单或等待人工的前置条件。

新用途仅覆盖这批许可核对过的原始叙述文本；不扩大旧AGRIS、Wiki或其他来源权限，不开启外部教师，不授权公开训练数据或模型。仍需扩大范围、覆盖更多作物/语言/难例，完成独立评测和真实蒸馏。严谨验收视图中的0不能用来否认这批按自动协议可使用的数据，同样不能把自动可用数冒称专家验收数。

显式加载本页保留版本（已再次实测23条，CPU批次8/8/7）：

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/consume_source_bound_training.py --manifest data/processed/source-bound-training/source-bound-training-20261104-02/manifest.json --batch-size 8
```
