# 正文接续、国际文献发现与实际可用记录核对

2026-10-27，Asia/Shanghai；基线98b256e。持续目标接续期间被用户提问打断；用户可见原话：“现在又任何一条可以直接使用的数据吗”。本轮同时记录此前尚未归档的实际接续与该问题的核查。没有客户端正式完整会话导出，不含隐式思维链。

回答是有：已导出并实际查询验证一条研究检索记录，详见usable-record-check.json。原文为Zuo等2023年新疆石河子四年膜下滴灌棉花试验，PMC10265678、DOI10.3389/fpls.2023.1158329，原文叙述CC BY4.0。其原JATS SHA、规范化正文字符范围0—1498、文本SHA、源文许可及实际当前索引首位命中已再次核对。用途决策index=true，train/distill=false，冻结split=dev，不允许拿该dev材料回流训练。导出JSON只放outputs/data-use-examples/20261027-01/retrieval-example.json，含原片段及逐用途决定，不进入Git。可用于带引用、保留实验条件的研究检索，不能当通用田间处方、独立事实校准或正式R1验收。论文标题、作者和条件不被省成无条件农业建议。

## 新正文已实际消费

PMC持续第5波：1000份元数据已核对，992份全文取得并规范化；旧版片段与逐篇许可替代版不能相加。593份被接受原件形成15,352个逐篇许可工程片段，完整独立JATS重建检查所有span、源SHA、稳定ID、署名标题和实际索引ID。原始许可混合CC BY版本，按原许可保留；媒体/图表/未知二次权利内容排除，其他用途仍按既有门禁。

新接续器观察真实71522消费者OS租约，不重启健康上游；许可完成后才调用独立原文审核及既有发布器。19个冻结叶输入824,219行，移出499条空白归并重复、隔离104个跨拆分闭包文本，得到823,616工程片段，较808,265净增15,351。与第5波15,352差1条是全局重复，不能全部直接累加。独立v4全原字段/来源族冲突闭包/真实index与lookup ID集审计通过后，条件激活当前统一指针。新片段不是正式百万合格知识、独立Hit@5或训练效果证明。

## 世界银行文献：真实协议与失败不隐藏

官网文献API说明 https://documents.worldbank.org/en/publication/documents-reports/api 原文已取得并留本地，明确公开Bank文献搜索、qterm/fl、rows/os分页。Python原生传输对文档/robots三URL均TLS unexpected EOF（未收到HTTP访问拒绝）。原队列退出且冷却结束后，在保留其状态与原预算的情况下改用已登记的系统curl8.7.1；新模块仅允许documents.worldbank.org/search.worldbank.org/documents1.worldbank.org，仍TLS验证、禁用curlrc、不发送auth/cookies、不跟随重定向、不改代理，字节/时限/权利/拒绝访问/登记均继承Queue。每对象旧1次+新最多1次，未因换transport扩张原2次预算。

curl原生取得说明页200(61,848字节)及文档站robots200(243字节)；search站robots404如实保留。没有把404说成授权或403，也未把原TLS错误叫成功。两项新传输测试覆盖拒绝访问、未声明host、302及截断响应拒绝；依赖仍为原已登记curl，无新安装或第三方代码复制。

按官方实际参数试取农业qterm目录，100与1000条页分别HTTP200，宣告总命中203,639。documents对象另含facets，解析器显式区分实际D+数字ID，不把facets计作一个文献。该搜索可命中项目、历史报告和泛政策，不能认为全部是农技正文或R1。

实现有界全查询目录获取（最多500页/12小时），冻结1000条种子及计划/状态/SHA，已验证种子不重复下载；对身份、原JSON字段、逐页数量和总数、重复身份/错误响应、来源拒绝/冷却与真实worker租约作门禁。初版测试因用数据根查找模块文件而5处出错，尚未启动真实worker；改为核对实际导入模块路径后4项测试通过，完整581项回归通过才启动。真实第2页返回跨页重复ID，程序明确终止为catalogue_failed_partial、metadata_items=1000，未写完整consumption，未跳过重复后虚称203,639全量完成。后续需要调查稳定排序/分区协议，保留当前原件与失败状态；不能直接重跑相同不稳定策略。

公开文件试取仅选择真实API中seccl=Public且带pdfurl/txturl的记录700918；原http地址在同host/path请求HTTPS，PDF/TEXT均302指向documents1的同路径http。当前传输拒绝重定向，取得正文0；精确Location留本地headers，尚未请求新目标，不能把声明或302当文件已取得。headers含服务端cookie等响应字段，整体不进Git、不作为会话对象；后续只能按实际公开Location和TLS核验合法官方目标，不能绕过拒绝访问。下游index/train等仍unknown。独立的内部web搜索工具曾返回429/挑战页，未将其当目标站事实或反复冲击；后续直接读取先前已知官方说明URL。

## 已完成的英国队列与其他任务

英国food-and-farming所选7,187路径已终止为declared_partition_processed_quarantined，6,936条有正文。其余纯发现/空正文/错误分别保留，不伪造补齐；正文仍需全部原始JSON指针核对、逐篇OGL第三方例外/时效/用途审核后消费，尚未计入索引。该完成manifest现在归档。英文维基规范化进程40699仍实际存活且CPU约100%；PMC监督已进第6波，WorldBank历史版本序列也仍活跃，未因时间长或旧状态而重启。

## 验证、证据与继续

本轮实际命令和原始输出日志留data/interim/global-document-extension-20261027-01；已有CLI完整回归581通过。工程发布依靠既有scripts/publish_canonical_index.py与canonical_audit v4，独立原文脚本为data/interim/global-index-20261026-01/_audit_article_release.py，本轮接续器和可用样例验证器会纳入不可变源码快照。真实API标题查询命中上述同一chunk，不能据此声称独立Hit@5。

提交前检查根目录白名单、暂存路径/JSON/有限凭证模式/diff，并执行verify-all；依规则只存代码、配置、结论、hash和manifest，原件/隔离数据/索引/outputs正文及用户申请材料不进Git。目标active：继续稳定文献分页与公开文件调查、英国正文审核、PMC/维基消费及农技条件、语义近重复/正式合格质量审核。正式R1/R2/R3/R4及学生/48GB条件仍未证明，不以完成本轮替代目标完成。
