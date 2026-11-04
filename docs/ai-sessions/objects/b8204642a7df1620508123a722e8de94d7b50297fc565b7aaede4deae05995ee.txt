# 2026-11-05 可用数据集中交付与完整消费复核

用户原话（最新可见请求）：“可是之前 就已经让你将目前的数据整理出一部分可以通过可以实际使用的数据了”。此前可见要求包括“将数据彻底加工满足项目的要求”“正式合格0 为什么还是0”，并已授权持续总目标，说明暂无专家和48GB、先处理数据。本记录为可见需求、行动及验证摘要，非客户端完整历史导出，不含隐式思维链。

从HEAD 2f302c4及当前活动快照接续；本轮早期来源预研已追加5项原登记，没有覆盖用户材料。完整读取共享政策、精确需求、会话协议和执行提示词，结合README/架构/最新会话及最新稳定审计。保持固定SSH git@github.com:12334rrr/RAED-AgriTrust-SLM.git，原private存储约束不变；不引入公开部署或外传原数据。尝试 `gh repo view --json visibility,sshUrl` 时本机无gh，未得到新的在线visibility查询结果，不将其写成已核验；configured SSH实际复核一致。

本轮先探查R2/R4外部资料PEQQS与AgXQA，随后按用户最新强调收束到现有可用数据交付。PEQQS官方Zenodo元数据及4份文件已入受控本机；4文件MD5与官方完全一致。实际1,031文档、40个XML声明主题、39个有qrels的主题（38无qrels）、1,104个唯一关系（正404/负700）、404数量gold。没有将网页宣传总数当实查；摘要第三方用途及本项目专家资格仍未解决，index/train/distill/redistribute/external_teacher保持隔离，无正式R2/R4增量。原登记101,598→101,603，既有条目完全不变，dataset `[评测侧-许可复核中]`、parsed_records0；真实API列出并打开全部5份。AgXQA的GitHub API403和所试HF路径401未绕过，无可放行数据结论。公开来源仅入站读取，未上传项目内容。

已将现有 `/library` 首页改为三个明确的可用数据卡：129,548正文训练/5,461篇英文源文、55定义证据SFT/en52+zh3、11,408阅读资料。数字取当前独立核验接口，导出绑定当前manifest view，单卡失败停止数量和下载，不以旧数或候选回退；可查看实际正文、出处与用途和精确发布SHA。原阅读列表与检索/上下文保留。三批不同用途不相加，阅读不冒充训练，自动用途数据不冒充正式R1–R4。

原8767服务72123复用，未重复启动构建、未改生产者/原文件/活动指针。浏览器最初旧连接多匹配及browser.user不可用，按工具说明reset恢复；新tab10实际核对三卡、点击正文入口可读段落，再回首页保留。两次真实点击下载得到 /Users/wangchunbo/Downloads/cpt-train (2).jsonl 和 messages-train (2).jsonl；全部字节SHA与冻结原输出相同，再逐行JSON解析129,548/55条并校验唯一ID和train拆分。正文339,274,119字节SHA fc563b4dc35bcffd8e602468762baf712b8eb6ff8bfadb6a61336a40a2443c3e；SFT SHA 43bbd309a5e275e5032ec1954462944b59365be68df927514d2915e45ffa7d42。截图仅存受控本机，最终回复提供内嵌本机图片。

实际再次CPU消费所有正文129,548条/4,049批/末12，7.555秒；SFT55条/7批/末7，均status loaded。三个HTTP汇总、当前恢复源实际详情train=yes及三个旧版本下载400已复核。完整950项软件测试通过7.825秒，Node语法和diff检查通过。没有新增学生训练、教师生成、付费/GPU调用或外部消息。此轮新增可训练记录0，真实交付为现有数据的集中入口与再次完整消费验证，不用页面修改冒称新增加工量。

增加docs/data/usable-data.zh-CN.md集中说明实际路径、格式、加载命令、用途和限制，并在README置顶入口。逐版本许可/全文/拆分/去重/数学规则等实际加工证据仍由之前不可变发布闭包支撑，当前读入口MF SHA c64b31110aff8b7a9a782b08503bed39cce04199334f5d1eff50d62a7d497751、1a171313dd42b52da82b56cfd32fde116be27adf7f5b43393ae7e070bd2e7b47、713303bc03f74037d1402ec6ecc10b8b5843352d7e0ce67eb8b8fefb0071f1b3。

严格R1–R4仍未完成，最新data-readiness-20261105-02未改。R1正式0、语义质量/去重召回/资格及数量仍有工程工作，不全归因专家；R2项目专家qrels0、Hit@5与区间未测；R3正式教师蒸馏0、接地率/区间未测；R4正式0、候选460/4维/农药0。源文CPT与定义SFT均不算教师蒸馏。R5–R9无新增通过，真实专家/硬件/任务书及R7口径缺口继续记录。总目标保持active。

复现与结论：docs/research/usable-delivery-20261105-01/progress.md、data-evidence.json、cpt-consume.json、sft-consume.json、external-artifacts.json。实际日志/探针 data/interim/usable-delivery-20261105-01/_*，来源预研 data/interim/external-eval-20261105-01/_*。超2MBmanifest及约50MB既有跟踪原登记只记录原完整bytes/mtime/SHA和受控恢复方法，不拆分绕过归档器。提交前逐文件/大登记流式凭证检查、根目录白名单与diff审查，再新建不可变会话manifest、verify-all，按固定SSH提交推送；实际结果以后续工具输出和最终回复为准，不在记录内自包含提交SHA。
