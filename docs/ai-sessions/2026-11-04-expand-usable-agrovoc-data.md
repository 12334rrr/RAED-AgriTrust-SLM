# 2026-11-04 继续交付现有数据的可用训练出口

## 可见请求及接续

用户原话：“可是之前 就已经让你将目前的数据整理出一部分可以通过可以实际使用的数据了”。可见既有要求包括“将数据彻底加工满足项目的要求”“正式合格0 为什么还是0”，以及按完整数据提示词持续完成实际数据处理；用户已明确“目前没有（专家/48GB），先处理数据问题”。本轮接续上轮真实交付23组的进展，继续加工已有本地来源，不把回复停在解释0。

用户设置的R1–R9整体目标保持active；本轮属于progress，未达到总目标或R1–R4数据完成条件，不更新complete/blocked。记录为可见请求、执行和简要依据摘要，不是客户端正式全历史导出，不含隐式思维链。共享政策、需求及会话协议按本轮上下文完整读取；前序完整数据提示词与活动基线继续适用。

初始HEAD8f966e4，Git干净；private固定SSH remote未改。Python3.13迁移环境、既有mwparserfromhell0.7.2隔离运行时；无新包。磁盘180GiB可用。已有看板PID37615未重复启动；核对命令身份后仅为加载新模块重启为PID46872，loopback8767。其他历史活动快照/原件不覆盖。

## 决策与真实产物

复用本地AGROVOC原ZIP和冻结SQLite，探查完整定义与出处的真实类型关系；不是把1,261,539个标签计为知识。冻结41个农业主题根、语言en/zh、长度及安全规则、80/10/10哈希拆分种子后，全扫14,075定义。先按概念、原文重复及来源作品别名归族，后筛选和生成逐字引用QA，源条件与完整定义保留。

首轮run01得到train128/dev26/test10，真实原始行及导出回放通过，但发布前发现规则遗漏：第三方嵌套引文、2027引用年份、截断首选词和跨URL作品归并不足。没有激活该轮，先以独立不可变会话 `2026-11-04-agrovoc-definition-prepublication` 归档旧源码/配置/清单/报告，再修复并用新配置02/run02重跑；旧输出保留，不为数量改种子。

最终 `agrovoc-definition-training-20261104-02` 已发布：55组（en52/zh3）、36来源作品族；另dev83/test10留在局部保留侧，13,927条隔离、原因逐条保存。55组同时给出knowledge/evidence QA/messages三种视图，不相加为165条。原始68,029个相关RDF物理行独立重放；父关系、首选词、完整literal、出处、Unicode坐标、分族、规则、三关、所有出口与真实索引55个ID全量回放。

本批dev/test尚未全项目跨库语义去泄漏；旧PMC训练和本批dev共享rhizosphere概念（不同原文、非逐字重复），如实记录，未将局部保留侧宣称正式独立评测。网页、API和默认消费者只导出train。旧23组许可/原件/导出/索引再次验证通过，显式消费者仍加载23条。两包未合计为正式R1。

具体许可自动核对FAO六语种AGROVOC内容范围和CC BY 3.0 IGO，仅本机低风险完整定义训练/检索，保留署名、原出处、许可、变化与不背书说明。未知/第三方/联合出处隔离，旧全图用途台账不批量改。人工/专家false；无教师调用、费用、GPU或模型训练，未改.env与教师门禁，没发出外部消息。

官方来源：

- https://aims.fao.org/standards/agrovoc/access-agrovoc
- https://creativecommons.org/licenses/by/3.0/igo/legalcode
- https://www.fao.org/contact-us/terms/en/

web工具代理返回429；随后Python标准库正常读取这些公开官方页面，没有绕过站点认证、验证码或封禁。三份许可HTML及其原SHA/bytes/mtime留interim，是研究证据，不是新增训练原件。现有AGROVOC raw已在看板登记，无新训练正文下载，未重写原始扩展注册表。

## 代码与实际命令

新增typed_definition_training构建/重放、CLI和10项规则/发布反例测试；训练消费者支持两种真实协议，新增显式--manifest，修复完整分页受64候选上限影响的问题。页面按真实许可和来源单位展示；library与验收页动态核验可用数据数量，不让“正式0”遮蔽现有可用训练出口。

以下已实际运行；日志均在 `data/interim/data-expansion-20261104-01/_*`：

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/release_typed_definitions.py build --config configs/data/agrovoc-definitions-20261104-02.json --run-id agrovoc-definition-training-20261104-02
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/release_typed_definitions.py verify --manifest data/processed/typed-definition-training/agrovoc-definition-training-20261104-02/manifest.json
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/consume_source_bound_training.py --root . --batch-size 8
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/consume_source_bound_training.py --manifest data/processed/source-bound-training/source-bound-training-20261104-02/manifest.json --batch-size 8
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/release_source_bound_training.py --root . --manifest data/processed/source-bound-training/source-bound-training-20261104-02/manifest.json
PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests -v
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/verify_data_readiness.py --run-id data-readiness-20261104-03
```

55条真实CPU批次8/8/8/8/8/8/7；旧23条8/8/7。915项回归通过，最终6.534秒。10项新RDF机制/反例测试覆盖第三方URL/DOI、同书多地址、翻译/原文重复归族、未来年份与书名2030区别、完整条件/否定、危险指令、截断词、保留族、实际RDF原件、错误首选词关联、哈希重算后错误答案、未绑定索引及原件变化；另80条同词完整分页无截断。初次测试仅有macOS临时目录/private路径别名错误，测试root.resolve修复后全部通过，没有跳过失败。

新CLI --help、旧显式manifest消费、当前默认消费均成功；app.js Node语法检查、git diff --check通过。真实HTTP验证summary、中文查询、详情、三种导出逐字节匹配，以及stale view拒绝400。真实浏览器展示55/55/55/36、中文保护性农业完整定义、许可/三关/训练messages并下载，实际 `/Users/wangchunbo/Downloads/messages-train (1).jsonl` 与最终文件SHA匹配；三个唯一命名导出也复制到Downloads。截图 `_usable-training-final.png` 留本地，训练页面tab4标记交付；临时资料库核查页显示可用55组。

严格验收命令退出2（预期未达标），完整性passed，R1严格0/802,956候选、R2 qrels0/Hit@5与区间null、R3正式0/接地率与区间null、R4正式0/460候选/4维/农药0。该旧严格验收器没有将新本机训练协议冒算为正式R1。正式0和可用55分开展示，不能拿新训练数据宣布整体完成。

## 归档、限制与后续

完整定义、原件、图、索引、许可HTML和截图只保留受控本机；Git仅源码、配置、结论、元数据和脱敏会话快照。交付索引：`docs/research/agrovoc-definition-training-20261104-01/{progress.md,data-evidence.json,delivery_manifest.json}`；使用入口 `docs/data/agrovoc-training.zh-CN.md`、http://127.0.0.1:8767/training-data 。

本轮最终归档后执行verify-all、根目录白名单、凭证/暂存路径及diff校验，再以固定SSH remote提交推送。提交/推送实际结果以本轮最终回复和Git记录为准，文件不自包含其最终commit SHA。任何未过检查不得提前声称成功。

全项目事实准确率、语义重复召回、独立R2、专家R4、真实R3仍待完成。当前无真实领域复核人、48GB算力、经核实任务书和R7确认；教师范围/预算/门禁尚未具备完整执行证据。本轮不重复询问，继续可独立的数据工程。下一步继续现有候选的质量与许可扩量、跨包语义族核查及独立评测证据建设；不得把普通规则QA当正式蒸馏。
