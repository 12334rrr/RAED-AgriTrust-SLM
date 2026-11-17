# 持续数据准备运行 · 2026-11-17

用户要求“好的直接持续完成整个项目的所有的数据的准备工作”。当前为持续执行检查点，完整数据目标尚未完成。不会将已启动、候选数量、机器筛查或测试通过写成课题验收完成。

## 已修复的运行问题

本机系统已配置127.0.0.1:7890网络代理。之前独立Codex CLI没有明确继承此代理，请求反复超时。只在子进程环境设置已配置的HTTP/HTTPS代理后，ChatGPT登录的只读ephemeral调用成功返回CODEX_READY；随后实际生成和复核也成功。没有改认证、全局代理或用户配置。CLI为0.169.0-alpha.11.1，当前调用gpt-6-astra，模型服务具体revision未暴露。使用官方非交互模式、JSON Schema输出、原有ChatGPT登录；用量留存在本地回执。每条输入仍须有对应处理用途。[官方非交互说明](https://learn.chatgpt.com/docs/non-interactive-mode) · [登录说明](https://learn.chatgpt.com/docs/auth)

共享规则已同步用户的Codex优先选择。本轮新增DeepSeek请求0；先前0.982346元保守费用上界仍计入原先共用50元授权，未重新授予额度。

## 正在运行的任务

| 任务 | 输入及终止条件 | 实际状态文件 |
|---|---|---|
| Codex证据问答 | 80,059段经原件/主许可核验的CC-BY-4.0正文。排除旧200篇试运行及765个评测保留族。逐批生成、逐字引文核对、另提示语义核查和问题精确去重，目标20,000个模型支持候选；真实耗尽或异常另记 | data/processed/codex-preparation/codex-preparation-20261117-01/status.json |
| Codex恢复监督 | 用OS锁确认运行者。网络超时/CLI失败保留每次原始尝试，在同一订阅下有界频率退避续跑，不调用付费兜底。校验失败则写明诊断状态 | data/interim/codex-preparation-20261117-01-supervisor/_status.json |
| PMC原件接续 | 冻结原发现185,957 ID，排除已尝试及已有本机元数据，余144,865 ID，按1000一波接续。现有Queue执行下载、校验、断点及原始看板登记 | data/interim/pmc-data-continuation-20261117-01/_status.json |
| PMC逐篇许可消费 | 等待实际完成的获取波，经现有许可/正文结构发布器独立处理，以当前41批原件为跨批次比较基线。候选不自动加入当前R1合格数 | data/interim/pmc-data-license-20261117-01/_status.json |
| 原始数据看板 | 127.0.0.1:8767，只读，已实测首页200。新增原件随下载登记，许可待审与非知识正文标记继续保留 | data/interim/data-continuation-20261117-01/_dashboard.log |

监督和工作进程是实际本机程序。状态文件记录PID和时间，核存活仍以OS锁/进程及新日志为准。Codex订阅额度与服务端限速适用，不把使用现有登录写成无限额度或API免费保证。

## 可立即取用的新产物

- 首份Codex快照s001已完整导出15条、隔离9条，并重验实际生成/复核回执、引文、样本哈希和CPU加载。
- 后继快照s002已完整导出29条、隔离19条。位置为data/processed/codex-preparation-snapshots/codex-preparation-20261117-01-s002/，messages.jsonl、quarantine.jsonl、verification.json和export-manifest.json齐全。快照间相互包含，不能相加。
- 工作库后续计数继续变化，以status.json和新快照为准。与旧149条教师试运行另行列出。本轮已把旧149个问题哈希加入运行时去重表，实测跨发布精确重复0，之后新问答共享此表。
- HSE的428个唯一页已处理，从39页抽出164行字面剂量表候选。每个表头、单元格、原文坐标、完整行引文及来源出现关系保留。8页另列为布局/非数字剂量待查。产物位于data/processed/pesticide-tables/pesticide-tables-20261117-02/。这些行不是164道正式安全题，当前有效性、脚注和实际适用范围仍须核验。

模型问答状态均为model_supported_uncalibrated，R3正式计数及独立接地率仍未完成。两次同模型提示不等同独立金标。HSE文字表格并未证明现行登记或施用安全。公开版权范围须逐份排查例外；本轮仅做本地转录整理。[HSE版权范围](https://www.hse.gov.uk/help/copyright.htm)

## 复现与接续

运行器为scripts/run_codex_data_preparation.py，监督器为scripts/supervise_codex_preparation.py。恢复原run会检查冻结输入，已成功回执直接核验后消费，不重复请求。当前作业存活时OS锁拒绝另起同作业。snapshot发布使用scripts/publish_codex_preparation.py，必须使用新snapshot ID；不会覆盖已发快照。

来源接续使用scripts/continue_pmc_data.py，逐篇消费使用scripts/consume_pmc_continuation.py。许可发布为原叙述正文的逐篇范围，未知权利继续隔离。新许可发布的磁盘预留设为20GiB，现有获取/规范化入口的其他资源闸门仍实际适用，须以实测失败和空间检查继续调整。

8项新回归覆盖batch错ID/缺ID、错引文、skip、无专家标志，以及表格换行/脚注/错页哈希。完整1,048项测试通过。首轮测试夹具列起点错一字符，已纠正夹具后定向8项与全量通过。首次表格诊断误用原文text_hash与上游JSON digest比较，保留失败01目录，以正确digest新建02发布。

后续仍须完成R1新增原文的全局拆分/近重复/实质质量与实际索引对账，R2独立相关性标注和测量，R3扩量/独立接地校准，R4至少500题且农药至少100题的证据与安全审核。本检查点没有声明全部数据已完成。
