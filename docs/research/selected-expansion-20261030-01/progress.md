# 35叶完整集合扩展与词面闭包接续

用户持续目标：继续全球农业材料获取、可追溯规范化、逐用途门禁、全局去重/冻结拆分、真实索引和看板消费，直到百万合格唯一知识及数据阶段条件具有证据。目标未缩小为百万工程行。上一轮为progress：维基阅读/完整性修复已经提交并实际运行；本轮基线f04b306。用户可见追加要求仍保留在上一会话，不把修复页面作为总体数据验收。

## 已完成与实际在运行的工作

本轮起点为`global-selected-union-20261028-03-index`，861,347工程片段/29叶。新35叶完整输入把六个已经逐条JATS/索引核验的PMC16—21叶加入，共963,400输入行。六叶合计100,753不是新全局唯一量。**当前已激活962,060工程片段/35叶**；不是百万合格R1。

新`global-selected-preaudit-20261030-index`实际构建完成：962,918种规范空白文本；确切/来源族/group闭包后962,844，继承旧词面边闭包再隔离748，得到**962,096工程成员/500,090父上下文**。两份选择SQLite实际SQL差集证明：原861,347个活动ID全部保留、原ID移除0、新增100,749。相比六叶和减少4个ID，原因是规范空白精确重复。见`preaudit-membership-comparison.json`，不是合格R1证明。

新的可复用独立审核器实际重建全部35叶文本键图，并逐条核对962,096个原记录字段、真实BM25文档/词长、精确字节指针、父数据库及每个子跨度、六项条件元数据和完整逻辑SHA。两条真实中英文查询与全部选择正文计算的BM25 oracle相同；它是实现校验，不是独立农业Hit@5。全部通过，见`preaudit-independent.json`。

逻辑corpus SHA：`bb7d120bbdda94695b0dcabdc1fd3b6446cb40fb92cdc865253a509d44a423b5`；选择SQLite SHA：`5b8d8f488e25d3d4f7ddd2933754c365d7c717a8dd4226cedf39f83af4981421`。没有另外复制整份正文/倒排索引。报告中的“removed_from_previous_active_index=750”沿用旧脚本命名，比较对象实际是第一份801,220物理基座，不是本轮861,347活动选择视图；本轮活动ID真实差集为0移除，以SQL差集报告为准。

新全库词面审计已真实启动，读取全部新选择成员。新增selected_view输入适配：流式回读每个选中ID，按冻结序列重算逻辑SHA，首尾核查选择库、完整冻结依赖和源码。旧JSONL行为仍保留；四个16位分区、半径≤3、3-gram Jaccard≥0.90和20特征门槛未降低，没有候选上限或最近行窗口。配置中的100GiB磁盘预留继续执行，新增运行中磁盘检查；部分运行不能生成完成清单。

新审计实际覆盖962,096成员，其中960,409达到20特征门槛，1,687短记录单列；四分区262,144桶完整检查5,680对半径候选，4,960关系达到Jaccard阈值，其中999关系有数值/部分条件指纹差异。发现1个潜在跨拆分簇36条。独立标量SimHash/Jaccard复算全部4,960关系的7,723端点原文，重算全部962,096成员及来源族/group/边闭包，结果一致；没有声称独立枚举了所有候选或测量语义召回。见`new-lexical-reference-audit.json`。

实际控制链完成完整35叶闭包重建，并对最终962,060成员再次独立审核通过。新关系隔离36个旧活动成员（2摘要/34研究全文），新叶100,749保留：旧ID保留861,311、旧ID隔离36、新增100,749、净增100,713。最终集合严格是预审核集合的子集，无新ID回填；差集见`closed-membership-comparison.json`。图使用完整冻结输入，未丢弃未选重复行充当的分组见证，不改split、不删原件或历史版本。继承旧748加新36，共784种文本因观察关系闭包额外隔离，最终500,088父上下文。

控制链自身不自动激活；在核实终态与最终审核后，本轮另执行CAS切换并核对真实HTTP：中英文Top5 ID/评分与已独立审过的reader相同，两页ID无重叠，上下文与实际reader完全相同，1830字符归档样本可读，新冲突成员上下文明确400拒绝，并更新按需上下文描述及指针。见`activation-http-proof.json`。预先保留了失败时CAS回滚旧指针的处理，实际验证通过，无需回滚；没有重启或修改正在运行的看板服务。

最终逻辑SHA `a35552d625f987a5916e18bd43b22287b23345446160ed3d3187d353c86a9c3c`，选择SQLite SHA `b4cc42dd2bfc28f0d588d76e9f09f4255e26f34e07624374f0f4d9b38e451f04`，完整审核见`closed-view-independent-audit.json`。五类条件字段仍全部null并保留冻结父记录缺失原因；语言继承但未校准，不冒充条件抽取或事实质量通过。

