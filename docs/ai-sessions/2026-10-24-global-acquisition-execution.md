# 全球农业数据获取与统一：实际执行轮

日期：2026-10-24，Asia/Shanghai。Git起点`e3a5c6c`，main。原用户未跟踪材料`docs/application/`与`docs/申请书.doc`保持原样，不纳入提交。

## 可见需求与记录范围

用户原话：“继续完成”。用户同时附上《全球农业数据广泛获取与统一处理执行提示词》全文，要求实际广泛获取、统一、去重、用途分流、索引、看板与持续执行，不停在计划或小批。附件本地位置为`/Users/wangchunbo/.codex/attachments/87b935b6-dd2f-4a6a-9dfb-e5323d91d297/已粘贴的文本.txt`；对应仓库任务书为`prompts/GLOBAL_AGRICULTURAL_DATA_ACQUISITION_AND_UNIFICATION.zh-CN.md`。

AI执行摘要：读取政策、需求、统一契约、ADR-0006、整改提示词、近期稳定审计/会话与获取代码；盘点磁盘/内存/Git/已有原件，实际核验官方渠道，修复入口，启动三条持久获取支路，完成一个冻结真实统一波次和非空局部索引，建立后台恢复/整波处理及可读看板。没有把“继续完成”再次解释成仅编制提示词。

本记录是本轮可见请求、执行结果与简要决策依据，不是客户端完整历史导出，不记录隐式思维链。原始终端/网页探针、逐条数据与未审查进程输出不归档为可分享文本；只保留脱敏概要、聚合报告和明确的源/产物引用。

## 实际取得、处理与消费

冻结数量时间22:15:38，详见`docs/research/global-acquisition-20261024-01/checkpoint.json`：

- 中文维基current 2026-10-01的3份完整分片，合计4,788,314,801字节通过官方SHA-256及全压缩XML校验；中英文完整计划22分片、51,399,999,254字节，英文继续执行。
- AGRIS恢复216份新文件、1,579,427,132字节；原88份保留，本机匹配迁移参考304/1242。该支路仍有897 queued、37 failed、4 retry_wait；不把新版本哈希差异冒称旧机字节一致。
- PMC首窗1000份文章版本元数据完成，631份所选开放正文中117份通过MD5/XML校验；格式校准另存6份，实际123个物理全文对象只有117种raw SHA-256，重复副本不算新知识。
- 官方eSearch指定标题查询按28个出版日期分区得到30,431个ID；旧失败分区版本保留，新版本仅补2008失败分区。固定ID清单进Git，响应缓存留本地；这不是全球农业论文全集。
- 冻结统一波次`global-wave01-20261024-02-full`：432个原件，81,100输入条目、80,988规范唯一记录、36,556候选片段文本。400新疆网页为既有原件重处理；其中76个解析失败显式保留。AGRIS 80,688规范记录含12,165纯题录，不能全部当摘要/全文。
- 新批与旧冻结SQLite只读对账：315记录关联、1精确重复记录、33个旧片段文本排除；切块前继承旧拆分，旧test和原件不变。跨旧库近重复及翻译召回未测。
- 六篇JATS的逐文章CC BY 4.0由实际XML与PMC元数据双重查证，使用现有v2台账/gate/span检查发布111个自动可索引片段，四分片BM25实际可查，indexed IDs覆盖111/111。4篇高风险文献仍隔离；train/distill/redistribute/external_teacher未放行。

正式v1 R1/R3/R4仍0。没有教师生成、学生训练、独立Hit@5/专家接地率/48GB验收，所有新增付费0。旧全库候选和旧自动池不与本轮候选直接相加。

## 关键实现与修复

新增持久公共获取队列、显式计划、有限重试/冷却、版本/校验/Range/.part发布、锁、预算及原件登记；维基改为发现官方current完成清单。DOAJ取消期刊许可填补文章许可、静默截断与伪dry-run，正文须独立计划；OpenAlex改显式DOI路径/hash和keyless免费有限查询，未实际全量lookup。

统一管线新增current XML/JATS typed适配、原始身份/章节/表格/脚注/范围、全库只读关联与冻结拆分；保持v1枚举与旧快照。百科wikitext未展开，始终不进入本次咨询索引。首个小分片首版6候选的可读抽查发现人物/院校误选，新增body-selection-v2后同原件复测2个背景候选；首版47候选chunk不修改、不当合格结果。完整中文处理换新run ID，保留中止旧盘点及-15退出记录，避免处理源码变化与运行绑定混淆。

