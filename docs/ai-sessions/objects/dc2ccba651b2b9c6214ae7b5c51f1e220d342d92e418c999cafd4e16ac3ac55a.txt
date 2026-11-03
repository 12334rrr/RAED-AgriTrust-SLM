# 原文字面质量整改及候选范围浏览

2026-11-03。接续26cfe93及global-selected-41-wiki-sections-20261103-index的稳定审计，前一目标轮完成标题风险整改，属于实质进展。本轮按用户“先处理数据”继续；暂无领域专家和48GB设备，不开展学生训练及完整系统效果验收。总目标保持active，R1–R4未通过。

## 实际数据处理

对全部804,407个原文角色片段逐条核对原行签名并检查纯出版声明/引文链接；其中11,429个维基片段另检查两类明确的异常数值表面串。输出每个ID、row_sha和是否标记的冻结checked清单；未标记不等于合格。没有把207,117条普通问答重新算入原文角色。

| 可逆复核原因 | 片段 | 来源核对 |
|---|---:|---|
| 完整片段仅出版声明 | 4 | 原JATS XML重放及父记录/跨度/哈希核对 |
| 完整片段仅引文/数据链接 | 3 | 原JATS XML重放及父记录/跨度/哈希核对 |
| 原文数字表面串疑点 | 5 | 归档wikitext、固定解析器及真实Text节点坐标重放 |
| 合计 | 12 | 10个父记录；7份JATS XML、3个维基父记录 |

数字疑点中的2条来自此前短文本检查，本次扩大检查新增3条；均能在归档源wikitext中逐字定位，不能归咎本项目解析，也没有依据猜成另一个数。源表面串、解析字符坐标和源wikitext坐标分开记录，不使用NFKC坐标替代原文坐标。维基父记录为柘汪镇、海头镇（连云港市）、塔山镇（连云港市），归档revision_id分别71207710、71207717、71207718；本轮未声称重放bz2文件中的每个XML页，也没有查询线上版本替换归档事实。

本次12条与标题暂隔离1,439条无交集，默认候选由802,968降至**802,956**，现有分词长度157,437,371。工程总量仍1,011,524，原文角色上界仍804,407，普通问答207,117、全部历史/原件/旧引用保留。默认范围离百万197,044，是临时条件缺口，尚未扣其他质量损失；原文角色上界下的最低补量195,593另列，不混作永久损失。

新增正式合格R1=0；本次默认暂隔离12，永久删除0，数字猜填0。声明/链接不含独立农艺结论；数字疑点只标疑点，不宣布事实终裁。农业相关性、语义独立性、现行适用、安全性、所有数字和所有OCR质量仍未全面验证。专家Precision/Recall均null，未经校准的过滤规则不替代专家金标。

## 源码、视图与数据使用

策略复用short_context的严格完整声明/引文匹配；数值规则仅作用于维基派生正文。IntegrityView在冻结角色与标题范围之上按cid/pkey/row_sha隔离精确片段，先约束成员再计算BM25的N、平均长度、DF与分数。get、分页、父上下文同样受限，同父其他片段保留，被隔离区间显示缺口。原行、原许可、来源族、split与chunk ID未改写，未新增train/distill/external_teacher/redistribute用途放行。

默认CLI及看板使用agri_candidate范围；看板新增六种选择：原文候选（待验收）、原文异常待审、标题范围待审、全部原文角色复核、普通问答复核、全部工程片段。待审卡片与详情明确标记，原行历史质量字段保留。/api/candidate-records和/api/candidate-context使用相同范围；view_sha256绑定选择、范围及对应角色/标题/质量manifest，同一工程快照下审核版本变化也会拒绝旧游标/上下文。刷新重置旧范围游标和令牌。

本篇上下文只合并当前范围内的片段；完整归档是单独明确选择的来源审查入口，可能包含隔离区间，不能当默认咨询证据。数据看板仍限127.0.0.1的Host/Origin，不增加公开服务。入口：http://127.0.0.1:8767/#knowledge。raw浏览基座仍rebuild-20261020-01-full，当前统一语料及审核层由活动指针读取，分别计数。

## 实际运行、性能修订及验证

source-integrity-20261103-01完成扫描、全量独立字面/成员重放、物理SQL评分验证、CLI与真实HTTP后发现校验LEFT JOIN导致逐请求物化804,407原文视图。只读EXPLAIN和单次计时：旧4.011911秒，等价selected.cid索引NOT EXISTS为0.000143秒，invalid均0。该单次查询定位不代表整体API加速比或性能区间。

先以2026-11-03-source-integrity-initial会话冻结01源码、发布/验证metadata、活动指针及查询计划，再优化查询，以新run02完整重跑。02的flags.sqlite、flagged.jsonl及804,407行checked.jsonl与01逐字节一致，完整独立重放、SQL评分及保留兄弟上下文缺口验证重做；不以同数目替代同成员验证。激活02要求提交旧指针精确SHA，并在结束时再次比对，保留旧01和初版源码。错误旧SHA的真实负例被拒，活动指针未变且未创建成功输出。

