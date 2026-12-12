# 从原件清洗到本机项目知识库

用户原话「增加数据清洗的脚本全部清洗后能够直接用于知识库的搭建用于项目」。本记录覆盖本轮可见需求、实现和实际验证。

## 实现与取舍

- 起始版本 `77ff3f4`。现有主目录保留原件，旧统一加工快照与评测保留族的完整数据未挂载。复用了原下载配置和冻结版本、统计 SQLite 适配器、物理 BM25 索引、PMC 元数据和许可规则。
- `22324e1` 新增 `scripts/prepare_project_knowledge.py`。结构化构建核对原件路径、文件大小和 SHA-256，再按来源清洗并发布不可变版本。出错、缺件和暂不支持的文件保留处置结果。现有 8767 的「研究与加工 → 项目知识库」提供原始数据行、来源定位、食品名称检索和成分详情。CLI 和项目 Python 查询均加载同一发布版本。 [FAO 使用条款](https://www.fao.org/contact-us/terms/db-terms-of-use/) · [USDA 官方数据](https://fdc.nal.usda.gov/download-datasets/) · [USDA 许可](https://fdc.nal.usda.gov/?s=1)
- `3806893` 将 PMC 核验改为有限进程并行。初次单进程回放的 8,169 条审核决定留在本机临时目录。新运行从同一冻结清单完成 48,709 个输入对象。JATS 主许可、撤稿、原始指纹和论文标识逐件核对，正文保留 XPath；记录筛去的非论文类型、许可冲突、缺正文及其他失败。重跑保持固定迭代顺序。 [PMC 原件与版本](https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/) · [PMC 版权说明](https://pmc.ncbi.nlm.nih.gov/about/copyright/)

## 实际结果

- `agriculture-20261212-02` 发布 7 个 FAOSTAT 数据集，16,274,706 条原始观测，以及两版 USDA Foundation Foods（363 与 424 份食品记录）。检索索引含 431 个条目，其中 7 个统计数据集条目和当前版 424 份食品。完整库存处置为 9 个发布文件、164,268 个待逐来源确认或补适配的文件、183 个评测侧文件和 574 个临时或分片文件。构建未增加正式 R1 或训练放行。
- `pmc-20261212-02` 清洗得到 40,327 份文献和 1,326,213 条候选段落，保留原件、元数据 SHA-256 和 XPath。缺少 `active-evaluation-reservations.json` 所绑定的本机 `evaluation-reservations-20261104-02/manifest.json` 及其受控输入，文献输出留作候选，项目正式知识索引未纳入这些段落。数字为段落级机器清洗结果，仍须核对主题、跨文档重复及拆分。
- 重算文献的两个输出 SHA-256，并独立逐行核对 48,709 条处置和 1,326,213 条段落总数。再抽查 32 条按原件 SHA-256 和 XPath 定位回读，清洗文本和文本指纹均匹配。
- 对结构化发布的 15 个输出逐件重算 SHA-256，全通过。空 Git 检出实际从 FAOSTAT 下载 `RL.zip`，独立构建 `clean-land-use`，9 个输出完整性通过，查询得到 Afghanistan 1961 年 Country area 原始值 `65286.000000`、单位 `1000 ha`。Chrome 通过 8767 实测同一统计记录和 USDA 食品成分详情。
- 最终干净检出执行 `python -S -m unittest discover -s tests -v`，1,141 项中 1,123 通过、18 跳过。前端语法检查通过。性能调整以 8,006 条合成探针对照原正则结果。保留用户原有删除、未跟踪和 `raw_recovery.py` 修改。

产物位于 `data/processed/project-knowledge/agriculture-20261212-02/` 和 `data/processed/project-documents/pmc-20261212-02/`，回归与浏览器证据在 `data/interim/project-knowledge/`。清洗后的内容、数据库和索引均留在本机。 [构建与加载说明](../data/project-knowledge.zh-CN.md)
