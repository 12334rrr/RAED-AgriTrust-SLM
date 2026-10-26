# 统一索引实际消费、格式校正与新增元数据审核

日期2026-10-26，Asia/Shanghai；基线2fabbbd。目标继续active，尚未达到100万合格唯一知识及完整数据阶段要求。

## 实际可检索的统一视图

`global-consolidated-20261026-01-index`合并11个冻结有效批次：702,903输入行，移出8条跨库精确重复，最终702,895种精确规范文本。来源族、已有split_group与精确文本跨split冲突均为0；没有修改旧库或重新划分测试split。111条旧导出补齐source_hash与原件locator，基于其冻结规范记录和原始文件逐条核验。

语料、压缩SQLite lookup及32个BM25分片已经真实建成。独立审计逐条重算全部输入和输出并集、文本SHA、span长度、关键来源/用途/许可字段；实际lookup与全部索引IDs等于输出。证据见[global-audit.json](global-audit.json)。旧各批次原件审计仍可追溯，本次不把索引成功当作独立事实正确。

看板`http://127.0.0.1:8767/acquisition`新增当前统一语料检索，中英文查询各返回5个真实结果，显示来源ID、资料类型、许可与出处详情；普通QA明确标记未核验。接口`/api/global-index`经实际消费核对，见[consumer-check.json](consumer-check.json)。全局统计不再通过把多个版本数量相加产生；统一视图也不能与来源子库再叠加。

可复现：`PYTHONPATH=src python scripts/consolidate_indexes.py --run-id global-consolidated-20261026-01-index --query 'wheat irrigation soil yield'`。重建须使用全新run ID和`configs/acquisition/global-expansion-20261024/consolidated-index-20261026.json`，真实数据保持本地。

## 新完成批次

PMC扩展第10波新版16,052片段、645份实际贡献原件，全部原JATS范围/SHA和索引ID独立核查通过，已纳入上述统一视图。相比原11,213片段，保留6,524、新纳入9,528、移出4,689，净增4,839；不是把两版相加。见[pmc10-reference-audit.json](pmc10-reference-audit.json)。

## 对上轮格式/失败数字的更正与实际修复

前轮按169个已验证附件减82个成功PDF推算TEXT87，并误把PDF失败写成0。精确格式清点是83个PDF、86个TEXT；其中1份PDF当时失败，旧manifest已经记录，不能将它算成TEXT。旧不可变session/失败记录保留，前轮当前报告已加更正说明。

日志表明失败来自pypdf layout在一页无/Contents时抛KeyError，源文件不是权限问题。修复为pdf-page-visitor-v2：无内容流时保留空白页及空文本/片段，继续保持加密PDF拒绝、流解压/文本/页数/进程预算。新run重做该PDF成功，共20页，其中1页无内容流。没有改原PDF，也没有覆盖旧部分输出。

当前83份原PDF共4,199页均已生成解析结果，仍隔离。86份TEXT已完整消费为新版统一隔离视图，绑定169个已验证原件；84条TEXT有PDF关联，2条没有，不虚构对应关系。每条保存原文、文件SHA、文字SHA、item metadata及PDF/page证据；规范化页包含检查只是诊断，不能证明全文完整、表格/版式准确。旧TEXT/PDF视图保留，不将格式副本当作独立知识凑数。

## 访问状态与许可的补充审核

对完整规范快照548,398个content_candidate父记录做了声明盘点（包含非代表记录，不是片段数）：112,330记录含开放访问标记，22,315含受限访问标记，另有NC/ND/SA与未知复合声明。标签可重叠，不能相加当作可用量，详见[license-inventory.json](license-inventory.json)。

OpenAIRE把Access Level与License Condition分开；COAR URI亦表示访问状态。新补充配置仅将两个确切信息值与真正许可区分，不能从open access推导复制权。独立AGRIS元数据CC BY4范围、原包/字段和所有既有语言、内容、风险规则仍须通过；其他版权/限制/未知声明不豁免。

补充发布`global-agris-access-aware-20261026-index`正在真实OS租约下执行，排除当前11份语料的精确文本和冻结族冲突。尚未完成，不计任何新增知识数量；无教师调用、训练、付费或公共服务上传。源证据和缓存哈希见`data/manifests/agris-access-marker-evidence-20261026-01/evidence.json`及ADR-0010。

## 验证与未完成项

完整524项测试通过，包括跨库精确去重/冲突隔离、精确信息值不产生许可、缺许可仍拒绝、受限声明不豁免、无内容流页保留及加密拒绝。浏览器中英文实际查询各5结果，许可详情入口显示。只重启本任务8767服务，用户8766未动。

702,895是工程文本种类，包含未独立核验QA/摘要，不能报为702,895个正式合格R1。语义/翻译近重复召回仍未校准，独立Hit@5未测，R3合格教师蒸馏0，R4独立金标准条件未证明，学生和课题验收也未完成。当前仅完成实际精确并集与消费，不把它重新定义为整个目标。

后续继续：新增元数据补充审核终态及原件复核；PMC/CGSpace/维基活队列；近重复与来源/质量分层；更多国际来源的合法分区和真实R2/R3/R4缺口。未宣称穷尽所有国际农业数据。