827项完整回归通过，新测试覆盖明确数值疑点、合法技术式/短句、声明全文匹配、源/解析坐标、默认与待审范围、空复核集、外来QA与原行签名漂移、同基线新审核manifest失效等。既有套件仍有文件/SQLite ResourceWarning，不称零告警；本轮新数据质量/浏览测试没有新增同类告警。app.js以既有受控Node绝对路径语法检查通过，无新依赖。

独立重放全部804,407个有序ID/原行签名/字面判定，并回查全部异常的来源及父文本；JATS/Wiki源重放复用冻结解析器，不是独立事实标注。三个查询wheat irrigation soil、耕地面积 国内生产总值、Conflict of Interest的top5和分数与独立物理postings SQL过滤后的BM25一致。R4冻结590题未改，460条gold引用新增隔离影响0；130题gold为空单列。该核对不能证明题目主题、安全gold或Hit@5已达标。

真实HTTP检查六种范围的计数、完整12项复核分页、默认与复核查询、全部12项默认上下文拒绝及复核读取、同父保留跨度缺口；非法scope/旧view令牌400，外部Host403。浏览器实际查看默认802,956范围，切换12项原文待审并打开数字片段，检查新标记与布局；截图留在本轮受控interim目录。正式HTTP/CLI与新进程状态以report.json及对应proof为准，不承诺服务跨机器重启存活。

初始服务98626核实命令后SIGINT，启动183；优化后再次核实命令并SIGINT，启动1247。02首次HTTP探针抢在端口就绪前退出connection refused，失败日志保留；确认1247仍活跃且/api/info成功后继续同一服务核对，未因观测超时重启服务、覆盖run或删除输入。

## 复现与受控产物

解释器/现有环境：/opt/anaconda3/envs/raed-agritrust-migration/bin/python，Python3.13。源重放与完整回归使用PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src中的既有mwparserfromhell0.7.2，无新增包或模型。

```bash
# 发布必须改用未使用的run ID，保留旧目录。
PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src python scripts/audit_source_integrity.py --root . --run-id new-source-integrity-id --policy configs/data-quality/source-integrity-v1.json
mkdir -p data/interim/new-source-integrity-id
PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src python scripts/validate_source_integrity.py --root . --release data/processed/source-integrity/new-source-integrity-id --output data/interim/new-source-integrity-id/_proof.json
# 上行为只验证。更新激活须另给--activate --expected-active-sha与当前指针SHA；同数据等价修订可给--previous-release核对字节一致。
PYTHONPATH=src python scripts/query_knowledge.py 'wheat irrigation soil'
PYTHONPATH=src python scripts/query_knowledge.py 'Conflict of Interest' --scope integrity_review
PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src python -m unittest discover -s tests -v
PYTHONPATH=src python -m raed_agritrust.cli verify-all --root .
```

本次实际运行01及02；02验证输出data/interim/source-integrity-20261103-01/_independent-proof-02.json，并使用当时01活动指针SHA进行CAS更新。新/旧producer、validator metadata及逐字节一致结论均归档，恢复历史运行须使用其会话源码快照，不用当前源码冒充旧版本。

全量checked清单、flagged逐条来源、SQLite及测试/HTTP/CLI日志均在data/processed/source-integrity或data/interim/source-integrity-20261103-01/_*，不进Git；release_manifest.json登记精确路径、hash、bytes/mtime与源码。Git保存代码、配置、ADR-0021、结论及不可变会话。单独克隆仍须恢复受控原件与索引，不能只凭metadata运行缺失依赖。

## 验收与继续事项

| 要求 | 当前正式证据/候选 | 状态 |
|---|---|---|
| R1 ≥1,000,000合格片段 | 正式确认0；默认候选802,956，原文角色上界804,407 | in_progress |
| R2 独立咨询Hit@5 ≥85% | 未测量，CI=null；工程oracle不是相关性金标 | not_measured |
| R3 ≥20,000、样本接地率≥90% | 正式0；专家接地率及CI=null | pending_expert_review |
| R4 ≥500、≥4维、≥100农药 | 正式0；候选590/4维/130农药 | pending_expert_review |

本轮新正式蒸馏/正式评测均0，无外部获取、付费生成、训练、专家签认或新增使用授权；教师门禁仍关闭。已核实的任务书、真实领域专家、独立R2 qrels及R3/R4审核仍缺，不能宣布数据完成。继续处理正文农业主题与其他低信息片段、来源授权/合格损耗后的定向补源、独立咨询查询和审核材料；R5–R9保留总目标，当前不转入完整系统验收。
