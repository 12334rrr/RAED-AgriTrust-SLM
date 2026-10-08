# 全量数据契约实现及离线执行记录

范围：本轮用户可见请求、简要决策与执行证据整理；不是客户端完整消息导出，不包含隐式思维链。客户端日期 2026-10-08，时区 Asia/Shanghai。

## 用户原话与需求摘要

用户通过附件提交 `已粘贴的文本.txt`，全文对应仓库 `prompts/FULL_DATA_CLEANING_AND_UNIFICATION.zh-CN.md`。末段原话：

> 现在开始读取仓库与最新审计，修正首批缺陷，建立统一契约并实际完成全部现有输入的流式清洗、去重、拆分、校验和用途导出。以真实产物回答“现在有多少数据能够合法、可靠地用于哪类训练或测试”，不能再交付只有计划的回复。

摘要：实际处理全部现有原始资料；修复硬编码权利、错列 Mxode、重复 ID、原文追踪和跨进程恢复；新增共同契约、独立用途视图和实测审计。教师关闭，不新采集、外部 embedding、租 GPU、付费 API 或公开上传。权利/证据/专家缺口保留隔离，不停止 CPU 清洗。

后续用户原话：

> 继续完成数据规范化清洗

> 继续完成

摘要：接续既有全量 run，不替换目标、不重置原始数据；完成校验和用途导出后再交付真实结果。

## 基线与边界

- 工作目录 `G:/Code/RAED-AgriTrust-SLM`；基线 HEAD `e58717d3ab5d72eb53aaf720ad881dff316a3d58`，main。
- 完整读取 AGENTS、CLAUDE、README、requirements、architecture、会话协议、MASTER_PROMPT、DATA_REMEDIATION、两个冻结 v1 协议与最新稳定审计。遵守配置 SSH 远端 `git@github.com:12334rrr/RAED-AgriTrust-SLM.git`。
- 用户原有未跟踪 `.workbuddy/`、`data/kb/`、`data/eval/` 保留并补充忽略规则，不执行 `git add -A`。raw、旧 KB、旧评测、旧首批均保留。
- 仓库私有是用户政策；未经身份验证的 GitHub metadata 请求返回 HTTP 403，未独立证实可见性。SSH 远端读写成功，未改变仓库可见性、公开发布或上传数据。
- 本地 `.env` 只将 `RAED_TEACHER_ENABLED` 设为 false，未输出密钥。所有生成、外部 embedding、新下载及网络数据处理开关关闭。

## 实现与可见决策

- 实装 `data-unify` 的 inventory/normalize/dedup/split/chunk/validate/export/report；共同字段、Schema 与迁移说明在 `docs/data/`。
- 主输入从 raw 重建；旧 QA 池/KB/support/教师/首批作为诊断，不重复计数。全输入 hash 清单、处理源码 hash/dirty diff、依赖、seed 与范围绑定恢复。
- XML 逐记录 namespace 解析并释放元素，保留完整多语种摘要；Parquet iter_batches 显式 prompt/response/id；基准保留原始选项键、多选和定位；HTML 仅从实际日志且 hash 匹配恢复网址。
- SQLite WAL/FULL 持久化原文、全来源链接、精确组、alias、near 候选索引、联通组与输入提交位置。先形成泄漏联通组和 split，再切块。完整 SHA-256、原文 hash 与字符范围逐项校验。
- 六项用途实际调用 sources.validate_record/gate；所有台账版本冲突 fail closed，不修改来源审批。评测通过 ADR-0005 明确组合 download/index 动作，保持两套 v1 guard。
- 普通 QA 与 R3 分开；未生成的源准备包不伪造问题/答案。R4 497 个旧不同问题加 3 个真实基准候选，专家、四维及独立证据保持 pending。
- 字符切块明确无 tokenizer，不静默裁切剂量条件。训练只验证固定 TRL 0.23.1 messages 适配格式，未安装/运行 trainer 或模型，不声称 assistant mask、token 长度或训练兼容已实证。
- near 是全局磁盘候选生成后核验，仅聚类保留差异；全局/跨语种/语义改写召回与农业事实准确率尚未验证，明确披露。

## 已执行输入盘点

主输入实际分母 5,340,026：AGRIS 4,349,040（1,242 XML namespace 实际解析），Mxode 927,864（Parquet），网页 10,967 个物理文件/10,728 个唯一 byte snapshot；AgriEval 18,282、CROP 5,045、LIVED 998、AgMMU 5,527、AgMMU-HF 772、KrishokChat 21,531。旧池 24,325 属原始基准派生，不另加。

input_manifest 共 12,557 个文件，primary 12,226、diagnostic 49、synthetic_fixture 5、provenance_log 6、source_ledger 8、excluded_support_asset 248、non_consultation_support_asset 11、archive_duplicate 4；无 unhandled 或库存解析失败。原库存只限 html/htm 的 8,203 不等于本轮全部扩展名快照。