PMC第22波随后真实完成，metadata997/1000、验证全文978，原partial_ready和失败证据保留，获取器已自行进入第23波（当前PID96473、原监督器72342）。第22波许可消费者首次因本轮辅助代码传入绝对source-ledger路径，被既有私有目录门禁正确拒绝；失败输出及worker锁保留，没有修改门禁。检查旧进程已经退出且无发布输出后，以新ID`global-pmc-continuation22-licensed-recovery-20261030-index`和项目相对ledger路径恢复，**15,667叶片段、541篇原件已全部独立核对通过**，尚未合并当前35叶全局版本，见`pmc22-recovery-reference-audit.json`。未重下载978原件。

修正后的23—24连续许可/原件审核消费者已实际启动（PID190），正在等待已核实的23波获取进程。未来24波只在实际获取父/子进程存活或完成输入可核查时继续，缺句柄或失败则保留终态；逐次冻结完整基线，不自动激活。ILRI续队列继续真实获取、解析、原件登记。源获取核心模块、已有配置和服务未被修改或重启；当前PID及实际状态见checkpoint，不只凭状态文件认定存活。

## ILRI用途缺口的实查

复查[官方权利页](https://www.ilri.org/rights-and-permissions)的网站CC-BY-4.0说明和例外；[官方开放政策页](https://www.ilri.org/open)另区分本机构自制成果与外部出版物。不能把网站声明、Open Access标签或出版类型自动套到关联论文及其第三方摘要。

冻结枚举时212个完成批次共有5,186个唯一详情、2,785份摘要；逐份核对完成清单与JSONL哈希后，主文章字段中没有明确CC许可证URI，只有1份含权利词形，不能当授权。2,434条标Journal Article；其他还含Report626、Manual40、Extension Material35、Training Material44等，后续应据明确单篇/整篇声明优先检查适用农技材料。3,523个Open Access标签与1,634个Limited Access标签也没有被当成许可。来源正文不外发，主文章信号留本机隔离区，新增用途放行0；详见`ilri-rights-inventory.json`。这不是仍在获取的全部9,867续队列终态，也不是全球ILRI穷尽。

## 验证与复现

最终649项unittest通过，无skip；新增实际选择流与物化夹具语料的统计/关系逐字一致、逻辑哈希伪造拒绝、冻结叶不一致拒绝、独立全量审核及真实标量近重复关系核验。原有警告另保留在本机日志，不宣称警告为零。一次新夹具把已绑定的near配置写成另一个输入，消费器正确拒绝哈希漂移；改为各自不可变配置后通过，未放松生产闸门。

实际执行入口：

```bash
PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests -v
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/audit_selected_index.py --root . --config configs/acquisition/global-expansion-20261024/frozen-selection-preaudit-20261030.json --run-id global-selected-preaudit-20261030-index --output docs/research/selected-expansion-20261030-01/preaudit-independent.json
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/audit_global_near_duplicates.py --config configs/acquisition/global-expansion-20261024/selected-lexical-preaudit-20261030.json --run-id global-selected-lexical-20261030-01 --max-hours 4
```

控制链已实际执行`verify_lexical_relations.py`及closed-view构建/审核，完整结果以checkpoint及对应完成清单为准。所有研究输出不可覆盖；独立审核拒绝Python优化模式，防止assert被禁用。源码CLI可重放，新运行须新输出ID和路径，数据不随Git分发。

本轮该控制链现已全部完成；后续重放必须另取新ID。当前版本CLI的真实1830字符记录读取及5项查询也已实际通过，正文/完整查询日志留本地，checkpoint只保留哈希和结论。完成后的1,089,908,736字节近重复中间指纹SQLite，在核实生产PID退出、两次无打开句柄、获取原OS租约、压缩后全量解压SHA/字节一致及原文件复读后，按可恢复协议冷存，回收290,271,297字节。当前服务依赖表不引用它；未来历史特征SQL分析须先以xb恢复原路径并核SHA、大小、mtime，见`feature-storage.json`。预留仍100GiB。

## 仍未完成

当前活动工程量962,060，距离工程数量100万尚差37,940；不能以补足这个差额即认定合格R1。百万合格R1、全文主题/事实/条件校准、语义/翻译近重复召回、独立R2、真实R3/R4、学生及48GB未证明；未开启教师、付费、GPU或公开上传。PMC22/后续许可消费与ILRI队列继续，目标保持active。背景原件登记与CGSpace变更保留，暂存仅限本轮自有代码、配置、消费清单/报告和新immutable会话对象。
