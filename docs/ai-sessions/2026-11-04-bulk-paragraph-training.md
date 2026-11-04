# 2026-11-04 批量整理现有论文并交付正文训练出口

## 可见请求与接续

本轮接续用户“将数据彻底加工满足项目的要求”“可是之前就已经让你将目前的数据整理出一部分可以通过可以实际使用的数据了”，以及持续完成R1–R9总目标的授权。用户先暂停、后恢复目标；恢复后实查此前进程终态及产物，没有因对话中断或等候时间而重启已有工作。上一目标轮为progress：完成真实代码、批量处理和检查点验证，本轮继续修订、验证及交付；总目标保持active，不标complete或blocked。

本记录为可见交互、命令与决策摘要，不是客户端正式全历史导出，不包含隐式思维链。用户已明确暂没有领域专家/48GB资源、先做数据；本轮不重复询问，也没有把缺专家作为所有工程停工原因。

初始HEAD23fb2de，工作区干净。读共享政策、需求、会话协议、README/架构与最近记录；继续遵循完整数据提示词和ADR0006无新增人工路线。配置private SSH remote保持`git@github.com:12334rrr/RAED-AgriTrust-SLM.git`，未公开项目或上传原文/训练数据。Python3.13迁移环境及既有mwparserfromhell0.7.2兼容路径；不安装新依赖。

## 实际处理与用途决定

从当前冻结原文视图选择34批PMC源，处理17,455个父文档资格终态。复用既有原件/元数据，不重新下载训练材料；逐篇验证被接纳来源的主CC BY 4.0许可证、官方S3对象MD5、原件SHA、规范化父文本和XPath。部分旧下载计划哈希未在当前配置文件定位到，明确从已冻结的逐篇官方元数据重建校验对象规格，没有编造相同旧计划。其他许可证版本、主许可例外及无法重放项不放行本机train。

仅新增本机train/index；保留作者、版权、原始出处、许可及抽取说明。distill/external_teacher/redistribute维持unknown，旧全图台账不批量改yes；未改.env、未打开教师门禁。每条source_context的作物/地区/生育期/时效不从提及词扩散为适用条件。

完整body段落必须完全落在当前允许的train片段并集，保留原有来源族/近重复拆分及评测保留族排除；排除非body、表格/媒体/图注及嵌套范围、二手引文/boxed范围、源风险/敏感信号等。先有来源拆分，后派生段落；不再把重叠窗口直接当训练行。精确重复只关联，不模糊合并不同数字或基因大小写；另对既有83dev/10test定义做固定词面去泄漏检查，不把这解释为全项目语义召回。

已知原始段落库存694,006，另886父文档未计完整段落库存，记录未解决原因而非当作0。原始01输出112,711段/4,587篇，并完成被接纳来源的原件/许可/导出/索引回放；所有父文档资格终态回放，不声称隔离项原XML均已验证。

## 发布前修订与真实故障检查

原始任务在94,170条/15,085父记录时受控SIGINT，确认PID51401终态（130）、SQLite quick_check及唯一ID后，同一run ID恢复，未重复写入。恢复完成的原始01保留，不把中断当作新版本数量累加。

标题筛查覆盖4,587个实际来源，23个带歧义信号的标题进一步检查。02过宽排除17篇/313段，其中Neolithic导致误隔离相关农业历史研究；不发布02。旧03精炼在来源验证阶段因已确认范围缺陷定向停止PID56124（130），未因超时重启。先归档旧精炼实现，再从已全量验证01做具体工业/人体健康/高风险操作主题和出版声明精炼，保留农业历史/驯化范围。

05曾短暂激活（112,350段），网页回看实际发现旧解析把`10<sup>4</sup>`拼成`104`，并在原始XML确认。立即撤回05活动指针，保留旧产物与代码快照，未删除原件或猜写指数。新增原始标记检查：数字底数上标、数字Unicode上标、未校准富数学整段隔离；化学下标、引用上标和同位素前缀区分处理。全扫首轮112,711段/4,587篇，识别2,987个数学待核候选；不是断言源文数学错误，也没有宣称数学语义召回为100%。

最终06为109,367段/4,576篇，原始01合计3,344条精炼隔离（主题232、出版声明129、数学候选2,987，存在重合不可直接相加）。原件和旧规范化文本保留；旧阅读库/全量候选的数学表示传播仍待后续处理，页面/指南已补说明。4,576个不同URL/文档ID中有4,575个可用DOI，1篇保持null；早期把null计入DOI集合基数已纠正，未补造DOI。

## 当前交付与真实验证

实际数据目录：`data/processed/paragraph-cpt/pmc-paragraph-cpt-20261104-06/`。两个非空JSONL：109,367条records知识/定位与同109,367条cpt-train文本训练，不能相加。还包括SQLite成员/用途/资格、逐条精炼排除、原始数学标记证据、源审计/输入输出冻结manifest和16分片实际BM25。

稳定源审计由原manifest、实际成功日志、生产器及所有输入/输出哈希绑定后复用，不是只读手写bool。06验证再次按原JATS重放剩余来源及许可、实际段落/正文/训练、资格/排除、数学证据和物理索引成员，全部通过。CLI旧字段declarations_quarantined表示全部精炼隔离，精确类型以report.refinement.reasons为准，未把3,344都说成声明。

