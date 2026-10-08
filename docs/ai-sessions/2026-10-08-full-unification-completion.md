# 接续全量规范化清洗的执行与完成证据

范围：本轮用户可见请求、关键决定、命令和实际检查；不是客户端完整消息导出，不含隐式思维链。客户端日期 2026-10-08，Asia/Shanghai。完整前序实现及校准见 `2026-10-08-full-unification-execution.md` 与不可变 core session。

## 用户原话

> 继续完成数据规范化清洗

> 继续完成

摘要：继续已有全量任务，完成所有原始输入的规范化、去重、分组拆分、切块、校验和用途导出，不以计划、首批外推或局部结果代替实际全量。

## 开始检查与恢复

完整复读 CLAUDE、requirements 和会话协议，检查 README、architecture、既有执行记录及全量任务日志。基线 `8466b09`，main；配置 SSH 远端保持不变，未对外上传数据或更改可见性。

14:53 客户端观察：PID 25496 已退出，旧 exec 会话不存在，stdout 最后为 `validate records 2400000`，没有正常退出记录。最后资源样本 06:07:22 UTC；准确结束时间和退出码未知。数据库 normalize/dedup/split/chunk 均已完成，输入游标 5,340,026，无 COMPLETED。没有把已完成四阶段当作整个任务完成。

确认 RUNNING.lock 内 PID 已不存在后，以 `Move-Item -LiteralPath` 将该单一锁重命名留证；未递归删除或移动目录。`operational-restart-02.json` 记录缺失退出信息和上次观测峰值 1,321,304,064 byte。此前为避开 C 盘低空间的首次恢复及自动审批拒绝，保留在前序记录中；本轮无新的审批拒绝。

06:55:27 UTC 以 `Start-Process -WindowStyle Hidden` 启动 Python PID 24044，参数 `-u -m raed_agritrust.cli data-unify --run-id full-20261008-v3 --resume`。父进程环境设置 PYTHONPATH=src、PYTHONIOENCODING=utf-8、TEMP/TMP/SQLITE_TMPDIR 指向该 run 的 G 盘 sqlite-temp。stderr/stdout 分别留 `execution-resume-02.error.log`、`execution-resume-02.log`。输入、配置、源码与运行时绑定实际通过，跳过已提交阶段，重新校验全部记录。

后台只读资源采样 PID 20408，参数 `scripts/measure_data_unification_resources.py --run-id full-20261008-v3 --pid 24044 --interval-seconds 45`，记录逻辑目录字节、空闲磁盘与原生进程内存。持续复查进度与错误，未重置全量数据。隐藏后台运行已实际跨多个交互工具调用持续推进。

## 本轮补充代码与文档

新增 `scripts/audit_full_unification_completion.py`：仅接受无 limit/sample 的真正 COMPLETED，检查完成清单 hash、输入终态及来源计数守恒、SQLite 实际表行数、逐文件处理代码、输入文件集合、出口数量、R4 迁移及包含中断的总墙钟。只读 SQLite 使用 immutable=1，避免改变关闭快照的 WAL/shm。全量文件 hash 另由已有 `--verify-only` 负责。

修正 architecture 中过时的“解析/切块尚未实现”描述；处理模块、schema、配置保持原字节，不改变已冻结算法。更新前序执行记录补齐可见继续请求及第二次恢复情况。

实际 `python -m py_compile` 检查两个新 helper 与 `git diff --check` 退出 0。此前同一处理版本的 `unittest-v3.log` 显示 361 测试 / 3.670 s / OK，本轮没有无变化地重复整套测试。独立完成审计和实际 helper 运行作为新增验证，结果如下。

## 最终结果

全量实际完成，运行 `full-20261008-v3` 在 12:02:14 UTC（20:02:14 客户端）生成 COMPLETED，scope=all_existing_primary_inputs。末次 CLI exit_code=0、无 limit/sample，运行段18,348.848 s、原生峰值861.88 MiB；此段耗时不是全部全量墙钟。

实际产量：物理输入5,340,026；唯一字节快照内源条目5,339,787；唯一规范记录5,337,025；包含全部质量类型的精确去重代表5,117,318；片段尝试及引用1,502,172；正文精确不同候选片段1,487,662。普通 QA 候选214,734，蒸馏来源准备800,461（未生成问答、不是R3）；分层待审包1,076项、审核者与专家签认0。不同单位不相加。

原始基准/测试QA52,155条中形成50,086条规范记录，均禁止正式训练与咨询索引；旧QA池、support、100教师派生及旧500评测仅诊断，不额外累计。旧500题安全合并497个不同问题，再补3个原始基准候选得到500个待审题；自动报告“500合并为500”的措辞在独立审计明确纠正，未修改完成快照、未伪造四维/农药/可答性标签。两份冻结 loader 返回预期的“语料为空”/“评测集为空”，旧R4返回缺item_id；原始错误保留在UTF-8 summary。messages实际格式检查通过，运行范围只是适配器，未执行TRL/tokenizer/训练。

全部正式 index、ordinary_qa_train、accepted_distillation、R4 均为空，R1/R3/R4 qualified=0；来源台账137个ID未自动放行，教师调用0，无新采集、外部embedding、GPU租用或公共上传。R1缺1,000,000正式片段；R3缺20,000通过三关样本及专家校准接地率；R4缺500正式独立题、四维可靠标签和其中至少100农药安全题。事实准确率、接地率、误删误留、近重复全局/语义/翻译召回均未测，学生与课题验收未证明。

