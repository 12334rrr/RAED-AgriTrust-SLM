# 冻结选择视图使用

当前`global-selected-scope-20261030-index`的926301条工程片段从35份冻结叶语料选择，实际由既有物理BM25文档支持。选择SQLite保存源语料的精确字节指针和父metadata；旧语料/索引保留，新视图不复制一整套正文与posting。`corpus_sha256`是按排序键序列化的完整逻辑JSONL流SHA，**不是某个新物理JSONL文件的SHA**。底层源语料、索引分片、父数据库与消费清单分别有独立冻结哈希。

本机实际命令（已验证帮助及真实记录读取；查询的实际HTTP/独立oracle另有全量证据）：

```bash
PYTHONPATH=src python scripts/query_selected_index.py --run-id global-selected-scope-20261030-index --query 'wheat irrigation soil yield' --top-k 5
PYTHONPATH=src python scripts/query_selected_index.py --run-id global-selected-scope-20261030-index --id 4b8ebfdd40c2b85ecbd1d652dcbbb3992f39678e8a9387ba5ec2302c7078f2fa
```

浏览器仍用`http://127.0.0.1:8767/#knowledge`。分页、检索、正文详情与完整父上下文均只消费selected成员；完整归档父记录是另外的审查用途，不能将其未获准跨度视作已入库知识。旧版上下文卡按活动指针标历史，新指针`active-selected-context-v1`指向按需生成描述，不宣称存在一份预物化上下文数据库。旧读者不支持此格式时应拒绝，不可偷偷读旧801220上下文。

language/crop/region/growth_stage/validity/applicable_conditions继承有SHA绑定的父metadata，注明未校准。当前语言标注均有值，但其他五类全为null，原因是冻结父metadata没有记录；不等于原文不含任何条件，也不是已通过条件抽取或事实审核。所有原件位置、质量/许可引用、拆分保持。

检索先过滤selected成员，再计算全局df、平均长度和评分。不能先取旧top5再删除，也不能把未选择的同族句段加回上下文。未来合并需重新计算完整输入的精确/来源族/group/观察关系闭包，并对新版本做独立全量复核。当前已经消费801220版及本轮962096预选择集合的完整观察关系；完整语义/翻译近重复召回仍未测。

构建/审核脚本及被冻结版本可从本轮会话内容寻址对象恢复。已完成/失败run ID不可覆盖重跑。所有数据仅本机受控存储；Git中的代码/哈希不包含源正文，单独克隆无法直接查询。采集或条件schema通过不等于R1/R2/R3/R4验收。

2026-10-30先构建35叶预审核视图`global-selected-preaudit-20261030-index`并通过独立全量审核，962,096工程成员，未激活这一预审核版本。其后全库词面审计发现1簇36个旧活动成员的跨拆分风险；完整35叶闭包重建、再次独立审核后，当时962,060版才CAS激活，实际HTTP与上下文指针已验证。原861,347个ID保留861,311、新100,749，净增100,713。全量独立审核已成为CLI：

```bash
PYTHONPATH=src python scripts/audit_selected_index.py --root . --config configs/acquisition/global-expansion-20261024/frozen-selection-preaudit-20261030.json --run-id global-selected-preaudit-20261030-index --output docs/research/NEW-RUN/selection-audit.json
```

词面审计配置可显式选择`source_kind=selected_view`，以消费清单SHA绑定逻辑语料SHA及选择数据库。逐条从实际selected ID回读原件，按冻结ordinal重建完整逻辑SHA，不伪造物理JSONL路径。旧JSONL输入继续支持；候选枚举、阈值及短文本单列规则未变。完成后由`scripts/verify_lexical_relations.py`独立重算全部关系端点的朴素标量SimHash/Jaccard与全部成员的来源族/group/边闭包；它不独立重枚举所有候选，也不测语义召回。

再次合并时，必须保留被审计视图的全部冻结叶引用并逐字段相同，不能把旧选择视图当成新物理全文基座，或只拼接其已选ID而丢掉冲突见证。新关系只约束分组风险，不把数值/适用条件不同的材料当相同事实。当前执行链与实时检查点见[接续报告](../research/selected-expansion-20261030-01/progress.md)。

新增结构范围闸门（2026-10-30）：JATS段落的`itertext()`可能包含内嵌表格或媒体，顶层`p`位置不能证明其全部属于获准叙述。未来版本激活前，必须先对完整过滤前视图运行`audit_selected_jats_scope.py`，以`structural_audit`引用完整报告，再构建过滤后视图并用`audit_selected_index.py`执行独立XML祖先遍历与全量选择审核。结构报告不能跨新增叶集合复用；详见[ADR-0015](../adr/0015-nested-jats-media-scope.md)。独立结构复核缺失时，激活会拒绝。

详情页对非完整摘要片段自动加载本篇已入库上下文；长文仍可连续翻页，缺口保持显式标记。“完整归档父记录”是另外的来源审查入口。子片段JSON保持其原坐标和原文，不把合并展示重复计作新增知识。
