# Wiki章节隔离与当前知识视图整改

2026-11-03。基线`38dda66`，起点工作区干净。用户持续总目标保持active，当前阶段继续只处理数据，暂不推进完整系统/训练/GPU/R7；用户已说明暂无领域专家和48GB设备。本轮不新增正式R1/R3/R4，独立R2、专家接地率及其区间未测。

## 数据发现与规则修复

剩余16条Wiki语言异常中，10条位于中文站点的外文书目/参考列表，另外6条为英文正文中的外文标题、术语、学校/地名/机构原名等异文（按原文上下文描述，非专家语种金标）。前10条不能靠改成英文正文解决；后6条保留原字形与未定语种，只对来源站点标签相容的Latin范围提取词表提及。

修复旧切块器遗漏“參考”“參考來源”“書目”“著作與論文”“進一步閱讀”及Publications/Selected publications/Selected works等精确章节名称，方法升级为`wiki-source-paragraph-pack-v4`。新来源节点策略见[ADR-0018](../../adr/0018-wiki-nonprose-selection.md)。仅对NFC、大小写与空白作规范化，不按字符串包含宽泛过滤“Reference evapotranspiration”等正常正文标题。

全量核查当前11,488条Wiki选择成员、4,345个派生父记录，逐层绑定原始归档wikitext、解析库、派生父记录、当前chunk文本/doc_version/跨度以及真实Heading节点。发现59条位于上述限制章节：Selected publications 21、Selected works 4、Publications 22、著作與論文5、參考4、書目1、參考來源1、進一步閱讀2；某条可同时被祖先“參考來源”和子节“書目”命中，章节计数不与片段数简单相加。

Publications章节中也有出版活动、出版物用途的叙述，59条不是59条逐句确诊的错误事实。本次为可逆的章节范围隔离，等待必要时按段落重新审查；未测语义误删/漏检率，不能称专家质量验收。已逐条查看59条的章节、长度与起始文字以核对范围，批量正文留本地，不进Git。

标题前解析器补入的空行不污染前一正文块；HTML容器里的嵌套Heading也绑定包围它的顶层语法节点。标题内引用计数器可能由全文编号2在独立标题重解析时变成1，只对齐计数器，不改冻结标题。字面`##`行未证实为语法Heading时不据此改变章节。来源节点的偏移是归档规范化wikitext/冻结解析文本的Unicode字符位置，不是原始bz2/XML字节；未重放整个原始压缩dump。

## 实际构建与成员约束

`wiki-sections-20261103-05`审查输出逐条checked和exclusions；旧01–04在来源标题边界核验处失败并保留，不作为完成证据。代码修正空行边界、嵌套标题和引用计数器后，05完成全部成员核对。

新选择视图`global-selected-41-wiki-sections-20261103-index`沿用同41批、17物理索引、冻结来源族/拆分和既有词面闭包/JATS隔离，只从完全相同的旧选择集合减去59个ID。构建数量1,011,524，比原工程1,011,583减少59；父上下文507,330，比原减少2。未裁剪原chunk、改写原件/ID、重分test或授予新的训练/教师权限。

当前逻辑语料SHA：`474d8f7de88bd3ee7856fffa09907e240274e4dd31391b29b79a063221071206`；selection.sqlite SHA：`d9afa7994d3e3a9d4757a0321243bc89033c4cfd61bfb294bc31e8e8892dc8c7`。物理叶索引保留历史内容，当前检索统计、分页、详情与上下文只消费selected成员；不能直接把物理叶总数当当前成员数。

独立Wiki复核使用另一套全文标题事件定位，未调用发布方范围/重叠函数，逐项重算全部11,488条与59个排除ID、跨度、章节路径及计数。双方共享冻结标题名称策略和已批准的mwparserfromhell 0.7.2解析器，不能称为独立领域专家复核。

59个移除ID与原590题R4候选中的证据ID没有交集。R4原文件未变，仍是候选590/4维/130农药、正式0，不能据此推断其余验收条件均已通过。原语言问题4,696条中有12条属于本次59条移除集合（最初10条书目，以及2条带解析标记的英文出版物章节）；新版本保留4,684条语言问题，12条退休原因单独落盘，旧记录不删除。准备issues的01试跑曾错误预期只退休10条而断言失败；02按实际成员集合生成、合计4,696并逐条绑定排除依据，不用臆测数替代输出。

## 复现入口

