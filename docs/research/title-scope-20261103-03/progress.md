# 当前原文候选的标题范围整改

2026-11-03。接续基线提交5235ec8和当前稳定选择global-selected-41-wiki-sections-20261103-index；按用户最新要求优先数据，不开展学生训练、完整系统效果或48GB验证。用户已明确暂无领域专家及设备，不重复索取，也不伪造签认。总目标继续active，数据阶段未完成。

## 已执行结果

当前工程选择仍为1,011,524片段、507,330父记录，41批、17个物理来源；原件、旧索引、来源族和拆分没有改写。来源角色上界804,407片段（300,213父记录），普通问答207,117片段单独保留。原文角色离百万至少缺195,593，未扣事实、相关性、时效、授权与其他质量损失。

逐父记录核对冻结标题及payload后，source-title-risk-review-v2暂标218父记录的1,439片段待审，默认agri_candidate范围剩802,968片段、157,438,054个既有分词长度单位。当前临时范围距离百万197,032，标记可逆，不把它解释成确定永久损失或新合格数量。

| 标题字面状态 | 父记录 | 片段 |
|---|---:|---:|
| 农业/安全线索，未校准 | 120,637 | 256,943 |
| 食品背景线索，未校准 | 35,632 | 146,242 |
| 混合农业/安全接口，待审 | 36 | 196 |
| 未识别主题，待审 | 143,690 | 399,587 |
| 临床与食品标题，临时复核 | 100 | 637 |
| 临床标题，临时复核 | 75 | 575 |
| 工业设施同名标题，临时复核 | 43 | 227 |

没有作物词不等于无关；有农业词也不等于农艺适用。标题判断未覆盖逐子片段语义，专家Precision/Recall和农业相关率均未测量。特别是399,587条未识别主题不能作为相关性已过关。

初版01曾标223父/1,476片段。实际观察到水稻放射性污染、废水下游蔬菜农场、农场妇女疫情决策、粮食安全等接口被覆盖，先以独立不可变会话保存初版源码，再补充接口并完整重跑03。独立集合比较证明保留5父/37片段；初版未激活。02在发现CLI默认配置仍是v1后对已核实的实时PID主动SIGINT，保持未完成目录，未覆盖或复用ID。详见ADR-0020。

初版发布脚本只发生CLI默认配置路径修订，已从当前源码还原该单处差异并核对SHA256，逐字节符合01输入清单中的37dcf39144cd88ed94728fa229aadfba5961e6597655db067d866540a79a846c；补存_initial_audit_recovered.py及本轮不可变归档。未修改初版会话、对象或旧输入清单。

## 可复核材料与消费

218个待审父记录均已提供可追溯摘要：160个AGRIS父记录按归档摘要字段及原语言标记定位；58个JATS父记录重放58份原XML、source_positions及原文哈希。审核包还包含全部1,439个片段ID、每父最多3个完整片段例子、源标题证据与坐标。这里的“摘要齐备”不保证摘要支持所有子片段。

审核包位于受控本地data/processed/title-review-packets/title-review-packet-20261103-01/review.jsonl，专家身份、结论、批准跨度和审核记录引用均为空；不能称作金标或已批准恢复。原文/JSONL/SQLite不进入Git，交付manifest记录其哈希、字节数和mtime。

TopicView继承已有冻结选择与角色约束，把标题范围加在BM25的N、平均长度、DF和评分之前，get/page/context也受限。默认query_knowledge.py使用agri_candidate；topic_review提供受控待审范围；original_evidence与ordinary_qa保留显式角色复核入口。未知权限仍隔离，未增加train/distill/external_teacher/redistribute权利。活动基线或角色不匹配时失败关闭。

## 真实验证

