# 使用已发布农业资料

打开[本地资料库](http://127.0.0.1:8767/library)即能读到正文，可检索育种、作物、wheat、soil，按中文/English筛选，查看上下文与来源，保存单条JSON或下载完整JSONL。

当前批`local-reference-math-20261105-01`：**11,408条、364篇**，中文47/英文11,361。来源许可、原件/父跨度、阅读规则及已列数学标记风险已自动核对；适用于本机阅读、引文查找和检索实验。农业事实、数学语义及风险召回未测，训练/蒸馏/外发/第三方再分发和正式R1–R4未由本版本放行。

既有[正文训练109,367段](http://127.0.0.1:8767/text-training)和[定义训练55组](http://127.0.0.1:8767/training-data)有独立用途与加载器，继续可用。这些类型不能与阅读窗口相加计R1/R3。

当前入口`data/manifests/active-reference-library.json`，实际数据目录`data/processed/reference-library/local-reference-math-20261105-01/`：

- `records.jsonl`、`accepted-ids.jsonl`：正文与逐条用途/来源证明。
- `library.sqlite`、`index/`：只含当前成员的上下文与真实四分片BM25。
- `math-excluded.jsonl`：本次数学隔离854条；`excluded.jsonl`：保留上游安全版14条排除，供旧安全链回放。
- `report.json`、`manifest.json`：实际数量、输入/输出bytes/mtime/SHA、规则版本及用途范围。

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/reference_library.py query --query 育种 --language zh
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/release_source_math.py verify-library --manifest data/processed/reference-library/local-reference-math-20261105-01/manifest.json
```

服务已在8767运行，无需重复启动。重启入口为激活既有环境后`bash scripts/start_data_dashboard.sh --port 8767`。API为`/api/library`、`/api/library-records`、`/api/library-record`和`/api/library-export`，后三项须带当前view；旧view及隔离ID拒绝读取。上下文缺口保留，不补写未发布原文。

历史安全02版12,262条及早期版本保留，均是替代关系。原始01–03曾有未解析来源/非农范围问题，基础04经399标题逐项AI复核后排除34篇，安全02又排除14条风险；本轮再以原始XML数学层隔离854个窗口。论文标题的数学风险会传播到同文所有来源栏，含风险段落按重叠隔离。没有猜改指数或单位，也不能将风险候选称为原论文错误。

数据、索引、原件、截图和大manifest保存在受控本机，不进Git；仅克隆仓库无法恢复原文。实际原件回放、当前候选778,915条、完整复现与范围局限见[数学风险说明](source-math.zh-CN.md)。原件、旧版本和会话对象须保留；不要把已知风险的旧版重新当作普通可用资料发布。
