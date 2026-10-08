# 冻结首批的修正后实测对账

日期：2026-10-08（Asia/Shanghai）。历史运行 `fb-20261007-a02be4f` 保持原样；修正运行 `cal-20261008-v3` 从同一冻结样本对应的原始文件重建。以下不是全量外推，也不是人工农业事实验收。

## 互斥输入终态

每行按真实物理输入定位计数，表内各新终态之和等于该来源的冻结输入数。规范记录的质量状态、精确内容代表项和输入去重终态是不同维度。

| 来源 | 原始输入 | 旧内容候选 | 新内容候选 | 新待审 | 新题录 | 新拒绝 | 新解析失败 | 新内容重复 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| AGRIS-ODS | 10,000 | 2,081 | 1,570 | 1,357 | 2,990 | 4,081 | 0 | 2 |
| Mxode | 8,000 | 3,376 | 1,746 | 166 | 0 | 6,081 | 0 | 7 |
| 网页 | 1,500 | 883 | 692 | 281 | 0 | 453 | 69 | 5 |
| 基准 QA | 500 | 233 | 149 | 126 | 0 | 212 | 0 | 13 |
| 合计 | 20,000 | 6,573 | 4,157 | 1,930 | 2,990 | 10,827 | 69 | 27 |

新规范记录共 19,887 条；113 条无法转换为有效规范记录，其中 69 条记解析失败、44 条为空正文拒绝，但这些输入均保留在流水账，不从输入分母消失。所有新记录 ID 唯一，原文 hash、Schema 和已生成片段的字符范围校验通过。生成尝试/候选片段引用为 6,598；正文精确不同的候选片段为 6,565。旧候选正文精确不同的片段为 10,170；两者是规则与切块版本变化后的实际不同输出，均不代表 R1。

正式 index、普通 QA train、R3、R4 均为 0；教师调用和专家签认均为 0。新的首批只写 `CALIBRATION_COMPLETED`，没有全量 `COMPLETED`。完成清单及原文数据库的 26 个输出文件经独立 `--verify-only` 哈希复核通过。

## 变化的实际理由

只在旧来源定位或 ID 能唯一对应时记录逐条转换。19,843 条唯一对应；26 条存在歧义，131 条缺乏唯一历史对应。歧义及未解析对应没有按行号强配，也没有被当作 gold 迁移。

- 2,983 条旧 AGRIS 待审项转为 `metadata_only/metadata_discovery_only`，明确只有题录的发现用途。
- 1,465 条旧 Mxode 内容候选转为 `no_domain_context` 拒绝，旧单词/子串放行不再足够。166 条转为 `high_risk_requires_label_and_expert` 待审。
- 456 条旧 AGRIS 拒绝项因没有对应语种验证器转入待审；451 条因混合语种验证缺失转入待审，避免把未验证语言直接当垃圾。
- 252 条旧 AGRIS 拒绝项转为内容候选；这只是完整摘要与新规则下的候选信号，事实正确性仍未测量。
- 151 条旧网页候选转为高风险待审；124 条旧网页拒绝项转为候选。敏感信息、空正文、编码错误分别保留原因。

上述数量来自唯一对应子集，不能当作全 20,000 条的人工误删/误留率。全部状态、原因、hash 定位例与对应限制见 [聚合对账 JSON](2026-10-08-full-unification-calibration.v2.json)。待审复核包在受控的 `data/quarantine/full-unification/cal-20261008-v3/review_package.jsonl`；每层记录总体 N、样本 k、确定性选择 hash 与 k/N 概率，reviewers 和 review_decisions 为空，准确率及一致率为 `not_measured`。

## 基准 ID 与评测迁移

旧 14 次 QA ID 重复形成 14 个两行组：13 组来自不同原文件/上游定位且金标相同；1 组来自同一上游定位但金标冲突。新 ID 包含 dataset、revision、original_split、upstream_id 与正文版本；同内容保留来源链接，冲突版本保留并关联待审，不能仅换编号掩盖重复。

旧 500 行评测用保留数值/单位/Unicode 的问题键合并为 497 个不同问题，再加入 3 个真实原始高风险基准候选，得到 500 个待审问题。**500 是候选包数量，不是正式独立评测量。** context、专家、维度、可答性与有效农药 case 均待实际补证与审核；没有机械重标、虚构答案或外部教师调用。自动生成报告中的“旧评测 500 行合并为 500 个待审问题”应按这里及 `r4_migration` 的完整派生关系解释。

## 执行与复现

实际命令：

```powershell
$env:PYTHONPATH='src'
$env:PYTHONIOENCODING='utf-8'
& 'G:/Languages/Anaconda/Anaconda/python.exe' scripts/process_first_batch.py --run-id cal-20261008-v3 --stage all
& 'G:/Languages/Anaconda/Anaconda/python.exe' -m raed_agritrust.cli data-unify --run-id cal-20261008-v3 --verify-only
& 'G:/Languages/Anaconda/Anaconda/python.exe' scripts/audit_unification_calibration.py --out docs/research/2026-10-08-full-unification-calibration.v2.json
```

三条命令均退出 0。首批处理墙钟 512.808 秒，Windows 实际峰值进程工作集 306.15 MiB。中断恢复与一次性输出一致、变更输入/配置/源码绑定拒绝，已由跨进程工程测试验证；夹具不进入真实数量。

保留失败/历史校准：`cal-20261008-v1` 在空网页转为 document 后被契约拒绝，未写完成标记；修复后 v2 完成，但旧内存计量实现返回 0，不能用其证明实际内存。v3 修复了 Windows HANDLE 类型后重新运行，本文只使用 v3 的最终规则和资源实测。原始历史首批及旧 KB/评测未覆盖。