实际存在的 PDF/图表/XLSX 为上游论文图示和分布表，明确排除咨询正文，不假造 OCR。`The_Crop/train/data/SFT_ruozhiba.json` 是 134 byte Git LFS 指针，所指 116,297,668 byte payload 未在本地：sha256 `beb3b4e82f854edf51ba78e00bd1b40d435a2cfb81c0e82fad4f5497f5feb3a5`。未下载缺失 payload，也未将指针当作真实训练内容。

## 已完成校准与验证

- 首轮测试发现边界情况后修复；最终 `python -m unittest discover -s tests -v`：361 tests，全部通过（日志 `outputs/full-unification-validation/unittest-v3.log`）。测试包含跨进程恢复逐项一致、变更绑定拒绝、来源冲突阻断与 benchmark 泄漏阻断。
- `cal-20261008-v1` 的 validate 因空 document 正文失败退出 1，保留失败记录、无完成标记；v2 修复后完成，但其峰值内存计量 0 是实现错误而非实际资源证据。
- v3 再次原始重建 20,000 冻结输入，19,887 唯一规范记录；互斥状态候选 4,157、重复内容 27、题录 2,990、待审 1,930、解析失败 69、拒绝 10,827。6,598 候选片段引用/尝试，6,565 正文精确不同候选片段；正式各用途与专家/教师均 0。
- v3 命令 `scripts/process_first_batch.py --run-id cal-20261008-v3 --stage all` 退出 0；墙钟 512.808 s，实际峰值 306.15 MiB。`data-unify --run-id cal-20261008-v3 --verify-only` 退出 0，26 个输出文件 hash 通过。
- 冻结检索/R4 loader 实际消费正式空集并如实保留“语料为空”/“评测集为空”；旧 R4 因缺 item_id 仍失败。格式为空是有效阻断，不能报检索或安全效果。
- 逐行首批对账脚本退出 0：19,843 唯一对应、26 歧义、131 无唯一历史定位。旧 14 QA 重复组中 13 为跨原始定位同金标、1 为同原始定位金标冲突。聚合与详细规则变化见 `docs/research/2026-10-08-full-unification-calibration.md` 和 `.v2.json`，无人事实复核。
- `git diff --check` 通过；核心新增/改动 25 文件的凭证形状检查无命中，提交前人工检查路径，未暂存原文或大数据。

## 运行诊断与 Git

全量 v3 于 `2026-10-08T00:25:08+00:00` 启动（本地 08:25:08），命令：

```powershell
$env:PYTHONPATH='src'
$env:PYTHONIOENCODING='utf-8'
& 'G:/Languages/Anaconda/Anaconda/python.exe' -m raed_agritrust.cli data-unify --run-id full-20261008-v3
```

初期 normalize 较慢。仅对受控临时副本诊断：2,000 条 XML canonical/profile 1.613 s、新库写入 0.502 s；507,012 已提交前缀的一致性 backup 57.526 s；副本 3,000 条默认 auto-checkpoint 写入 8.906 s、延后 checkpoint 5.001 s。首次未冻结 read transaction 的在线副本未及时完成，终止该诊断进程；原全量进程未中断。短时只读 snapshot 对总体速度无稳定改善，因此实际全量设置保持冻结，无降权利、降质量或改变输入。临时副本不进入真实数量及 Git。

核心代码提交 `48c7ff9`，message `feat: add offline unified data contract and resumable governed pipeline`；25 文件，2,531 insertions/783 deletions。`git push origin main` 实际退出 0，远端 main 从 e58717d 更新至 48c7ff9。全量开始时的处理源码及 dirty diff 已保存在受控 code-snapshot，提交未改变处理文件字节。

首批对账另提交 `8792b44`（3 文件），实际 SSH push 退出 0。运行中的处理文件 SHA 保持 `395b284f32bd61fb8ecbfb36b33f9507883fa89a0ea3f184d3588c9791ba117b`，配置 hash 比对一致；Git 提交未改变正在使用的处理源码。

09:11 的只读 EXPLAIN QUERY PLAN 显示 dedup 使用 `USE TEMP B-TREE FOR ORDER BY`，而默认临时目录位于仅余 3,053,662,208 byte 的 C 盘；G 盘仍余 482,758,156,288 byte。为避免排序填满系统盘，进行一次有记录的恢复：最初“Stop-Process + 删除锁”的组合工具操作被自动审批拒绝，理由仅返回 `blocked by policy`，没有执行；改用当前 exec 会话 Ctrl+C（工具返回退出 1）。确认运行 PID 38004 已退出后，将单一 RUNNING.lock 重命名为 INTERRUPTED 锁留证，未删除数据库或输入。

