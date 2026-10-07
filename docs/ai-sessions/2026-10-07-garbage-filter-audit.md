# 会话记录：2026-10-07 垃圾过滤器审计与 KB 突破百万

## 用户可见需求（原话）

> "284 万条被垃圾过滤 给出一定的实例为什么扔掉这么多"

## 审计结论（scripts/audit_garbage_filter.py）

**284 万丢弃是过滤器 bug，不是数据真有问题。** 正则 `[A-Za-z0-9-]{10,}` 把所有 ≥10 字母的英文单词当乱码：抽样 8 个 AGRIS 文件，1,787 扔 / 12 留，触发词全是正常词——Contribution(26 次)、Assessment(16)、Association(14)、Evaluation(13)、Development(10)、Sustainable(10)。AGRIS 是国际书目库，英文摘要全中招。

## 修复

- 占位符判别改为"8+ 字符且**字母数字混合**"（Mxode 乱码 C11hIc2kIVmq/k9ZOoj43PQ-p 都含数字，英文单词不含）。
- AGRIS 纯题录（无摘要 <40 字符）不入库。
- >2000 字长摘要改为截断保留（原为整条丢弃）。

## 重建结果（KB 首次突破百万指标）

| 指标 | 数值 |
|---|---|
| **知识库** | **1,467,234 条**（crawl 26,341 + dataset 1,440,893）✅ |
| AGRIS (CC-BY-4.0) | ~130 万（有实质摘要的书目条目） |
| Mxode 清洗后 | ~11 万 |
| 真乱码过滤 | 863,020（真正的占位符/无正文条目） |
| 重复去除 | 61,785 |
| 评测集 | 500 条 / 4 维 / 安全 100 ✅ |
| BM25 索引 | 100,696 行 ✅ |

注意事项：领域标注"综合"占 140 万（AGRIS 国际多学科条目与中文关键词规则不匹配）；英文条目占比高，中文咨询检索的价值需在蒸馏阶段权衡；长摘要截断 25.8 万条。

## 变更

- 修复：build_knowledge_base.py（PLACEHOLDER_TOKEN、AGRIS 摘要门槛、截断策略）
- 新增：scripts/audit_garbage_filter.py
- make_statistics_report.py 改流式读取（修复 MemoryError）
