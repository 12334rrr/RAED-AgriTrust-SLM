# 2026-11-03 标题范围风险整改、检索隔离及审核材料包

## 可见需求与当前约束

用户要求完整读取并实际执行prompts/COMPLETE_DATA_FROM_CURRENT_BASELINE.zh-CN.md，从当前快照和稳定审计继续数据处理、代码、验证与交付；持续执行独立已授权工作，只有R1–R4全部有合格证据才宣布数据完成。用户同时要求项目总目标持续推进。最新澄清原话：

> 先处理数据问题 先不进行完整的系统的问题

> 目前没有 先处理数据问题

后句回应领域专家与真实48GB设备是否已有。继续总目标active，当前只推进数据；不重复询问，不开展训练或完整系统效果验收，不伪造专家、许可、gold或硬件。泛化授权不等于取得第三方数据用途权利。R7原文歧义保留，暂不推进确认。

本记录是本轮可见交互、行动和简要依据摘要，不是客户端全量导出，不保存隐式思维链。遵守AGENTS.md、.claude/CLAUDE.md及逐用途数据权利规则；沿用private SSH remote，未公开上传资料。

## 起点及实际变更

起点HEAD5235ec84f6d9aee15ba58fd228cab447879be1a3，工作区干净。活动选择global-selected-41-wiki-sections-20261103-index，总数1,011,524；原文角色804,407、普通问答207,117，尚非合格R1。当前角色、语言和字段层已是前轮绑定版本，不重复拿旧基线当新资格证据。

1. 对全部300,213个原文角色父记录逐条读取冻结payload/title并检查哈希。策略输出字面命中及原始Unicode坐标，不把关键词当领域相关性金标。
2. 初版title-scope-20261103-01标223父/1,476片段；核对实际标题发现农场、粮食安全及水稻污染等接口被覆盖。先记录独立会话2026-11-03-title-policy-initial，保存初版源码、配置、manifest、report，再修订v2。
3. title-scope-20261103-02采用新策略，但运行后发现CLI默认仍指旧配置；核实活跃PID97571后主动SIGINT，退出130。未删除目录，不复用ID，也不是把长任务当超时重启。默认配置修复后启动03，完整结束。
4. 03暂标218父/1,439片段，默认范围802,968；与初版集合比较保留5父/37片段。399,587片段仍未识别标题主题，不能宣布农业相关性通过。source-role804,407及最低缺口195,593仍保留；临时范围缺口197,032可随真实复核变化。
5. title-review-packet-20261103-01完整结束：160个AGRIS父的原字段摘要与58个JATS父的58份原XML重放；218父均有来源摘要、全部片段ID、最多3个完整例子。专家身份/结论/批准跨度留空，不冒称金标。
6. 实现TopicView、默认CLI范围及/api/title-review看板统计。成员约束先于BM25统计和评分，get/page/context同样受限；临时风险成员可在topic_review单独查阅，原文角色、普通问答和完整工程历史均保留。未新增任何用途放行。
7. 新独立验证脚本重放全部字面证据、decision哈希、角色parent哈希和片段权重；独立SQL计算受限postings的BM25，三个真实查询ID/分数一致。全部1,439个风险成员默认get/context拒绝、复核get可读，审核包集合吻合，成功后才激活active-title-review.json。
8. 590题冻结候选未修改；460个gold均在当前原文角色且本次风险标记命中0，130题gold为空单列。未据此宣布农业题目、安全gold或独立检索验收。
9. 补存初版发布脚本：只还原CLI默认配置路径，SHA256严格等于初版输入清单37dcf39144cd88ed94728fa229aadfba5961e6597655db067d866540a79a846c；存为interim/_initial_audit_recovered.py并在本轮归档。旧会话对象未改写。

## 实际运行及验证

环境/解释器：/opt/anaconda3/envs/raed-agritrust-migration/bin/python，Python3.13。原有mwparserfromhell0.7.2本地runtime用于完整回归，无新依赖。本轮没有外部网页采集、教师生成、付费调用、GPU或训练；RAED_TEACHER_ENABLED复核仍false。

已执行的主命令（环境前缀均为PYTHONPATH=src，回归另加下列runtime）：

```text
scripts/audit_title_scope.py --root . --run-id title-scope-20261103-03 --policy configs/data-quality/title-scope-v2.json
scripts/build_title_review_packet.py --root . --title-release data/processed/title-scope/title-scope-20261103-03 --run-id title-review-packet-20261103-01
scripts/validate_title_scope.py --root . --release data/processed/title-scope/title-scope-20261103-03 --packet data/processed/title-review-packets/title-review-packet-20261103-01 --previous data/processed/title-scope/title-scope-20261103-01 --output data/interim/topic-scope-20261103-01/_independent-title-proof.json --activate
scripts/query_knowledge.py 'wheat irrigation soil'
scripts/query_knowledge.py 'diabetic patients' --scope topic_review
data/interim/topic-scope-20261103-01/_http_title_proof.py
PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src python -m unittest discover -s tests -v
/Users/wangchunbo/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node --check src/raed_agritrust/dashboard/static/app.js
```

03、材料包、独立验证、两条CLI及HTTP探针均退出0；回归815项通过，最终日志Ran815/OK。已有套件的文件/SQLite ResourceWarning仍存在，不称零告警，本次标题测试无新增同类告警。最初PATH上的node命令退出127，改用既有受控绝对路径语法检查通过，没有为此安装组件。独立SQL验证是工程正确性，不是Hit@5或专家相关性。

临时HTTP服务已在finally关闭。8765/8767原持久数据服务均未运行，于本轮以既有完整raw基座启动8767服务，PID98626，启动日志和命令保留interim；实际8767的当前工程计数1,011,524、标题候选802,968、待审1,439和新app.js均已核对。raw基座与当前统一选择分开说明；本轮没有浏览器视觉验收。进程状态不作为不可变永久事实，重启命令见项目入口。

## 证据、检查与交付范围

本轮全部探针、原始查询结果和日志在data/interim/topic-scope-20261103-01/_*；两版完整标题行、SQLite和审核包在data/processed/title-scope及title-review-packets，保持受控本地。Git只保存代码/配置、ADR-0020、结论报告、绑定manifest、活动标题指针和会话快照。README已补当前范围及未完成限制。

交付报告：docs/research/title-scope-20261103-03/progress.md、report.json、release_manifest.json。发布前git add -N纳入新文件后git diff --check通过，根目录白名单通过，25个当前改动文本经既有凭证形状检查通过；不会把.env或原始SQLite/JSONL加入Git。收尾还检查新会话及最终暂存路径。归档前verify-all已验证112个会话/1467个对象引用；最终新session及验证结果由本轮CLI生成和最终回复记录，不编辑旧对象。

最终session使用唯一2026-11-03-title-scope-remediation，冻结本记录、结论、源码/配置/指针、03及审核包metadata和验证结论；不冻结受限原始正文。归档后执行verify-all及暂存diff检查，经配置SSH remote提交和推送，真实提交结果通过git log -- docs/ai-sessions/2026-11-03-title-scope-remediation/manifest.json定位，不在文档中循环嵌入自身提交SHA。

R1正式确认0；R2独立Hit@5和CI未测量；R3正式0、专家接地率及CI未测量；R4正式0，候选590/4维/130农药仍需专家审核。当前没有请求新的授权，亦不将专家缺席当作停止其他数据工作的理由。继续逐片段主题/质量、短片段/数字缺陷、定向合法扩源及独立评测准备；没有宣布数据或总项目完成。
