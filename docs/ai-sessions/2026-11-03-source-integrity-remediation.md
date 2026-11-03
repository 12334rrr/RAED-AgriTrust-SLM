# 2026-11-03 原文质量疑点隔离与候选数据浏览

## 用户可见需求与接续

用户要求完整执行prompts/COMPLETE_DATA_FROM_CURRENT_BASELINE.zh-CN.md，持续推进项目总目标，实际完成数据处理、代码、运行和交付；只有R1–R4均有合格证据才宣布数据完成。最近明确的优先级原话为“先处理数据问题 先不进行完整的系统的问题”；领域专家与48GB设备问题的回答为“目前没有 先处理数据问题”。本轮继续这一范围，不重复索取相同信息或开启训练/完整系统验收。

前一目标轮完成标题风险范围、真实验证与推送26cfe93，分类为实质进展。本轮起点HEAD26cfe93，Git干净、SSH remote沿用git@github.com:12334rrr/RAED-AgriTrust-SLM.git；活动工程1,011,524、原文角色804,407、标题暂隔离1,439、默认候选802,968，正式R1仍0。遵守AGENTS.md、.claude/CLAUDE.md、需求和会话证据协议；本记录为可见行动/结果摘要，非客户端全量导出，无隐式思维链。

## 实际数据处理与实现

1. 读取既有短文本复核，核对两处数字疑点的冻结父记录与归档wikitext，源文本中存在相同异常串。没有依据猜填正确数字，也不能归咎本项目解析器。
2. 实现并运行source-integrity-20261103-01：遍历全部804,407原文角色片段，复用既有严格声明/引文全文匹配；其中全部11,429维基片段另检查两类明确数值表面串。逐ID保存原行签名和是否命中，未命中不当成质量通过。
3. 共12条：出版声明4、引文或数据链接3、源数字疑点5；数字较此前短文本检查新增3条。全部异常涉及10父记录，7个JATS父重放7份原XML、3个维基父重放归档wikitext与固定解析器；数值逐处映射真实Text节点源坐标。未声称本轮逐页重放bz2原始XML或完成所有数字/事实校准。
4. IntegrityView继承角色/标题视图，按精确cid/pkey/row_sha约束get、分页、上下文及BM25统计/评分。12条与标题暂隔离无交集，默认候选降至802,956、分词长度157,437,371。工程、原文角色、普通问答、原件、旧引用、来源族及split均保留；没有授予新用途。
5. CLI默认接入新范围，显式integrity_review读取12条待审，旧角色/标题/工程复核入口保留。数据看板新增六种范围选择和对应记录/上下文API；默认候选的父上下文不回填隔离区间，完整父记录仍为单独明确的来源审查入口。
6. view_sha256绑定选择、范围和对应角色/标题/质量manifest；同一工程快照更换审核版本也拒绝旧分页和上下文。刷新重置旧令牌/游标，待审卡片及详情显示明确标记，原行历史字段不覆盖。

## 性能定位、版本保留及新激活

初版完整扫描/独立重放/评分及真实HTTP均通过，但批量上下文请求耗时偏长。只读EXPLAIN发现12项flags的LEFT JOIN会MATERIALIZE全部original_selected；同库单次旧查询4.011911秒，等价NOT EXISTS按selected.cid索引核对为0.000143秒，invalid均0。该单次SQL定位不代表整体API加速比、CI或R2命中率。

先创建不可变中间会话2026-11-03-source-integrity-initial，冻结初版源码、01发布/验证metadata、活动指针、真实HTTP结论和查询计划，再优化校验SQL。新run02完整重扫并重做全量独立验证；flags.sqlite、flagged.jsonl、804,407行checked.jsonl与01逐字节一致，不只比较数量。01未删除、未覆盖，旧源代码可从中间会话恢复。

02验证以旧活动指针精确SHA作为更新前提，结束再比对后原子更新。错误旧SHA的实际负例被拒，活动字节不变且未创建成功输出。另从初版会话恢复真实01 manifest引用，计算其旧view令牌；在相同工程快照的02服务上实际请求，返回400，证明并非只测全零假令牌。

## 实际命令与验证结果

解释器/环境：/opt/anaconda3/envs/raed-agritrust-migration/bin/python，Python3.13。源重放与回归的PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src，沿用已核验mwparserfromhell0.7.2；无新依赖、外部下载或模型。

主命令均实际执行（python使用上述解释器）：

