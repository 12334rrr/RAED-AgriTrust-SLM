# 本轮可见交互与执行记录

日期2026-10-27，Asia/Shanghai；工作仓库RAED-AgriTrust-SLM；归档前基线`d0d1ee144df60fa1969648ef52e05ad67bf5f2b0`。

## 可见需求与记录范围

- 用户本轮原话：“继续完成”。
- 持续需求摘要：按已提供的全球农业数据获取提示词继续实际获取/统一消费，不把候选或计划数充作达标；持续目标为至少100万合格唯一知识片段及数据阶段全部可核查条件，并调查国际农业来源。用户先前明确要求设为持续目标，仍active。
- 本轮再次读项目政策、requirements、README、architecture、会话协议、数据整改入口。保留用户申请书及申请目录；无新增确认要求、无公开服务发布、无教师生成或GPU购买。
- 这是可见请求、关键决策、工具结果与验证摘要；没有客户端正式完整导出，不宣称完整捕获历史，不保存隐式思维链。

## 已执行变化与依据

本轮主结论、来源URL、数量边界、故障和接续入口见`docs/research/global-consumption-20261027-01/progress.md`，稳定索引为777,119条工程片段/16个冻结输入，比原716,408净增60,711。全局777,721输入移出498个确切比较重复、104种跨拆分闭包冲突，正式R1/R3/R4不据此升级。

新增独立canonical审核、条件原子激活、串行发布入口与词面覆盖盘点。先完整消费AGRIS形成734,797，后纳入三份已原文核验的PMC版本形成777,119。v3报告和初始/连接关闭后源码分别建立immutable会话；v4加强全部原始字段与111条历史补齐父身份/跨度/拆分/SHA核验，实际全量通过后更新同一物理索引的审核指针。旧v3报告和来源仍保留。实际中文/英文查询各5项及获取API新增状态可见，不当成独立Hit@5。

南疆覆盖明确分词面、QA和未分类来源。同文档共现棉花12、小麦2、林果5、设施蔬菜1不能证明技术适用性。官方PMC五个完整声明日期查询、四作物去重847ID，扣17已持有/5已发计划后825。旧农业查询版本子表只找到381，初步scope未发出传输；再扫描本地官方12库存分片9,439,817行，825全部找到最高版，另起scope-v2和真实获取/规范化/逐篇许可续跑。未改宽泛队列冻结范围，未来重叠仍须全局去重。

CGSpace008的401来源封禁保持：224计划只有61验证/1拒绝/162未试；本地消费29PDF(1854页)、32TEXT。004—007的476TEXT和439成功PDF另做关联；所有已验证原件SHA/字节复核，失败3PDF保留。806份完整绑定TEXT首12,000字符观察得到88个窄许可声明候选，仍隔离不授用途；1076旧schema行另列未审。原目录字段和许可URI不自动放行正文及第三方内容。

六个来源调查增量含南疆PMC、CGSpace、官方新疆技术页、中国农业信息网、EuropePMC文档、USDA Ag Data Commons。官方网页可读/搜索片段、下载权限、逐用途放行各自独立；EuropePMC文档403未绕过，农业信息网直接打开400没有伪装全文快照。USDA只作官方政策/API调查，未虚报取得数据。

新原件与消费视图已登记看板，原登记基线22,916项字段/顺序保持，观察33,353项字节/mtime一致。五个检索对象JSON误用数组预览，追加正确file_asset副本并记录别名，原冻结错误不改；两路径不算两次获取。原始文本/明细在本机，Git仅代码、配置、台账、报告和内容寻址证据。

## 实际命令与结果

环境：`PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python`；公开元数据/原件均零支出，无新依赖、外部教师/embedding、训练或GPU调用。