```bash
PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/audit_selected_wiki_sections.py --root . --run-id wiki-sections-20261103-05
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -c "from raed_agritrust.selection_view import build; build('.', 'configs/acquisition/global-expansion-20261024/frozen-selection-41-wiki-sections-20261103.json', 'global-selected-41-wiki-sections-20261103-index')"
PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/audit_selected_index.py --root . --config configs/acquisition/global-expansion-20261024/frozen-selection-41-wiki-sections-20261103.json --run-id global-selected-41-wiki-sections-20261103-index --output docs/research/wiki-sections-20261103-05/independent-selection.json
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python data/interim/wiki-sections-20261103-05/_prepare_language_issues.py
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python data/interim/wiki-sections-20261103-05/_activate_verified_index.py
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/reconcile_language_fields.py --root . --run-id language-reconciliation-20261103-06 --issues data/processed/language-review/language-current-issues-20261103-02/current-language-issues.jsonl
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/build_scoped_fields.py --root . --run-id scoped-fields-20261103-04 --language-release data/processed/language-review/language-reconciliation-20261103-06
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python data/interim/wiki-sections-20261103-05/_activate_quality_and_http.py
PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests -v
/Users/wangchunbo/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node --check src/raed_agritrust/dashboard/static/app.js
```

复跑使用新run ID和新输出位置，不能覆盖以上冻结结果。临时日志、检查脚本与未归档候选只留`data/interim/wiki-sections-20261103-05/_*`。已有固定解析器运行时、wheel及关键文件哈希复核，没有新依赖、生成API、付费请求或下载源数据，未向教师或公开服务发送数据。SSH remote配置保持指定地址；本机无gh命令，匿名REST可见性请求403，本轮没有独立重新证实远端visibility，不将其写成认证通过。

## 本轮完成状态

构建、独立Wiki复核和全部1,011,524成员的独立选择审计通过。逐条重建完整来源族/词面关系闭包，核对原始行/字节定位、父文本/字段、实际物理文档/词元长度、总逻辑SHA，两个中英文真实查询的top5及分数与全选择文本oracle一致；这不等于独立Hit@5。完整788项回归及JS语法通过。

活动主索引已切换到上述新run，全部59个隔离ID的get和context均拒绝；错误expected-run的CAS负例不改指针。实际切回旧活动版本读取历史成员，再重新激活新版本，59条重新被拒绝。以虾类养殖文章的存活片段验证上下文不回填已移除的参考区间；完整归档父记录继续按独立审查用途保留。上下文指针同步更新为507,330父记录、1,011,524选择成员的按需服务描述。

当前语言范围重跑为`language-reconciliation-20261103-06`：1,536个AGRIS字段语言记录、536条AGRIS部分待审、2,596条Wiki解析标记诊断、6条Wiki部分正文范围、10条JATS部分字段范围，共4,684条。全部保持非专家金标；没有“语言准确率100%”或专家混淆矩阵。6条新Wiki部分范围共17处异文词元出现（非唯一语词数），JATS仍70处；05试跑报告曾把Wiki新增17处合并进名为jats的汇总栏，已分来源修复并以06重新冻结，05及其字段试跑03不激活。正文及分段本身不因汇总修正改写。

本版可处理范围4,305条、无支持范围379条；旧“不支持”群中1,688条有部分可处理范围，不代表这些整条已获语言/质量验收。`scoped-fields-20261103-04`已激活：作物1,477、地区1,359、生育期626、条件713条提及；旧“不支持”群相应613/121/356/253。各字段可重叠，不相加为正式数量。05/06语言JSONL完全一致，03/04字段JSONL完全一致，实际验证仅修正聚合及其绑定，不改正文结果。

全部4,684条侧表ID、文本SHA和doc_version与当前选择逐条核对；6条Wiki异文词元范围不进入可处理字段范围。真实临时loopback HTTP返回当前总数1,011,524及新部分正文诊断ready；移除ID的context和quality返回400，外部Host403。服务器在finally停止；既有服务未重启。本轮未做浏览器视觉检查，不复用历史截图。检索/字段/上下文的当前入口是活动指针；旧百万字段层与全量质量台账仍绑定旧快照，未伪称已重新全量校准。

机器结果与全部当前入口绑定见`report.json`、`release_manifest.json`；原始/批量数据只在受控本地目录。历史基线交付被标为historical，不得把旧资格表直接套在新快照。未再次运行全量语言识别金标或语义去重，农药标签/安全条件仍待补足。

R1正式确认0、工程知识仍待全面质量/权利/去重验收；R2独立Hit@5未测；R3正式0、专家接地率未测；R4正式0。下一阶段继续切块独立性、部分语言字段、来源权限范围和农药适用条件证据。真实专家不存在与教师门禁/逐用途授权缺口保持原状态，不借此停止可独立执行的数据工作。
