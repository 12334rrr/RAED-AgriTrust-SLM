# 来源角色、短上下文与真实分组检索

2026-11-03，基线d7f171a、工作区起点干净。持续总目标保持active，当前阶段按用户要求只推进数据；领域专家和48GB设备暂无，未推进训练/GPU/完整系统验收或R7确认。

## 全量来源角色结果

逐个核对当前507,330个父记录的完整payload哈希、长度及对应选择成员，共1,011,524条；父角色不是从片段词表或长度猜测。结果如下：

| 来源材料 | 当前片段数 | 当前资格含义 |
|---|---:|---|
| 研究摘要 | 349,584 | 原文角色候选，非正式质量合格 |
| 研究全文 | 443,394 | 原文角色候选，非正式质量合格 |
| 百科参考正文 | 11,429 | 背景参考候选，不是专业适用结论 |
| 未验证普通问答 | 207,117 | 工程/复核材料，不充当原文权威证据 |

原文角色上界804,407，按当前规则距离百万至少缺195,593，且尚未扣农业相关性、独立理解、事实/时效、授权适用范围、语义重复和安全等损失。正式R1确认仍0，不能把804,407当合格数或把工程1,011,524当百万验收。历史rights trace中对Mxode某来源的186,267条用途统计不是全部普通问答人口，本轮按全部父记录重新取得207,117，不混用两种分母。

策略见[ADR-0019](../../adr/0019-source-role-candidates.md)。未知类型、错误评测来源布尔标记、纯题录、未审核网页及评测派生来源分开，不能自填一个类名变成知识或训练授权。新角色库只附加分组，主索引、既有原文/ID、来源族/拆分、语言字段及其指针不改；raw未删除或新增下载。

## 103137条短文本复查

复用旧全量扫描的under-80标记前，先验证旧qualification数据库和扫描代码哈希，再以SQL逐项比较全部当前原行签名，证明当前是原快照的未改写子集，且每个当前ID都在旧资格表。随后对全部103,137个被标记文本重新量长和核对text SHA；没有声称重新扫描所有未标短行的长度。

102,770条是普通问答，均完整覆盖各自现有父记录，未拼接其他问答或靠长短判真假。剩余367条为353个Wiki片段和14个JATS片段；14份JATS原XML均重新校验字节哈希、解析content、source_positions与原文哈希，原跨度逐字匹配。

| 复核诊断 | 数量 |
|---|---:|
| 普通问答，不能作原文知识 | 102,770 |
| 完整句式短，不因长度自动判失败 | 252 |
| 主语需结合父主题 | 35 |
| 标题需正文 | 5 |
| 声明/许可元数据 | 4 |
| 引用尾段/数据链接需实际内容 | 3 |
| 引导句需后续内容 | 1 |
| 其他短原文仍需审查 | 67 |

这是机械形状与来源诊断，不是专家语义独立性或真实性金标。2处疑似数字表面损坏只保留待审，没有猜填、替换或把它们转成剂量证据。父文前后各160字符只作受控复核背景，明确不是gold支持。Wiki上游坐标与JATS解析文本坐标已明确隔离，不能拿一种位置解释另一种文本。

最终输出`data/processed/short-context-review/short-context-20261103-03/`。01因使用了精简provenance中不存在的parent_chars字段而中止；02改读冻结完整metadata，03增加跨坐标类型保护；历史输出保留。角色01常规分组后发现空角色零除边界，先冻结源码和报告，再修复并完整重跑为02；两个角色SQLite字节相同，证明分类数据未因空结果处理改变。短02/03逐行证据也经字节对照，数据不因坐标保护变化。

## 实际消费与验证

新`active-evidence-roles.json`绑定当前完整选择与角色02清单。RoleView将角色约束放在成员、BM25统计/评分、分页与上下文之前，原文范围不返回普通问答；普通问答可显式作为复核范围搜索，空范围正常返回空。原文范围使用804,407文档、157,732,391词元，而不是全部工程统计；问答分组207,117文档。

两个实际查询“wheat irrigation soil”“水稻 灌溉 土壤”的top5 ID/分数与独立SQL跨物理postings、当前选择、角色成员连接的BM25计算相等。底层tf/length已在当前完整选择审计逐条与原文比较，本轮组合这一冻结证据，没有把角色SQL oracle称为新的全原文语言/事实审核或独立Hit@5。20条真实问答ID在原文范围的get/context均拒绝；真实问答范围和0文档范围查询通过。

旧query_knowledge.py的raw摘要/CropDP演示索引已退出，兼容load_docs只返回空；新命令默认查冻结原文候选，缺少角色清单时返回not_ready/退出2。原ADI表与其他原件仍保留，但没有因旧演示代码绕过用途许可。实际命令：

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/audit_evidence_roles.py --root . --run-id evidence-roles-20261103-02
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/audit_short_contexts.py --root . --run-id short-context-20261103-03 --role-manifest data/processed/evidence-roles/evidence-roles-20261103-02/manifest.json
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/query_knowledge.py '水稻 灌溉' --top-k 5
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/query_knowledge.py '水稻 灌溉' --scope ordinary_qa
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/query_knowledge.py wheat --scope web_discovery
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python data/interim/short-context-20261103-01/_verify_role_search.py
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python data/interim/short-context-20261103-01/_http_role_proof.py
PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests -v
```

所有构建复跑需要新ID，不能覆盖冻结产物。数据/SQLite/结果全文/探针只在受控本地data目录；交付manifest提供确切路径和哈希。无新依赖、生成API、教师传输、付费、GPU或源文件下载。

新增`/api/evidence-roles`，可读分组统计及`q`/`scope`检索。真实loopback HTTP验证两分组返回各自角色的5个结果、空分组200/空结果，错误scope400、外部Host403；临时服务finally正常停止。主工程接口仍1,011,524条。看板“当前统一语料”增加普通问答与原文候选上界说明，JS语法通过；本轮未作浏览器视觉验证，未假称原有服务已重启。完整807测试通过，无跳过。

现有R4候选460个可答题的gold_evidence引用均映射到原文角色，未发现普通问答作为这些gold；130题不可答仍保持gold为空，不把背景混入gold。这只是来源角色检查，未赋予专家、安全或事实资格，也未变更590题及其4维/130农药的候选口径。

## 当前验收与下一步

| 要求 | 当前正式证据 | 目标 | 状态 |
|---|---|---|---|
| R1 | 正式确认0；原文角色上界804,407，工程总量1,011,524 | ≥1,000,000合格片段 | in_progress |
| R2 | 独立Hit@5/区间未测 | ≥85% | not_measured |
| R3 | 正式0、专家接地率/区间未测 | ≥20,000且≥90% | in_progress |
| R4 | 正式0；590候选/4维/130农药 | ≥500正式/≥4维/≥100农药 | pending_expert_review |

本轮正式合格新增0。已把数量上界与真实缺口从工程总数中拆开；下一步继续原文候选的农业相关性、章节/切块资格、数字/适用条件、语义去重与定向补源，不能为凑百万重新纳入未验证问答。专家和教师逐用途授权/门禁依赖如实保留，缺口不能改写为验收成功。
