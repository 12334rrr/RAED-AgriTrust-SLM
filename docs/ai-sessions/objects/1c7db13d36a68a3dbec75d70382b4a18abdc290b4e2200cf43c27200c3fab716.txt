# 使用已发布农业资料

本机直接打开 **http://127.0.0.1:8767/library**。首页上方也有“打开可用资料库”按钮。页面打开即显示正文，无需先看统计图。

1. 点击“育种”“作物”“Wheat”“Soil”或输入关键词；可按中文/English筛选。
2. 点击“阅读上下文与来源”，查看本篇已发布段落、原文字符位置、作者、固定版本、原件位置/哈希、许可及处理说明。段落间缺口是未发布部分，不补写。
3. “保存本条 JSON”导出当前记录；“下载全部正文 JSONL”获取本批全部记录的本机副本。每条保留引用、用途、来源与质量说明。

当前批local-reference-safety-20261104-02：12,262条，364篇资料，中文47/英文12,215。两种语言不均衡，是本批真实库存与规则结果，不宣称中文覆盖完整。基础01–04及安全筛查01为历史版本，不能相加。

本批适用于本机原文阅读、引文查找和检索实验。是有真实原件/用途/阅读规则依据的accepted_auto发布，不是空文件或生成示例；没有把自动判定冒充专家事实或R1最终验收。没有训练、蒸馏、第三方再分发及外部教师用途放行。

## 文件与程序

- 当前入口：data/manifests/active-reference-library.json。
- 正文：data/processed/reference-library/local-reference-safety-20261104-02/records.jsonl。
- 本地用途放行ID和来源证明：同目录accepted-ids.jsonl；本批未进入范围的逐条原因：excluded.jsonl。
- 原文/上下文库：library.sqlite；真实四分片BM25：index/；输入和输出冻结：manifest.json。
- 这些数据均在受控本地、不进Git。Git只保存代码、配置、审查结论及绑定元数据。

在项目根目录，以本机已有环境运行：

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/reference_library.py query --root . --query 育种 --language zh
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/curate_reference_safety.py --root . --manifest data/processed/reference-library/local-reference-safety-20261104-02/manifest.json
```

verify退出0只证明这批本地参考资料发布检查通过，不是百万合格R1或R2–R4通过。重建须新run：

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/curate_reference_safety.py --root . --run-id NEW_UNIQUE_RUN --activate
```

末条为基于当前安全版本重新筛查和冻结的模板，不扩大成员；不能原样复用已存在的run。扩展来源须在独立版本完成质量/安全核查后才激活，不能直接激活未做扩展安全筛查的基础构建。实际已运行安全02版，输入原件哈希重核耗时明显长于日常阅读；服务使用冻结独立小索引，避免每次打开页面都重建百万选择视图。该批离线可读，不调用模型/API。没有原始库存的单独Git克隆不能凭元数据恢复原文。

服务当前已运行，无需重复启动。未来重启可用已激活环境执行`bash scripts/start_data_dashboard.sh --port 8767`；原脚本默认8765，显式参数统一到本机当前8767端口。API为/api/library、/api/library-records、/api/library-record和/api/library-export，后面三项须带当前view哈希。

回滚保留所有产物。以历史manifest绑定原子替换active-reference-library.json，再刷新页面；不能回滚安全排除来源族或修改原件。01版只含56条，绑定适配前的历史源码，完整再现须使用会话冻结对象；02版含同名电视栏目，03版还含临床冲洗等范围问题；基础04版经399篇标题逐项AI复核后排除34篇；安全02版再排除14条繁体风险、临床和化学处理信号，并重新生成上下文和索引。风险召回未测，不能将字面筛选当专家质量验收。安全02为当前版本，不应回滚到已知较宽松版本。

全量原文资格加工另见[资格浏览器说明](knowledge-quality.zh-CN.md)，候选待验证与阅读发布不是同一统计口径。