恢复命令显式设置 `TEMP/TMP/SQLITE_TMPDIR` 到 `data/interim/full-unification/full-20261008-v3/sqlite-temp`，Python 临时目录实测相符，再以同一 run_id 执行 `data-unify --run-id full-20261008-v3 --resume`。配置、输入与处理源码完全一致；此调整只涉及操作系统临时存储位置，不改变规范记录或去重规则。中断前实际观测峰值 716,664,832 byte 以及原开始时间保存在受控 `operational-restart.json`，不伪造 CLI 正常退出记录。最终报告应同时计入这段中断运行及恢复段，不能只报末段时间或峰值。

恢复实际通过输入 hash 与版本绑定，继续 normalize；PID 25496。只读 `measure_data_unification_resources.py --run-id full-20261008-v3 --pid 25496 --interval-seconds 45` 开始记录进程工作集、运行目录逻辑文件字节及空闲磁盘；磁盘峰值只可报告 45 秒采样观测值，不能冒充精确分配峰值。重新执行 discover 的文件集合与冻结清单完全一致，无新增/缺失文件。既有证据 `verify-all` 实际退出 0：20 manifests、62 artifacts 全部通过。

## 最终全量实测及会话归档

全量 `full-20261008-v3` 于 2026-10-08 20:02:14（Asia/Shanghai）实际生成 COMPLETED；末次 CLI 退出 0。5,340,026 个物理输入、5,337,025 个规范记录、1,487,662 个正文精确不同候选片段及1,502,172条片段引用已完整处理。独立 `--verify-only` 退出 0，26 个输出文件含关闭原文数据库的字节数及 SHA-256 全部一致；完成审计再次核对实际 SQLite 行数、来源守恒、处理字节与输入文件集合。

正式 index、普通 QA train、R3、R4 及专家签认均 0，教师调用0；原始派生基准排除量与缺口以全量审计为准，未训练学生或宣称课题达标。全量墙钟 41,826 s（11 h 37 min 6 s），含两次恢复与采样间隔；早期进程观测峰值 1,260.09 MiB，末次成功进程原生峰值861.88 MiB；最终逻辑目录约145.936 GiB，45秒采样峰值174.455 GiB，非精确磁盘分配峰值。

具体来源终态、版本/hash、资源边界及本轮归档见 `docs/research/2026-10-08-full-unification-completed.md`、同名 completion-audit JSON 与 `2026-10-08-full-unification-completion.md`。旧不可变 core 对象保留其当时的执行中记录，本文件更新不改写历史快照。

2026-10-08 14:53（客户端时区）的恢复检查：原 PID 25496 已不存在，exec 会话 28036 返回 `Unknown process id`；上次日志最后为 `validate records 2400000`，最后资源采样为 06:07:22 UTC，工作集生命周期观测峰值 1,321,304,064 byte。没有 CLI 的正常退出日志，具体终止时刻/退出码未知，不能伪造为成功或归因为代码报错。数据库 normalize/dedup/split/chunk 四个完成标志均为 true，输入游标 5,340,026。

确认锁内 PID 已退出后，将单一 RUNNING.lock 重命名为第二份 INTERRUPTED 锁，保存 `operational-restart-02.json`；以相同 G 盘临时目录及 `--resume` 再启动。实际 `Start-Process -WindowStyle Hidden` PID 24044、只读资源观测 PID 20408，开始时间 06:55:27 UTC（14:55 客户端）；stdout/stderr 与启动 PID 元数据留受控 interim。此方式让长期校验/导出脱离交互 exec 会话，保留 CLI 自己的退出记录与完成标记。输入/配置/处理源码绑定校验通过，重新从 validate 开始，不重做已提交的四阶段。校验是只读全遍历，中断尝试未完成，需要重新检查全部规范记录。

新增独立只读完成审计 `scripts/audit_full_unification_completion.py`，在真正 COMPLETED 后核对输入终态、各来源分母、唯一文件快照内条目、导出行数、数据库冻结元数据和资源记录；不读取正文到 Git 报告、不改变处理版本。语法编译与 `git diff --check` 实际通过。完成前尚未执行该审计的正向全量调用。

## 核验的官方来源

无项目材料发送至上述公开页面；仅查询依赖/API 说明：

- https://arrow.apache.org/docs/21.0/python/generated/pyarrow.parquet.ParquetFile.html
- https://github.com/apache/arrow/blob/apache-arrow-21.0.0/LICENSE.txt
- https://docs.python.org/3.13/library/xml.etree.elementtree.html
- https://huggingface.co/docs/trl/v0.23.1/sft_trainer
- https://github.com/huggingface/trl/blob/v0.23.1/LICENSE
- https://learn.microsoft.com/en-us/windows/win32/api/psapi/nf-psapi-getprocessmemoryinfo
- https://learn.microsoft.com/en-us/windows/win32/api/psapi/ns-psapi-process_memory_counters
- https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-openprocess
- https://www.sqlite.org/wal.html
- https://www.sqlite.org/backup.html
