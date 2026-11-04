# 原始JATS数学风险隔离与可用资料

当前默认候选778,915条，原始JATS数学风险隔离24,041条；实际阅读发布11,408条/364篇。详细源范围和实际数量以`docs/research/legacy-math-scope-20261105-01/`报告及活动manifest为准。数学精炼只减少暴露风险，没有生成新知识或改变来源权限。

打开[本地资料库](http://127.0.0.1:8767/library)可查看、检索、定位来源和下载实际正文。打开[可训练正文](http://127.0.0.1:8767/text-training)现可使用129,548个完整段落（含本轮后续许可恢复，见[当前训练指南](paragraph-license-recovery.zh-CN.md)）；[定义训练](http://127.0.0.1:8767/training-data)继续提供55组定义问答。正文、窗口和问答是不同派生形式，不相加计R1/R3。

[资格诊断页](http://127.0.0.1:8767/quality-data)顶部同步展示真实可用训练出口，下方保留冻结严格R1审计。其“正式合格0”指旧严格协议没有放行；候选和其他用途可用数据分别报告。该诊断页是历史资格快照，不冒称已应用本次数学层。

## 当前候选查询

数据观测台的默认`math_safe_candidate`及CLI默认查询均应用原件数学掩码。`math_review`仅供复核；单条上下文只合并当前范围成员，隔离区保持缺口。审查版本参与请求令牌，版本变化需刷新。

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/query_knowledge.py wheat
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/query_knowledge.py wheat --scope math_review
```

历史`agri_candidate`范围明确标记“数学未筛”，保留复现入口，不作为当前默认范围。工程总量和旧严格资格仍保留原始冻结数量，不能与数学隔离后的当前候选混报。

## 数据与复现

新数学库存：`data/processed/source-math/source-math-20261105-02/`，入口`data/manifests/active-source-math.json`。`flagged.jsonl`逐条保存风险节点XPath、原件SHA、父payload/版本、窗口跨度与字段签名、原拆分和来源族；`flags.sqlite`为真实成员隔离表，`report.json`为盘点统计。原始数学不猜写，原件和旧窗口保留。

新阅读子集：`data/processed/reference-library/local-reference-math-20261105-01/`，入口`data/manifests/active-reference-library.json`。实际正文、放行ID、上下文和物理BM25均重新生成。`math-excluded.jsonl`是本次数学排除；`excluded.jsonl`保留上游安全版本的14项排除，用于回放原安全链，两份原因不可混淆。数学/安全/其他用途的原判定保留。

以下命令复核已发布版本；重建时必须使用新的唯一run ID，不能覆盖既有目录：

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/release_source_math.py verify-inventory --manifest data/processed/source-math/source-math-20261105-02/manifest.json
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/release_source_math.py verify-library --manifest data/processed/reference-library/local-reference-math-20261105-01/manifest.json
```

重建模板（不能原样复用占位run）：

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/release_source_math.py inventory --run-id NEW_UNIQUE_MATH_RUN
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/release_source_math.py verify-inventory --manifest data/processed/source-math/NEW_UNIQUE_MATH_RUN/manifest.json --activate
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/release_source_math.py library --manifest data/processed/source-math/NEW_UNIQUE_MATH_RUN/manifest.json --run-id NEW_UNIQUE_READING_RUN
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/release_source_math.py verify-library --manifest data/processed/reference-library/NEW_UNIQUE_READING_RUN/manifest.json --activate
```

库存复核会重读全范围JATS原件和冻结源数据库，耗时明显长于日常查询。数据与大manifest只留受控本机，Git克隆不能凭元数据恢复原文；本轮外部产物清单记录完整bytes/mtime/SHA与访问/验证方法。被绑定的文件和旧会话对象须随受控迁移保留。

## 范围与限制

逐篇比较原件SHA、完整父正文及位置，再核对所有JATS窗口的原字段签名、正文SHA和字符跨度。数字底数上标、数字Unicode上标与富数学节点按既有v1规则识别；普通化学下标、引用上标和同位素前缀区别处理。含风险节点的段落/章节标题按重叠隔离，论文主标题风险作用于同文全部窗口，因为来源栏会显示该标题。

这是明确范围的自动判定，数学语义正确率、风险精确率/召回率和农业事实准确率仍未测。其他上标、公式、单位表达和非JATS不能据此认证。没有专家签认或训练/蒸馏/外发/再分发新授权，没有教师或学生训练；正式R1–R4仍须各自验收。

当前新增指针与消费层不改旧原文资格指针和生产器。109,367段训练与55组定义版本可继续按原绑定回放；若需回滚前端，保留数学和安全排除，不将已知风险的旧阅读版本重新作为普通资料发布。首轮v1在标题传播缺口确认后受控中断，未完成或发布；最终库存为v2。