```text
scripts/audit_source_integrity.py --root . --run-id source-integrity-20261103-01 --policy configs/data-quality/source-integrity-v1.json
scripts/validate_source_integrity.py --root . --release data/processed/source-integrity/source-integrity-20261103-01 --output data/interim/source-integrity-20261103-01/_independent-proof.json --activate
scripts/audit_source_integrity.py --root . --run-id source-integrity-20261103-02 --policy configs/data-quality/source-integrity-v1.json
scripts/query_knowledge.py 'wheat irrigation soil'
scripts/query_knowledge.py 'Conflict of Interest' --scope integrity_review
data/interim/source-integrity-20261103-01/_http_proof.py
data/interim/source-integrity-20261103-01/_http_proof_02.py
python -m unittest tests.test_source_integrity tests.test_candidate_browser -v
python -m unittest discover -s tests -v
/Users/wangchunbo/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node --check src/raed_agritrust/dashboard/static/app.js
```

02独立验证通过Python调用scripts.validate_source_integrity.run，参数为root='.'、release=data/processed/source-integrity/source-integrity-20261103-02、output=data/interim/source-integrity-20261103-01/_independent-proof-02.json、activate=True、expected_active_sha=当时01活动指针文件SHA、previous_release=01目录；与CLI同一逻辑。旧指针原字节已在中间会话冻结。错误旧SHA调用是显式负例，未改活跃数据。

两版独立实现逐条重放所有804,407个ID/签名/字面判定及异常来源；三个查询的top5 ID/分数与独立SQL施加角色、标题及质量成员约束后的BM25一致。全部12条默认get/context拒绝，复核get/context可读；10个有保留兄弟片段的父上下文均验证不含隔离成员且缺口未被填回。源重放复用冻结解析器，非独立事实校准。

最终完整827项测试通过，新增数据质量/浏览测试12项；既有文件/SQLite ResourceWarning仍存在，不称零告警，无新增本轮同类告警。JS语法检查通过。新命令--help实际可用。R4冻结590题未改，460条gold引用新增隔离影响0，130题gold为空单列；不是题目、安全gold或农业主题终审。

真实HTTP两版均通过六种范围计数、12项分页集合、默认与复核查询、12项默认上下文拒绝/复核读取和同父保留缺口；非法scope/旧view令牌400，外部Host403。02首次探针在端口就绪前退出connection refused，失败日志_http-02.log保留；确认既有服务仍活跃且/api/info成功后同一PID上重做，_http-02-ready.log及proof02通过，未因超时或断连重启活任务。

数据服务启动均核实旧PID命令后SIGINT：98626→183→1247；优化后服务实际PID1247、端口8767，raw基座rebuild-20261020-01-full，当前统一/质量层读活动指针。浏览器实际查看默认802,956和12项待审、打开数字片段，并在02激活后重载，核对待审标签与布局；截图_review-browser-02.png留受控interim，未提交Git。服务重启后存活不作永久保证，保留启动信息与入口。

## 交付、检查与限制

结论与入口：docs/research/source-integrity-20261103-02/progress.md、report.json、release_manifest.json、ADR-0021、README。原文/SQLite/完整checked清单/日志/截图在data/processed/source-integrity及data/interim/source-integrity-20261103-01/_*，只有metadata和哈希归档；不公开项目、训练数据或对话材料。

新文件先git add -N后diff --check通过；根目录白名单通过，30个当前改动文本经既有凭证形状检查通过，40个交付artifact绑定核验一致；.env的RAED_TEACHER_ENABLED仍false。没有教师请求、成本、训练、GPU验证、专家身份或新增权限。最终冻结会话及暂存对象仍做验证和凭证/路径检查；归档前verify-all已通过114个会话、1504个对象引用。

正式R1确认0；R2独立Hit@5及CI未测量；R3正式0、专家接地率与CI未测量；R4正式0，候选590/4维/130农药仍待真实专家。默认候选802,956不等于合格数据；最低原文角色补量195,593与临时默认范围缺口197,044分别保留，均未扣其他质量损失。已签署任务书、真实专家、独立咨询qrels、R3用途/调用及实际审核证据仍缺；当前不以其缺失停止其他数据工作。

本轮最终会话为2026-11-03-source-integrity-remediation，冻结上述结论、源码/配置/活动指针、02 metadata和验证结论；随后verify-all、暂存检查、提交与SSH推送，实际结果由CLI和最终回复记录。提交可用git log -- docs/ai-sessions/2026-11-03-source-integrity-remediation/manifest.json定位，文档不循环嵌入自身SHA。后续继续正文主题/低信息片段、定向合法补源和独立咨询/审核准备；总目标保持active，未宣布数据部分完成。
