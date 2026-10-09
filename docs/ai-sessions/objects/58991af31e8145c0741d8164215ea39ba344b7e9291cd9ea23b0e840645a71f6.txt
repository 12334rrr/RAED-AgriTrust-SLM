# 候选农业数据资格审核执行提示词交付记录

## 可见请求与范围

- 用户原话：「已有候选数据仍需补授权、独立证据和专家审核  对啊数据进行处理啊  给出详细完整的的提示词」。
- 用户随后多次原话：「继续完成」。
- AI 摘要：用户需要可以交给访问本仓库的开发 AI 实际执行的完整数据处理提示词，重点是全量格式清洗之后的用途授权、主张证据、真实专家审核及正式导出。
- 本轮交付提示词与继续执行入口，没有把提示词编写当作授权放行、专家审核或数据资格处理已经完成。

本文记录可见请求、简要决策、工具操作和检查范围，不是客户端完整对话导出，不保存隐式思维链。基线 HEAD 为 `b2394cce7234e4834b558a8daade104e01c2fb80`，日期为 2026-10-09（Asia/Shanghai）。用户提供的浏览器所在页面仅为环境信息，本轮没有据此操作浏览器或变更看板。

## 交付与关键决策

新增 `prompts/CANDIDATE_DATA_QUALIFICATION.zh-CN.md`，353 行、22 个编号执行章节。以 `full-20261008-v3` 已完成快照为起点，覆盖数据位置和大文件资源控制、增量 sidecar、逐来源六用途许可查证、真实来源映射和台账版本、独立主张证据及 span、质量与用药条件、分层待审包、真实专家导入、资格合取门禁、去泄漏、QA/蒸馏/R4/R2、正式消费视图、看板详情、验证、交付物和自主推进。

更新旧完整整改提示词的开头，说明第三节为历史诊断，格式解析问题是否还存在应以最新稳定审计为准；链接到新提示词。更新 README 的执行入口与下一阶段说明，避免将已完成的全量清洗当成尚未执行。

特别明确以下工程与事实边界：

1. 1,487,662 条候选片段不等于 R1 正式量；800,461 条原文准备不是已生成蒸馏；500 个问题不是专家确认的 R4。
2. 官网许可范围须实际查证；明确开放许可可以在有真实依据的治理流程中逐用途处理，未知/冲突继续隔离。自动许可核验身份不能冒充人类或农业专家。
3. 保留现有 index/train/distill 的专家和事实门禁；新增审核引用须真实可解析，不能只填 approved/expert_verified。
4. 有效台账集需要版本替代关系，不能把所有旧 quarantine 与新 approved 无差别混用，也不能用“最新”覆盖真正许可冲突。
5. 蒸馏生成输入与生成后的三关分开，避免准备阶段 `three_filters_not_passed` 造成循环条件；源权利、事实、质量和 split 条件始终保留。
6. train 专用检查器不用于把 dev 改写成 train；冻结 R4 与检索协议变更需新版本及 ADR。
7. 外部条件缺失时交付具体待审包并继续独立工作；不伪造授权、专家、教师调用、训练或测量结果。

本轮没有新增网络研究、第三方联系、付费 API、教师/embedding 调用、模型下载、GPU 使用、数据外发或训练。新提示词要求后续执行者查证官网现行条款，并未在本轮断言任何新来源已获许可。

## 实际检查、命令与结果

完整读取 CLAUDE、课题要求及证据协议，检查 README、架构、最近会话、冻结协议、现有整改提示词、源权利/训练契约和 CLI 参数。`git status --short` 显示三个原有未跟踪历史校准路径，原样保留；`git remote -v` 确认存储入口为配置 SSH 地址 `git@github.com:12334rrr/RAED-AgriTrust-SLM.git`。

实际执行：

```powershell
$env:PYTHONPATH='src'
$env:PYTHONIOENCODING='utf-8'
& 'G:/Languages/Anaconda/Anaconda/python.exe' -m raed_agritrust.cli --help
& 'G:/Languages/Anaconda/Anaconda/python.exe' -m raed_agritrust.cli sources-check --help
& 'G:/Languages/Anaconda/Anaconda/python.exe' -m raed_agritrust.cli data-unify --help
git diff --check
& 'G:/Languages/Anaconda/Anaconda/python.exe' -m raed_agritrust.cli verify-all --root .
```

