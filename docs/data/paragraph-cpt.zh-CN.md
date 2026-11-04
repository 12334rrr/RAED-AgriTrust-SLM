# 直接使用批量整理的农业正文

当前已扩展到**129,548段/5,461篇**，默认加载器读取新版，见[当前训练使用指南](paragraph-license-recovery.zh-CN.md)。下文为保留06版的历史复现说明，不把两版相加。

历史交付版本 `pmc-paragraph-cpt-20261104-06`：**109,367个完整段落，4,576篇论文，英文**。这是实际text训练导出和可检索正文；知识与训练文件是同一批记录的两个视图，不相加。

已发布入口：[可训练农业正文](http://127.0.0.1:8767/text-training)。可以浏览、搜索wheat/maize/soil/irrigation、看原始位置与许可、下载训练正文及知识定位JSONL。55组[证据问答训练](http://127.0.0.1:8767/training-data)保留，旧23组也可显式加载；三者用途、来源粒度与重合内容分别核算，不能当相互独立数据简单求和。

## 文件与实际加载

本机目录 `data/processed/paragraph-cpt/pmc-paragraph-cpt-20261104-06/`：

| 文件 | 用途 |
| --- | --- |
| cpt-train.jsonl | 109,367条text、sample_id、来源族、署名/许可、用途决定和行哈希 |
| records.jsonl | 同109,367条完整段落、原始XML哈希、规范化父文档坐标及XPath |
| corpus.sqlite | 可分页读取的实际成员、父文档资格、来源用途和去重关联 |
| eligibility.jsonl、refinement-excluded.jsonl | 来源/段落终态及出版声明、主题范围隔离原因 |
| rights.jsonl | 逐篇原始主许可证、官方校验和、元数据及本机train/index判定 |
| index/ | 16个实际BM25分片，只包含当前109,367段 |
| markup-review.jsonl、markup-report.json | 原始JATS标记与数学表示待核隔离证据 |
| source-verification.json、manifest.json、report.json | 稳定源审计绑定、全部输入输出SHA/bytes/mtime和真实统计 |

实际消费命令：

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/consume_paragraph_cpt.py --root . --manifest data/processed/paragraph-cpt/pmc-paragraph-cpt-20261104-06/manifest.json --batch-size 32
```

切换活动版本前或消费保留版本时可明确指定：

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/consume_paragraph_cpt.py --manifest data/processed/paragraph-cpt/pmc-paragraph-cpt-20261104-06/manifest.json --batch-size 32
```

该命令实际遍历每条JSONL、校验行哈希、与真实知识成员/正文/来源用途匹配，按32条分批并汇总全部记录。不是训练模拟，也没有执行模型训练。Python使用：

```python
from raed_agritrust.paragraph_data import ParagraphData

corpus = ParagraphData('/Users/wangchunbo/Code/RAED-AgriTrust-SLM')
try:
    for batch in corpus.batches(32):
        texts = [sample['text'] for sample in batch]
        # 后续交给已锁定的tokenizer/模型；保留原记录及其出处元数据。
finally:
    corpus.close()
```

数据为模型无关text格式，未锁定tokenizer，不把6000个Unicode字符上限称作6000模型token。正式训练需锁定模型revision、tokenizer、packing和上下文边界；当前没有GPU训练、模型收益或48GB推理结果。

## 实际质量与许可范围

处理当前34批PMC候选、17,455个父文档。每个完整body段落必须被当前train选择区间并集完全覆盖；不从被移出索引的表格/图注/正文缺口补写。重新解析原始JATS，父文本、规范化跨度、XPath和原件校验和一致才可放行。规范化文本没有冒充原始XML字节或未经处理的Unicode字符串。

只选实际主许可与官方元数据一致的CC BY 4.0叙述文本，重核[CC BY 4.0条款](https://creativecommons.org/licenses/by/4.0/legalcode.en)及[CC训练署名指导](https://creativecommons.org/using-cc-licensed-works-for-ai-training-2/)。正文、源作者、版权、许可及抽取说明保留；旧台账未批量改成train=yes。外部教师、真实蒸馏和公开再分发没有放行。

**完整段落不等于独立事实金标。** 农业主题和风险是有限自动规则；来源事实、事实现行性、适用地区/作物/生育期没有专家校准，不从论文提及自行生成推荐条件。这批可用于本机文本训练和检索，不直接充作农药施用答案或正式R1知识验收。

相同原文只计一条规范代表，数字、单位和基因大小写差异不靠模糊相似度合并。保留当前来源族拆分和评测族排除；额外核查93个既有dev/test定义的包含及5-gram重合，不宣称完成全项目语义/跨语种去泄漏。新段落来自已有候选来源，不能与原来的重叠窗口相加凑百万。

精炼对原始112,711段合计隔离3,344段。主题范围232段、出版声明129段；原始标记扫描另发现2,987个数学表示待核候选（与其他原因部分重合，不能相加）。其中数字底数上标、Unicode数字上标及未验证的富数学可能在旧规范化视图中失去语义，整段隔离，未猜测或改写指数和单位。这是有限原始标记检查，数学语义召回仍未测，不声称原文数学错误；原始署名/版权元数据仍在每条实质正文中。过宽的Neolithic排除未采用，农业历史及驯化资料保留。原件、历史版本与原因清单不删除，所有阶段数字是版本替代关系。

## 验证与复现

以下命令重验最终版本（完整原件/许可回放可能耗时数分钟）：

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/refine_paragraph_cpt.py verify --manifest data/processed/paragraph-cpt/pmc-paragraph-cpt-20261104-06/manifest.json
```

构建源语料及精炼命令已实际运行；已有run ID不可覆盖，复现需用新唯一ID并保持输入/代码冻结身份：

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/release_paragraph_cpt.py build --config configs/data/pmc-paragraph-cpt-20261104-01.json --run-id pmc-paragraph-cpt-20261104-01
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/refine_paragraph_cpt.py build --source-manifest data/processed/paragraph-cpt/pmc-paragraph-cpt-20261104-01/manifest.json --config configs/data/pmc-paragraph-scope-20261104-03.json --run-id pmc-paragraph-cpt-20261104-06
```

全量源审计已绑定原件/父文档/许可/导出/索引、实际成功日志和生产代码；精炼只有相同冻结哈希才可复用该稳定审计，最终剩余父文档仍进行原始JATS及许可证重放。正文、索引、原件和完整许可缓存不进Git，单独克隆仓库还须按受控迁移步骤恢复这些文件。

原始01在94,170条时完成真实中断/恢复验证；02主题过宽未激活；03旧精炼在源验证阶段因已确认规则问题停止；04未发布；05曾短暂激活，在网页回看确认上标丢失后撤回；06隔离已识别数学表示风险后作为最终交付目标。原始01与中间版保留以便审计，没有从中挑选更大的数量宣布达标。

2026-11-05已另以原始JATS数学层精炼旧阅读库和当前默认候选，见[数学范围说明](source-math.zh-CN.md)。旧严格资格视图仍按原快照保留并明确标注；其他数学语义未由此认证。课题R1–R4及R5–R9仍未全部完成；R2相关性、R3接地率和R4专家依据未因这个正文出口获得。详见[本轮报告](../research/pmc-paragraph-cpt-20261104-01/progress.md)。

CLI回放输出中的历史字段 `declarations_quarantined` 在精炼扩展后代表全部精炼隔离条目；精确类型与重合应读取 `report.json.refinement.reasons` 和逐条排除表，不把全部隔离都解释成出版声明。06版原发布完整CPU消费为3,418批、末批23条；浏览器实际下载位于本机Downloads/cpt-train.jsonl，SHA与发布清单一致。

被发布manifest引用的interim审计、许可和稳定源校验日志是生产依赖，不能作为普通临时缓存删除；受控迁移须一并恢复并保持其冻结完整性。
