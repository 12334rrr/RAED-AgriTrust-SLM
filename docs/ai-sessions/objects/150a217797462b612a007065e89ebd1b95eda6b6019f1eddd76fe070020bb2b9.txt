# 当前数据是否达标与免于用户人工审核的复核记录

## 可见请求

用户原话：「仔细查看项目的目前的数据是否满足项目的要求 我不是农业方向的专家 能不能不用人工审查」。

AI 摘要：重新核验最新数据与课题指标；区分原课题规定、项目自行采用的审核策略与有效测量所需证据，说明用户不必亲自充当农业专家以及减少新增人工的方法。

本记录是可见请求、操作、简要决策和结果的整理，不是完整客户端历史导出，不保存隐式思维链。日期 2026-10-09（Asia/Shanghai），本轮基线 HEAD 为 `af2383710e7397deabfe3f40bdfb784452704848`。

## 现场更新与决定

现场发现先前提示词交付后，已有新的 qualification 第 1 轮代码和真实运行，不以旧 `98b639e` 状态代替当前。读取 `CLAUDE.md`、课题要求、会话协议、README、架构、最新 qualification 会话/报告/配置/代码及原课题 P067–P082。

结论是数据当前未达到课题要求；用户本人无需具备农业专家资格或逐条审百万数据。原始课题未明文要求逐条人工，当前 `quality_pending_expert`、专家校准与全部来源 `human_approval_required` 是仓库采用的审核政策。分析允许提出新自动化方案，但本轮未变更正式门禁或冻结测量协议，未放行任何数据。

建议以自动规则、真实来源/许可和证据为基础，优先复用可核验的专业金标或权威结构化答案；不能把机器一致、原文可定位或自动评价分数伪装成人类签认或可信性验收。新增专业支持只针对无可靠标准的校准样本与高风险难例，用户不承担非专业签认。

## 实际只读审计

通过 PowerShell here-string 经 Anaconda Python 执行以下检查，审计 JSON 保存于 `docs/research/2026-10-09-current-data-acceptance-review.json`；两次主体检查退出码均为 0：

1. 当前 qualification manifest、基线 dataset manifest 与 reviewed-summary 的哈希绑定一致；当前有效来源台账哈希一致。
2. 读取新资格运行的 9 个正式 JSONL，实际 bytes=0、rows=0，空文件 SHA-256 一致；正式 index、普通 QA train、R3、R4 均为 0。
3. 调用 `data_pipeline.exports.loader_checks(root, {'processed': qual})`，检索和 R4 因空集失败，仍为预期阻断，不形成正式指标。
4. 全部普通 QA 候选流式读盘：214,734 行、非空 question/answer 均为 214,734，完整文件哈希匹配，约 1.191 秒。
5. 全部蒸馏准备流式读盘：800,461 行，非空 question=0、非空 answer=0，完整文件哈希匹配，约 3.273 秒。
6. 138 个来源均 rights_review，全部要求人工批准。实际六用途合计 yes=240、no=229、unknown=359；仅为机器权利判定，未放行。
7. 只读 SQLite 执行 `SELECT sid,count(*),sum(ambiguous) FROM recmap GROUP BY sid`：5,337,025 行、78 组 sid、9,966 行 sid 为空，未在有效台账中对应的行同为 9,966，歧义标志 0；约 7.598 秒。
8. 证据 pilot 250 行均 traceable，verified=0；专家 roster 为空。
9. 待审包实际读取行数：quality_strata=1,076，qa_fact_evidence=200，quality_recheck=100，r4_dimensions=500，pesticide_safety=100；队列可重叠，不作为独立合格数。

源码核对发现 `qualification.stage_export` 只 touch 空文件并将 formal_counts 写 0，没有新 sidecar 的非空 accepted 导出逻辑。此判断针对该新模块，未否认旧 data-unify 已有导出框架。

新审计指出第 1 轮报告的“无 source_id 0 条”与 actual recmap 的 9,966 条空映射不一致；第 1 轮会话的 197/191/440 权利汇总与实际台账 240/229/359 不一致。旧不可变报告和会话均未修改，新结论在本轮文件独立留存。

没有重新扫描全部 canonical 或重哈希 47 GB 原文库，没有进行农业事实认证，没有调用教师、embedding、付费 API、GPU 或发送第三方联系。未读取/输出 `.env` 或密钥。

## 官方研究与适用范围

实际通过 web 工具查询并打开以下原始论文页面，没有发送私有正文、样本、项目材料或会话内容：

- https://aclanthology.org/2024.eacl-demo.16/ — RAGAs：支持参考无关的自动开发评价；不直接证明本项目事实或用药安全。
- https://aclanthology.org/2024.naacl-long.20/ — ARES：自动评判结合少量独立人工标注进行预测误差校正；不能推定已在本项目校准。
- 检索线索 https://arxiv.org/abs/2309.15217 、https://arxiv.org/abs/2311.09476 。最终依据采用论文作者的 ACL 原始发表页，没有依赖第三方博客或自动摘要作技术证据。

关于复用已有专业金标以减少本项目新增标注的路径，是基于方法的建议和推断；本轮没有找到或验证覆盖全部农业四维和农药子集的完整适用金标。已有公开考试题不能机械改成 expert_verified。

## 文档与验证

新增完整复核与自动化路径报告 `docs/research/2026-10-09-current-data-acceptance-review.md` 及独立统计 JSON。README 增加该入口，保留历史完成审计和资格第 1 轮材料。

实际运行 JSON 算术/范围检查、文档相对链接检查、`git diff --check`，均通过；没有为文档改动新增或重跑单元测试。归档前实际执行：

```powershell
$env:PYTHONPATH='src'
$env:PYTHONIOENCODING='utf-8'
& 'G:/Languages/Anaconda/Anaconda/python.exe' -m raed_agritrust.cli verify-all --root .
```

结果为 `Verified 27 session manifest(s), 155 archived artifact(s)`，退出码 0。新报告打开请求通过 open_in_codex 返回 queued，不声称用户已实屏看到。

## 结束前存储动作与限制

本轮代码和门禁不变；方案是减少人工的审阅建议，不代表自动放行协议已实施或课题达标。保留启动时已有的未跟踪孤立对象 `docs/ai-sessions/objects/2f0013aca371fe4c716dc08c344fbeff96aca0ce2f02167ec50c96516fd0135c.txt` 及三个历史校准报告路径，不自动暂存、读取或删除它们。

将本记录、两个新报告、README 和复现依据以唯一 session ID `2026-10-09-current-data-acceptance-review` 冻结；随后执行 verify-all、明确路径与凭证检查、提交、通过配置 private SSH 远端推送。此段记录结束前待执行动作，成功与否以工具输出和最终 Git 为准；不强推，不公开发布，不打包原始数据。

包含 manifest 的实际提交由 `git log -- docs/ai-sessions/2026-10-09-current-data-acceptance-review/manifest.json` 找到，避免自包含提交 SHA。