真实运行修复：盘点计数变量被wiki局部字典覆盖；并发登记争锁误记资源阻塞；异常处理的http局部变量遮蔽模块；完整MD5 partial未知长度时的恢复。均补回归。8个登记争锁对象从已验证原件重试，不重复下载；相关恢复日志留在`data/interim/global-acquisition-20261024-01/`。首批AGRIS部分失败响应字节未完整记录，因此不捏造全部请求/字节精确总数。

看板新增file_asset及实时获取页，193个原登记逐字段保持不变，追加清单可刷新，漂移拒绝。8767端口已切换到80,988条新波次规范数据，原8766服务不改。浏览器实际渲染，API实际返回队列与111片段局部索引，规范记录分页真实读取2条PMC记录；不是静态状态样例。

## 命令、检查与进程证据

实际命令包括：

1. `git status --short`、`git remote -v`、`git log`、`df -h .`、`sysctl -n hw.memsize hw.logicalcpu`；24GiB内存、10逻辑CPU，约657GiB剩余磁盘（时间有变化）。只对已知本项目PID检查续作状态，持有命令/日志/退出证据。
2. 通过web工具与urllib读取官方Wikimedia current/SHA256SUMS、使用条款、AGRIS Download、PMC旧接口停用说明/当前AWS README、DOAJ、OpenAlex认证、百度权利条款、CABI与EPA官方入口；25来源族调查每项保留证据hash和终态。精确URL见执行报告与source-catalog。
3. `python scripts/download_zhwiki.py --discover --plan configs/acquisition/global-20261024/wikimedia.json`，之后`--run`；AGRIS `run_public_acquisition.py --plan .../agris.json`；PMC `acquire_pmc.py --search .../_pmc_search --config-dir configs/acquisition/global-20261024`。真实后台Popen保存PID/命令/log，恢复通过相同SQLite计划，未绕过TLS或403。
4. `PYTHONPATH=src python -m raed_agritrust.cli data-unify --config configs/acquisition/global-20261024/wave01-unification.json --run-id global-wave01-20261024-02-full`；完整阶段执行完成；独立`--verify-only`验证26个输出文件通过。
5. `scripts/release_acquisition_wave.py --base-run global-wave01-20261024-02-full --plan configs/acquisition/global-20261024/pmc-calibration.json --output-id global-wave01-20261024-index --source-ledger data/manifests/global-acquisition-20261024-01/sources.wave01.json`；111片段与索引ID逐一对账，实际查询有返回。
6. `scripts/filter_zhwiki_agri.py --input <真实小分片> --language zh --output data/processed/wikipedia-calibration/global-20261024-02/entries.jsonl`；31,532页完整复测，原文全留，只有2个背景候选，不当专家验证。
7. 最终`PYTHONPATH=src python -m unittest discover -s tests -v`：**464 tests / OK**，详见`validation-final.json`与本地`_unit-tests-final-05.log`。`git diff --check`通过；根目录白名单通过测试；原193项raw登记不变。
8. `scripts/download_zhwiki.py --dry-run`和`crawl_doaj.py journals --dry-run`实际零请求；463/464之前的中间测试与失败均留本地，不把旧通过次数当最终验证。

数据请求的所有支出为0；没有注册/激活账号、发邮件、调用教师/embedding、租GPU或外传项目正文。研究缓存/原件/模型均不进Git。

## 后续执行与未完成

[active-processes.json](../research/global-acquisition-20261024-01/active-processes.json)保存最终已知worker/supervisor/看板PID和精确命令。Wikimedia英文、AGRIS和PMC继续执行，完整中文V2波次正在统一；PMC后续窗口和维基语言整波有真实监督程序，不是声称AI在聊天后自然工作。监督程序设8小时边界，冷却持久化，触线后留检查点；没有创建新的定时自动化或消息通知。

当前仍有可执行队列，所以本轮没有宣布数据阶段结束；交付的是运行中检查点和已冻结的可核查资产。百度缺批量授权、ICAMA现行完整标签本轮0、南疆四类核心条件覆盖不足、其他国际库/语言/格式、全库近重复/翻译、条件与事实校准、百万资格及后续R2–R9均有未完成项。恢复入口与实际限制见获取报告。不能靠1000元数据、36,556候选或111自动索引把正式目标降格。

## 归档与同步边界

本轮新session为`2026-10-24-global-acquisition-execution`，本记录、执行报告、静态检查点、最终验证、固定ID/配置和关键源码用record冻结；原始状态/数据正文不入证据对象。持续追加的dashboard raw清单由Git暂存时形成一个存储检查点，worker之后的新追加属于正常本地后续变化。原始申请材料不暂存。

归档后运行verify-all，审查暂存清单、diff、凭据与根目录后正常commit/push唯一既有SSH私有origin，不强推。归档时不预写尚未发生的提交/推送成功；真实结果以Git历史、工具输出与最终回复为准。