上述退出码均为 0。归档前 `verify-all` 实际结果为 **24 session manifest(s), 136 archived artifact(s)**。没有对 Markdown-only 改动新增或重跑单元测试；没有将上一轮 370 项测试冒充本轮结果。

通过 PowerShell here-string 传入 Anaconda Python 执行文档静态检查和只读元数据核对，成功退出码为 0，实际结果保存于 `docs/research/2026-10-09-candidate-qualification-prompt-validation.json`：

- 22 个连续章节、Markdown code fence 配对。
- 19 个已有路径、41 个相对文档链接可解析。
- 基线 dataset manifest SHA-256 与完成审计一致。
- manifest 内规范记录、候选片段、普通 QA、蒸馏准备、R4 待审和分层待审六项计数与提示词一致；这是元数据核对，没有再次逐行读取所有大文件。
- 9 个正式出口实际仍为空文件，与 manifest 的 rows=0 一致。
- 8 份非示例来源台账共 137 个唯一 ID；现有字段验证无 error，所有既有状态仍 quarantine。字段合法不等于获准使用，也不是本次新许可研究。
- 提示词 SHA-256：`27a1a5a6bad0663848e613b967d7f6c8835872e6cb7b186823991649e21e40b3`。

初次静态检查误把 manifest 的角色名写成 `r4_candidates`，产生 KeyError/退出码 1；实际角色是 `r4`，修正检查代码后全部通过。提示词的实际文件名 `r4_candidates.jsonl` 没有写错，不涉及数据修改。

本轮未重新计算 47 GB 原文数据库及全部大出口 hash，没有覆盖清洗文件、原库、台账或既有正式数据；没有运行全量 `data-unify`。静态校验不证明后续资格处理或课题指标已达成。

请求在 Codex 右侧显示新提示词，`open_in_codex` 返回 `queued`；只能确认打开请求已排队，不声称用户当前已看到编辑器。

归档前对 17 个明确文本产物运行 evidence 的 `_reviewable_bytes` 凭证/内容检查，实际通过；另检查本轮 diff 与所选路径。自动扫描范围有限，结合人工确认本轮只新增执行规范和脱敏统计，没有原始数据、真实身份、密钥或受限全文。

## 会话归档与存储

本记录、新提示词、入口改动、静态检查报告及关键政策/协议/已审计统计按新的 session ID `2026-10-09-candidate-qualification-prompt` 冻结。以下为结束前继续执行的存储动作，实际成功与否以工具输出、最终答复和 Git 为准：

1. `python -m raed_agritrust.cli record --root . --session 2026-10-09-candidate-qualification-prompt --file ...`，只归档本轮明确、已脱敏的文件和复现依据。
2. 再运行 `verify-all --root .`，检查新增 immutable manifest 和所有旧对象。
3. 凭证与暂存路径检查、`git diff --cached --check`，显式暂存本轮文件及 manifest 引用的对象，提交并通过配置 SSH 远端推送 main。
4. 含 manifest 的实际提交用 `git log -- docs/ai-sessions/2026-10-09-candidate-qualification-prompt/manifest.json` 定位，避免文档自包含其提交哈希。

原有未跟踪的 `docs/research/2026-10-08-full-unification-calibration.json`、`docs/research/full-unification/cal-20261008-v2/` 和 `docs/research/full-unification/cal-20261008-v3/` 不删除、不自动暂存。

## 当前数据结论与后续入口

目前已完成格式规范化，正式 index/普通 QA train/R3/R4 仍均为 0，专家签认和教师调用仍为 0；本轮没有改变这些结论。用户可复制新提示词全文交给能访问仓库的开发 AI，按其中步骤实际查证来源许可、补齐事实证据、组织真实专家审核，并在新版本中导出符合门禁的数据。不能根据提示词写完或界面存在宣称课题已经满足要求。