- `scripts/audit_consolidated_index.py --config configs/acquisition/global-expansion-20261024/consolidated-canonical-supplement-20261027.json --run-id global-consolidated-supplement-20261027-01-index --output docs/research/global-consumption-20261027-01/agris-union-audit.json`：13批次全量通过。
- `scripts/publish_canonical_index.py --config configs/acquisition/global-expansion-20261024/consolidated-pmc-followup-20261027.json --run-id global-consolidated-pmc-followup-20261027-01-index --expected-active-run global-consolidated-supplement-20261027-01-index --audit-output docs/research/global-consumption-20261027-01/pmc-union-audit.json`：构建、v3独立审核、激活已完成。父PID18253实际终态，不再重跑。
- `scripts/audit_consolidated_index.py --config configs/acquisition/global-expansion-20261024/consolidated-pmc-followup-20261027.json --run-id global-consolidated-pmc-followup-20261027-01-index --output docs/research/global-consumption-20261027-01/pmc-union-v4-audit.json`：v4完整字段复核通过，父PID54513已终止；随后显式调用`canonical_activation.activate`，expected-current同一16批次run，原子绑定v4报告，条数不变。
- `_audit_article_release.py`具体参数及日志留本轮interim的`_pmc02-audit-process.json`、`_pmc03-audit-process.json`：13235/14162全部span、raw及实际ID复核通过。
- `scripts/audit_core_coverage.py --run-id global-core-coverage-20261027-04 --input-run global-consolidated-pmc-followup-20261027-01-index`：777119全行完成；此前13批次成功v1/v2报告保留，失败run01不计。
- `scripts/discover_pmc_broad.py --config configs/acquisition/global-expansion-20261024/pmc-south-*-discovery-20261027.json --run-id 对应独立发现ID`：实际分别执行xinjiang、cotton、wheat、orchard、protected-vegetable五次（通配符只是此处命令摘要，实际命令清单保存在`_south-discovery-process.json`与`_south-crops.log`）。官方查询完整叶返回数分别1927/480/514/402/162。
- `scripts/select_pmc_inventory.py --plan configs/acquisition/global-expansion-20261024/pmc-inventory.json --search data/interim/global-consumption-20261027-01/_south-priority-full-remaining.json --run-id global-pmc-south-inventory-selection-20261027-01`：12分片/9439817行/825已匹配/0缺失。
- 定向任务已启动父PID44369、获取子PID44370；`_priority_runner.py`串行执行`_priority-workflow.json`中的实际完整argv，先acquire_pmc后release_licensed_articles；计划/命令/运行器均冻结hash。**不要重启现有run**，观察其状态和子PID；24h观察到期保留子进程。
- `normalize_cgspace_pdfs.py`参数见`_cgspace-partial-pdf-process.json`；`normalize_cgspace_recovery_text.py`使用window008-partial及held-windows004-007配置，各独立run已完成。全原件验证程序`_summarize_cgspace.py`和许可观察程序`_cgspace_front_grants.py`留本机，后者源码纳入本session内容快照。
- `python -m unittest discover -s tests -v`：最初551通过，增强后553通过，日志`data/interim/global-consumption-20261027-01/_tests-v4.log`；运行摘要与hash见`validation.json`。
- 真实本地HTTP `/api/global-index`中英查询各5结果；`/api/acquisition`已读到新索引、南疆覆盖/定向任务和已处理CGSpace视图。未新增UI布局功能，无新浏览器布局截图声明。
- 初步暂存97个显式审核文件，72个JSON解析、diff检查与有限凭据模式扫描通过；根额外`.cache`/`.workbuddy`经`git check-ignore`验证为允许的既有工具状态，不移动/删除。最初白名单检查未考虑此政策例外，修正检查后通过。
- 配置SSH remote仍`git@github.com:12334rrr/RAED-AgriTrust-SLM.git`，`git ls-remote origin HEAD`返回基线d0d1ee1。`gh`不可用、匿名GitHub API403，因此本轮没有取得新的认证isPrivate查询结果，也不把403当private证明；保持此前配置的私有仓库及SSH远程，未更改可见性。
- 新不可变主session建立后执行`verify-all --root .`、重复暂存路径/JSON/凭据/diff检查，再普通commit及SSH push。此记录在这些后续命令前冻结，结果以CLI实际输出和包含manifest的新Git提交/最终交付为准，不虚写已推送SHA。

## 故障、隔离与继续项

coverage第一次遇旧署名string退出，保留partial；改为未知来源后通过，不假设权威。初始SQLite资源关闭和测试路径解析修正均有旧源码/报告快照；v4执行前查到split_groups真实列名group_id纠正，真实审核通过。CGSpace首次声明探针因旧schema退出，另起新run审明确契约，未伪装全审。一次不存在iter_rows导入在import时退出，无数据变化。以上不消除用途与事实审核缺口。

宽泛PMC父71521/子4571（实际阶段以状态为准）、许可消费者71522、英文维基40699和GOV.UK34143持续运行，定向825任务独立推进。最新检查点不是全部世界农业数据完成证明。仅查已知项目PID/comm/运行时间/CPU，不导出全机进程参数；不因旧状态或观察到期杀健康进程。

下一步继续：取得定向正文并逐篇许可消费/独立原文审计，然后新版本全局闭包合并；消费后续宽泛PMC/维基/GOV.UK；完善CGSpace完整出版物许可/例外与数值定位、其他国家和USDA结构化支路；继续语义/安全/相关性校准和逐用途合格认定。百万正式R1、独立R2/R4、R3与训练均未达标，不结束持续目标。没有请求新付费、人工前置或定时任务。

## 收尾可见结果补记

主session创建后`verify-all`实际通过67个manifest、520个归档对象。后续暂存检查实际通过131文件/75JSON/28,815,981字节，根白名单（含已忽略工具状态）、禁止路径、有限凭据模式及diff均通过。人工复核发现两份新规范化运行自动生成的`reproduction.md`仍为旧Windows通用配置模板；保留本机、移出暂存，不作为本轮实际命令，实际argv和环境已在上文记录。将本补记、主报告补充及检查摘要再次独立冻结，随后按CLI实际结果提交/SSH推送；推送SHA由Git日志定位，不自包含。
