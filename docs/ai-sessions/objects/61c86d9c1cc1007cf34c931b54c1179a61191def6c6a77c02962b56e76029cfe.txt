# 持续完成数据准备 · 2026-11-17

用户原话“好的直接持续完成整个项目的所有的数据的准备工作”。此前要求全部数据完成、优先Codex额度、DeepSeek Flash备用上限共50元的授权延续。本轮基线90c6df2，工作区初始干净。重读共享政策、需求、架构、README、最新会话与openai-docs技能。范围为数据准备，整体目标尚未完成。

## 已采取的持续执行措施

诊断CLI超时，发现macOS系统127.0.0.1:7890代理未明确传给独立CLI；仅对子进程设置HTTP/HTTPS代理后，CODEX_READY探针实际退出0并返回预期结果。已登录ChatGPT，版本0.169.0-alpha.11.1。随后Codex实际数据生成与复核成功，使用gpt-6-astra/low、只读sandbox、ephemeral、JSON Schema。模型实际服务revision未暴露，不将别名说成不可变模型。没有改全局代理/认证，也没有新增DeepSeek请求。官方说明 https://learn.chatgpt.com/docs/non-interactive-mode 、https://learn.chatgpt.com/docs/auth 。主要数据与来源权利说明见本轮progress。

新增run_codex_data_preparation.py，从当前129,397段CPT逐条筛出80,059段有农业标题线索、长度合适、原件/主许可CC-BY-4.0/文本/拆分全部核验的原始叙述正文，排除旧200篇试运行和765个评测保留族。启动持续队列目标20,000个模型支持候选，生成后精确引文复核、另提示语义核验与精确问题去重；未知准确率与正式R3保持未测/0。引用、请求、模型输出和用量只留本地，JSON事件中的隐式推理不留存。进程4851在启动检查点真实运行，之后用OS锁/PID/日志核实，不根据旧PID盲判。

新增supervise_codex_preparation.py，实际启动独立监督进程6293，当前watching_live_worker。通过OS锁避免并发重复启动；CLI/网络失败保存原尝试、退避并记录重试，校验异常明确needs_recovery等待诊断。没有以启动进程或候选增加作为全部数据完成。主工作和监督不受聊天结束事件触发停止。本轮未新增桌面定时自动化。

新增continue_pmc_data.py，冻结原185,957发现ID减去已尝试/持有本机元数据后余144,865 ID，调用现有acquire_pmc.py/Queue逐1000一波持续获取、MD5/SHA核验、结构规范化与原始看板注册。控制进程5100、子进程5104为运行检查点。新原始条目实时追加dashboard-raw-extensions.json，不覆盖既有清单，进入许可待审或非知识正文范围。新增consume_pmc_continuation.py进程6308等待已完成的波，使用既有逐篇许可发布器、冻结41批来源对比基线串行消费；独立索引候选不直接加进活动R1数量。新许可阶段按当前107GiB可用空间将自身预留配置为20GiB；旧获取和规范化的其他资源闸门仍适用，真实失败需继续诊断。

启动本地dashboard，真实首页HTTP200；6314为本轮PID检查点。仅loopback8767，无公共上传。输入抓取和模型处理完整日志在data/interim/data-continuation-20261117-01/；原件自动入库后可在原始数据视图查看。

## 已验证的新数据与检查

publish_codex_preparation.py为活队列发布不可变快照。s001完整加载15条、隔离9，s002完整加载29条、隔离19；逐条校验生成和复核原始回执、来源/正文、引文、样本hash、唯一ID和CPU加载，快照包含关系不相加。数据在data/processed/codex-preparation-snapshots/下。本轮后续检查工作库已72段完成，43支持/29隔离，下一批继续。将旧149个问题哈希事务加入同一seen_questions去重表，当前跨发布精确重复0，凭据在_prior-question-dedup.json。与旧批分开计，语义近重复未测。

structure_pesticide_tables.py对HSE428唯一页的原始布局文本提取表头和单元格坐标，39页得到164字面行、8页待布局核对，产物data/processed/pesticide-tables/pesticide-tables-20261117-02/。首次01诊断混用了上游digest和text_hash，实际失败保留，以正确JSON digest新建02成功，未覆盖旧产物。HSE版权页面明确Crown/OGL范围与第三方例外 https://www.hse.gov.uk/help/copyright.htm ；OGL原站此次403，未绕过，未因此扩大农药外发或授予用途。本轮只做本地转录，164行不算164道正式安全题，不推断现行登记和用药建议。

新增8项回归，覆盖批次ID和引用、skip、专家标志缺失、换行作物/脚注、页文本哈希。首次测试夹具列坐标差1字符已纠正，定向8项及全量1,048项通过；六个脚本py_compile通过。原始看板随持续下载变化，git工作树此文件持续修改属于真实任务新增记录。共享政策同步用户Codex优先，dependencies登记实际版本与调用依据，README提供本轮运行/快照入口。

## 实际命令入口与状态范围

从仓库根用项目Python、PYTHONPATH=src运行run_codex_data_preparation.py --run-id codex-preparation-20261117-01 --target 20000 --batch-size 24；supervise_codex_preparation.py --run-id codex-preparation-20261117-01 --target 20000；continue_pmc_data.py --search data/interim/data-continuation-20261117-01/_pmc-remaining.json --run-id pmc-data-continuation-20261117-01 --versions data/interim/global-pmc-inventory-selection-20261024-01/_selected-versions.json；consume_pmc_continuation.py --acquisition-run pmc-data-continuation-20261117-01 --run-id pmc-data-license-20261117-01；bash scripts/start_data_dashboard.sh --port8767（实际使用--port 8767及RAED_PYTHON指定解释器）。这些是正在运行的长进程，未虚构完成退出码。prepare/快照发布/表格转录/验证实际退出0。

R1百万净量、R2正式相关性和检索测量、R3两万及独立接地校准、R4安全题与有效标签仍未全部满足。尚无学生训练或单卡验收。本轮创建新的不可变会话manifest并verify-all，检查暂存路径/凭证形状/root白名单后推送指定私有SSH远端，提交推送结果以实际工具为准。记录仅含可见请求/决策摘要，未取得客户端完整导出，未上传原文或模型回执。