937项软件测试通过，最终7.977秒；反例涵盖完整跨度、未知用途、原件/元数据/校验和变化、媒体/非body、来源/保留族、数字和基因大小写、声明/主题过宽、重哈希假正文、未绑定索引、过期view、伪造专家/数量/稳定源日志以及指数/化学/引用区别。不是领域事实正确率或独立Hit@5验收。

CPU实际完整读取109,367条，共3,418批，末批23条；显式manifest和当前活动指针默认消费均通过，没有执行模型训练。真实HTTP及浏览器：页面显示109,367/4,576，wheat命中11,521段；详情含原件位置、许可与仅放行段落上下文；数学变形旧CID和stale view返回400；旧55组证据QA保留。

知识导出495,732,122字节，CPT导出288,511,314字节；HTTP按1MiB流式读取核对完整SHA。浏览器实际下载`/Users/wangchunbo/Downloads/cpt-train.jsonl`，SHA为951da8b8e1e9a9177548b52d0695b2c8f5f077c274ec4ed8023270e70085e14f，与最终文件一致。截图`data/interim/source-quality-expansion-20261104-01/_text-training-final.png`留本机，tab6标记交付。

曾实测发布/回滚到无CPT/恢复，确认原55组仍可加载；数学问题后撤回05，最终只原子发布06。当前`active-paragraph-cpt.json`指向27bf54cc70b7e04402a85bef49b85f93bc3089d0d6b89ebe7236394aa109be83。核对旧看板命令身份后为加载新接口重启一次：PID46872→59887，仍loopback8767。没有重复启动同一数据任务或覆盖既有run ID。

## 实际命令与证据

完整日志/探针位于`data/interim/source-quality-expansion-20261104-01/_*`。以下均已运行；重复已有run ID应拒绝覆盖，复现须新唯一ID：

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/release_paragraph_cpt.py build --config configs/data/pmc-paragraph-cpt-20261104-01.json --run-id pmc-paragraph-cpt-20261104-01
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/release_paragraph_cpt.py verify --manifest data/processed/paragraph-cpt/pmc-paragraph-cpt-20261104-01/manifest.json
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/refine_paragraph_cpt.py build --source-manifest data/processed/paragraph-cpt/pmc-paragraph-cpt-20261104-01/manifest.json --config configs/data/pmc-paragraph-scope-20261104-03.json --run-id pmc-paragraph-cpt-20261104-06
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/refine_paragraph_cpt.py verify --manifest data/processed/paragraph-cpt/pmc-paragraph-cpt-20261104-06/manifest.json
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/consume_paragraph_cpt.py --batch-size 32
PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests -v
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/verify_data_readiness.py --run-id data-readiness-20261104-04
```

CC BY 4主条款和CC AI训练署名指导沿用同日已核对的官方冻结页面：
https://creativecommons.org/licenses/by/4.0/legalcode.en
https://creativecommons.org/using-cc-licensed-works-for-ai-training-2/
没有新增网络原文、依赖、教师/付费API、GPU或外部消息；不把开发对话当教师批量生成。原始注册表未改，新derived正文已进入实际看板。

机器索引：`docs/research/pmc-paragraph-cpt-20261104-01/{data-inventory.json,data-evidence.json,acceptance-report.json,delivery_manifest.json}`；使用指南`docs/data/paragraph-cpt.zh-CN.md`，页面http://127.0.0.1:8767/text-training 。原文、训练数据、索引、许可HTML、截图只留受控本机；Git只保存源码/配置/结论/元数据与脱敏会话快照。被manifest绑定的interim审计是生产依赖，不得当普通临时文件清理。

## 未完成目标与留存

本轮完整数据严格验收重跑退出2（预期未达标），完整性passed、formal_data_completion=false：R1严格0/802,956候选；R2专家qrels0、Hit@5及区间null；R3正式0、接地率/区间null；R4正式0/460候选/4维/农药0。本批109,367是自动用途可用的源文，不是新增正式R1计数或教师R3，也不能与旧重叠窗口累加。R1仍有实质质量/条件/语义去重及数量等工程缺口，并非每条都必须专家手审或所有缺口都归因于专家。

事实准确率、全项目语义重复召回、独立相关性、真实蒸馏及专家安全金标未测/未齐。当前没有真实复核人、48GB验收资源、核实任务书或R7口径确认；R5–R9未新增正式通过证据。不重复询问已说明缺失项，后续继续旧视图数学传播、质量/用途扩量和独立评测证据建设，总目标active。

本轮最终归档后执行verify-all、根目录/凭证/暂存范围与diff检查，然后按固定private SSH remote提交推送。实际提交与推送结果以最终回复/Git记录为准，不在文件中自包含最终commit SHA；任何检查/推送失败不得提前声称成功。

归档实查：原发布manifest大于2MB，初次会话预检被工具按大小限制拒绝，未产生半份最终会话。随后按工具要求改用`external-artifacts.json`记录原文件完整bytes/mtime/SHA和受控获取/验证方法，未放宽限制或拆分大文件绕过检查。
