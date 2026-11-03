# 2026-11-03 数据执行与真实交付

## 可见请求（原话）

> 请完整读取并执行：
> /Users/wangchunbo/Code/RAED-AgriTrust-SLM/prompts/COMPLETE_DATA_FROM_CURRENT_BASELINE.zh-CN.md
>
> 从当前活动快照和最新稳定审计接续，实际完成其中的数据处理、代码实现、运行验证和交付，不要只返回计划。
>
> 持续推进已授权且可独立执行的工作；真实缺失的授权或专家复核必须如实记录。只有R1–R4全部具备合格证据时，才能宣布数据部分完成。

记录范围：本轮可见请求、助手行动/决策摘要与真实验证；非客户端完整历史导出，不记录隐式思维链。用户亦提供了根目录AGENTS要求，已按其读取共享政策、requirements与会话协议。

## 起点与读取

HEAD `eb269bd`，工作区干净，SSH remote为指定`git@github.com:12334rrr/RAED-AgriTrust-SLM.git`，未更改可见性。读取完整执行提示、共享政策、README、架构、需求、整改提示、R4/检索冻结协议、相关ADR、最近数据会话及41批/字段层/R4审计。README落后于活动指针，已补最新入口，旧记录保留。

系统Python3.9.6不符合项目要求，使用既有`/opt/anaconda3/envs/raed-agritrust-migration/bin/python`（3.13），未安装依赖。启动检查无本项目构建进程；剩余磁盘约191GiB。临时文件全部在data/interim对应run下，根目录未新增越界文件。无删除原件、无公开发布、无付费教师调用。

## 决策与实际工作

详细事实、全部运行命令、指标、限制和接续入口见`docs/research/data-completion-20261103-02/progress.md`，统一总清单`release_manifest.json`。

- 活动工程版本仍为41批/1,011,583片段。实际全量重读、字段签名与text哈希复核、逐行资格缺口SQLite已生成；物理依赖冻结哈希与叶语料绑定复核完成。父库本轮仅检查存在，原件全量审核不重复冒称已运行。
- 全量语言问题4696、不支持2064，与旧审计一致；逐条导出，不把脚本冒充语言金标。短片段103137待审；979条分层样本已冻结，无专家误差估计。
- 40份台账/40批解析到23642条来源记录，仅download/index放行，训练/蒸馏/外发等隔离；剩余1批此解析链未覆盖。修复purpose_decision_v2在用途缺失或eligible=false但无原因时可能放行的缺口。
- 查到2026-10-10既有240条教师试点授权，纠正历史“完全无授权”的笼统判断；保留授权，不擅自改门禁。修复teacher_pilot内部强制enabled、选材未限制train/未核对external_teacher的缺口。真实生成0、费用0；货币账本/正式训练契约仍待实现。
- R4审核包590条全部关联原文；460遮蔽题提议保留子任务，130农药题提议补安全场景；空审核输入导入590条，正式0。新增受控专家审核导入器及版本/身份/独立复核负例。
- 独立撰写24条开发咨询，先冻结再BM25检索，实际池化240候选关系。无qrels、无正式test、无Hit@5点值或区间。
- SQL逐族检查跨split=0；R4 383族仍在工程库2174原文成员。新增ADR-0017与角色协议v2解释原始评测证据和测试QA分离；尚未接入所有正式构建入口，未宣称全流程泄漏验收完成。
- 原件看板登记101448条/1968数据集bytes+mtime检查无漂移、缺失或重复；仅报告列出的4个农药/标准资产重算SHA通过。无新原件下载。ADI逐项PDF修复、有效标签、质量资格看板等仍未完成。
- 新accept命令复核证据hash、bytes/mtime及实际数据库行数，实际返回2/in_progress；它是基线诊断器，尚非完整未来发布验收器，不包装成已完成全部验收工程。

## 实际验证与失败

完整716测试通过，定向10通过；新增命令--help运行成功；git diff --check通过。日志保留在data/interim/data-completion-20261103-02/。诊断accept退出2是预期，build/rights/pool/import退出0。

首次run `data-completion-20261103-01`在输入哈希阶段因修正代码主动中止，旧目录保留未覆盖；实际成功run为02。首轮测试2项遇macOS /var实路径差异，binding统一resolve后通过。一次报告汇总误用系统Python3.9缺hashlib.file_digest，失败后使用既有3.13重跑成功；未据失败输出宣布交付。完整测试使用项目已记录的mwparserfromhell隔离运行路径，未跳过失败测试。

本轮源码和数据校验均在本机，未第二机复现。新命令build无中途checkpoint续跑，不能声称已实现该项；中断另用新run。任务结束时所有本轮构建进程已结束，无待跟进PID。

## 来源与权限

官方条款初查仅查询通用provider条款，没有发送仓库/农业文本：

- https://console.volcengine.com/ark/region:cn-beijing/docs/volcengine-ark-platform-terms
- https://cdn.deepseek.com/policies/en-US/deepseek-privacy-policy.html

精确核查范围与未闭环条件见provider-review.md。官方服务平台条款不自动覆盖当前endpoint/账户订单及原数据外发许可；dependencies.csv更新partial review，未伪称全部审核完成。其余依据均为本地冻结语料与审计。

## 未完成与交付范围

新增正式R1/R3/R4=0，R2未测；全体R1–R4未passed。仍有可独立工程未完成，已在progress.md明确逐项列出，不将其都推给专家/授权：逐条用途关联、语言主体条件修订、语义重复、有效标签/ADI、评测索引集成、正式蒸馏契约/费用恢复账本与加载器、资格看板及完整发布验证器。真实外部依赖为对应权利、模型账户条款与预算开闸、专家和qrels。R5–R9未取消。

结束前按CLI record创建独立不可覆盖manifest，并verify-all；提交前检查diff、暂存范围、根目录白名单与凭据。Git提交与指定SSH推送真实结果由最终答复提供，不在冻结文档自包含其提交哈希。
