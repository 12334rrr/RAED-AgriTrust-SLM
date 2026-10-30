# 冻结选择视图使用

当前`global-selected-union-20261028-03-index`的861347条工程片段从29份冻结叶语料选择，实际由既有物理BM25文档支持。选择SQLite保存源语料的精确字节指针和父metadata；旧语料/索引保留，新视图不复制一整套正文与posting。`corpus_sha256`是按排序键序列化的完整逻辑JSONL流SHA，**不是某个新物理JSONL文件的SHA**。底层源语料、索引分片、父数据库与消费清单分别有独立冻结哈希。

本机实际命令（已验证帮助及真实记录读取；查询的实际HTTP/独立oracle另有全量证据）：

```bash
PYTHONPATH=src python scripts/query_selected_index.py --run-id global-selected-union-20261028-03-index --query 'wheat irrigation soil yield' --top-k 5
PYTHONPATH=src python scripts/query_selected_index.py --run-id global-selected-union-20261028-03-index --id 4b8ebfdd40c2b85ecbd1d652dcbbb3992f39678e8a9387ba5ec2302c7078f2fa
```

浏览器仍用`http://127.0.0.1:8767/#knowledge`。分页、检索、正文详情与完整父上下文均只消费selected成员；完整归档父记录是另外的审查用途，不能将其未获准跨度视作已入库知识。旧版上下文卡按活动指针标历史，新指针`active-selected-context-v1`指向按需生成描述，不宣称存在一份预物化上下文数据库。旧读者不支持此格式时应拒绝，不可偷偷读旧801220上下文。

language/crop/region/growth_stage/validity/applicable_conditions继承有SHA绑定的父metadata，注明未校准。当前语言标注均有值，但其他五类全为null，原因是冻结父metadata没有记录；不等于原文不含任何条件，也不是已通过条件抽取或事实审核。所有原件位置、质量/许可引用、拆分保持。

检索先过滤selected成员，再计算全局df、平均长度和评分。不能先取旧top5再删除，也不能把未选择的同族句段加回上下文。未来合并需重新计算完整输入的精确/来源族/group/观察关系闭包，并对新版本做独立全量复核。当前只继承已有观察关系；新增叶的完整语义和新全库词面召回仍需后续审计。

构建/审核脚本及被冻结版本可从本轮会话内容寻址对象恢复。已完成/失败run ID不可覆盖重跑。所有数据仅本机受控存储；Git中的代码/哈希不包含源正文，单独克隆无法直接查询。采集或条件schema通过不等于R1/R2/R3/R4验收。