- 独立实现重放全部300,213行的标题哈希、字面命中、原始字符坐标、判定与decision哈希，关联冻结角色parent哈希及当前选择权重；不是再次运行发布器的review函数。
- 独立SQL对物理postings施加来源角色与标题成员约束后计算BM25；wheat irrigation soil、diabetic patients、水稻 灌溉 土壤三个查询的top5 ID和分数均一致。tf/length依赖此前全量原文索引审计；本次没有声称重新独立标注农业相关性。
- 全部1,439个待审ID在默认范围get/context拒绝；全部ID在复核范围get可读，复核上下文和默认分页通过。审核包成员集合与待审集合完全一致。
- 默认CLI真实返回802,968范围，显式topic_review返回1,439；中间和最终退出码均为0。真实HTTP统计、两个范围检索及逐结果成员核对通过；非法scope返回400，外部Host返回403。原文角色804,407、普通问答207,117、工程总数1,011,524保持。
- 冻结590题未修改，460个gold引用仍是当前原文角色且本次标题风险标记命中0；130题gold为空，仍单列不可答。没有据此签认题目质量、农业主题或安全gold。
- 完整815项测试通过，新8项覆盖临床与食品、农业/兽医/安全接口、未知主题、坐标、空范围、成员/上下文及快照失败关闭。套件存在原有文件/SQLite ResourceWarning，测试结果不是零告警声明；本次无新增标题测试资源告警。
- PATH中的node不可用；随后使用本机已有受控Node绝对路径，app.js语法检查成功。真实HTTP已测，本轮未做浏览器视觉验收，未安装新依赖。
- 本机8765/8767原服务均未运行，已启动8767数据看板；实际检查该端口的当前工程快照、标题统计和app.js均成功。既有raw浏览基座仍是rebuild-20261020-01-full，统一工程与标题层读取当前活动指针，不以旧基座替代当前计数。进程启动信息在本轮interim目录；不保证进程跨机器重启仍存活。

## 复现入口

Python3.13：/opt/anaconda3/envs/raed-agritrust-migration/bin/python。下列发布命令必须换未使用run ID；旧目录不可覆写。

```bash
PYTHONPATH=src python scripts/audit_title_scope.py --root . --run-id new-title-id --policy configs/data-quality/title-scope-v2.json
PYTHONPATH=src python scripts/build_title_review_packet.py --root . --title-release data/processed/title-scope/new-title-id --run-id new-packet-id
mkdir -p data/interim/new-title-id
PYTHONPATH=src python scripts/validate_title_scope.py --root . --release data/processed/title-scope/new-title-id --packet data/processed/title-review-packets/new-packet-id --previous data/processed/title-scope/title-scope-20261103-01 --output data/interim/new-title-id/_proof.json
# 当前复核指针已存在，不重复加--activate；变更激活须显式更新并复核当前基线。
PYTHONPATH=src python scripts/query_knowledge.py '水稻 灌溉 土壤'
PYTHONPATH=src python scripts/query_knowledge.py 'diabetic patients' --scope topic_review
PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src python -m unittest discover -s tests -v
PYTHONPATH=src python -m raed_agritrust.cli verify-all --root .
```

本次独立验证命令实际使用03、packet01、output data/interim/topic-scope-20261103-01/_independent-title-proof.json及--activate，完成后才发布active-title-review.json。所有探针和原始查询结果保留在该interim运行目录，不进入Git。

## R1–R4与后续

| 要求 | 当前合格证据 | 状态/缺口 |
|---|---|---|
| R1 ≥1,000,000合格片段 | 正式确认0；原文角色804,407，上述临时候选802,968 | in_progress；仍需逐片段语义/质量、权利、去重与针对性原文补源 |
| R2 Hit@5 ≥85% | 独立专家咨询Hit@5/CI均未测量 | not_measured；工程oracle不能代替专家qrels |
| R3 ≥20,000，接地率≥90% | 正式0；专家接地率/CI未测量 | pending_expert_review；另有逐用途、教师门禁和真实生成依赖 |
| R4 ≥500、≥4维、≥100农药 | 正式0；候选590/4维/130农药 | pending_expert_review；仍须真实领域审核、安全依据和逐题修订 |

下一步继续数据质量：对未识别与混合主题做来源范围/正文核对、解决短片段与数字疑点、按实际合格损失定向补取合法原始证据，同时推进独立查询与审核导入。当前没有新增下载、付费调用、教师生成或训练，也未将RAED_TEACHER_ENABLED改为开启。R5–R9保留总台账，按用户当前优先级不扩展完整系统验收；R7口径仍待负责人确认。本报告不宣布数据完成。