独立复核实际命令：`PYTHONPATH=src; python -m raed_agritrust.cli data-unify --run-id full-20261008-v3 --verify-only`，退出0，26个输出文件含原文数据库的SHA/字节数全部通过。验证 wrapper 仅在本次复核期间持有临时Windows系统线程请求，finally释放，避免长哈希任务因自动闲置睡眠停顿。没有改变电源方案。

`python scripts/audit_full_unification_completion.py --run-id full-20261008-v3 --json docs/research/2026-10-08-full-unification-completion-audit.json --markdown docs/research/2026-10-08-full-unification-completed.md` 实际正向退出0，独立SQLite表计数、输入终态/来源守恒、配置/处理源码/输入集合一致。后续补充验证日志引用及题录列，再运行该审计以验证新增逻辑；没有重复无变化的整个流水线或测试套件。

处理字节SHA `395b284f32bd61fb8ecbfb36b33f9507883fa89a0ea3f184d3588c9791ba117b`；dataset manifest SHA `fb6f31dad82cf0d8dd1af9a4d8e3580f7bfc61b4bdbb86af34c5cec346d01fe9`；run manifest SHA `2ef9a1a5c34915023ae1a08dbf82e1a0d8427dd204b8e62719569615156bf595`。没有改动完成快照的数据或处理源文件。

从08:25:08客户端至20:02:14客户端墙钟41,826 s，含恢复、观测间隔；normalize阶段记录不含第一段中断前缀，validate记录不含上次中断尝试，不能把stage之和或末段时间当全量。早期观测峰值1,260.09 MiB不是被中断进程精确生命周期峰值；末次成功段为861.88 MiB。最终逻辑目录145.936 GiB、45秒采样最大174.455 GiB，包含分片副本并非NTFS精确分配峰值；原文数据库关闭后47,277,539,328 bytes。临时awake helper于12:02:40 UTC记录released=true并退出，资源observer也已退出。

The_Crop只存在134字节GitLFS指针，缺116,297,668字节正文，未下载/未计咨询数据；PDF/图表/分布文件是支持资产、未OCR。原始数据、旧KB/eval、旧首批及未采用的诊断文件均保留；只归档小型聚合报告和复现元数据。README与architecture已更新到实测状态。

09:06 UTC 实测 validate_done=true，末次完整 validate 耗时 7,776.451 s；5,337,025 个规范记录、1,502,172 条片段引用已完成 schema/原文 hash/范围及版本校验，failures=[]、group_split_leakage=false。5,340,026 输入守恒。互斥输入终态：content_candidate 807,723；duplicate_content 219,707；duplicate_input 238；metadata_only 1,446,902；needs_review 527,293；parse_failed 2,479；rejected_content 2,335,684。这些是输入终态，不等同于最终规范记录质量分布。程序实际进入 export，仍无 COMPLETED，不将校验完成冒充全流程完成。

导出监控 cell 39 曾返回 `code-mode host timed out waiting for wait response`，随后提示属于 stale host generation。重连后实际核对 PID 24044/20408 都在运行、导出已到 3,900,000、stderr 为空；该工具层异常未中断隐藏后台数据进程，没有因此重置或重跑已提交阶段。

后续 g2:3 监控发生同类工具宿主过期。实际资源 JSONL 存在两个大于 90 s 的观测间隔：10:15:13–10:22:45 UTC（451.630 s）及 10:31:01–11:25:54 UTC（3,293.444 s）。数据进程仍为 PID 24044，继续导出至 4,300,000；确切停顿原因未取得系统事件证据，不把自动休眠作为已证实原因。

为让正在运行的长任务避免自动闲置休眠，核验 Microsoft 官方 SetThreadExecutionState 文档后新增 `hold_data_unification_awake.py`，仅持有临时 ES_SYSTEM_REQUIRED|ES_CONTINUOUS 线程请求，任务完成/PID 退出时释放。无 power plan 修改、无 display/away-mode 请求，用户主动休眠仍受尊重。实际语法检查退出 0；11:29:40 UTC 以隐藏进程启动 helper PID 48164，目标 24044，运行记录留受控 interim。处理代码/配置/输入绑定仍不变。官方来源：https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-setthreadexecutionstate 。

## 会话与 Git 留存

归档前实际 `python -m raed_agritrust.cli verify-all --root .` 退出0：21份已有manifest、81份归档对象全部通过。提交前已检查 README/architecture diff、新增 helper、统计/数据卡与报告，没有把原文、QA正文、模型或 `.env` 放入暂存列表。配置 SSH 远端的实际 `git ls-remote origin refs/heads/main` 与本地基线 `8466b095591d5c2d2b096b4fbafbc61d1fa5c463` 一致；未改变远端可见性。

本轮清洗完成报告与helper提交 `349c3d9`（12文件，1,870 insertions/8 deletions）；暂存UTF-8/凭证形态扫描12文件通过、flags=0，diff检查通过。实际 `git push origin main` 退出0，远端main从8466b09更新至349c3d9，未强推。

本轮新的不可变 session ID 为 `2026-10-08-full-unification-completion`；其归档提交锚点按会话协议用 `git log -- docs/ai-sessions/2026-10-08-full-unification-completion/manifest.json` 获取，避免自包含提交SHA。归档包括可见记录、代码/配置/schema、聚合审计、已完成快照元数据、验证结果和只含资源指标的观测日志；不包括原文、原始QA、候选正文或SQLite数据。record/verify-all与最后归档提交的实际输出作为本轮最终验证，既有快照不改写。
