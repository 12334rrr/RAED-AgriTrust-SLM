# ADR-0006：无新增人工的自动资格审核与数据发布协议

日期：2026-10-10。状态：已采用（执行协议 `auto-agri-qualification-v2` / `auto-agri-evidence-v2` / `auto-agri-release-v2`）。

## 背景

v1 资格流水线（`qualification-20261009-01`）把"逐来源人工权利确认 + 逐片段专家签认"作为 index/train/distill 的前置门禁，并把 `stage_export` 实现为只 touch 空文件、写死 rows=0。用户在
`prompts/AUTONOMOUS_DATA_CLEANING_AND_RELEASE.zh-CN.md` 中明确选择本轮走全自动路线：不新增人工数据审核、专家名单、签认或逐来源人工确认；无法自动确认的材料直接隔离，流程不停等人工。

## 决定

1. **新增独立版本，不改冻结 v1。** 新协议标识 `auto-agri-qualification-v2`、`auto-agri-evidence-v2`、`auto-agri-release-v2`；所有结果携带版本。v1 schema、字段语义（含 `expert_verified`/`human_confirmed`）、冻结协议（`retrieval-eval-v1`、`r4-evalset-v1`、`dosage-rules-v1`）与既有结果原样保留；v2 不伪装成 v1，也不写 v1 的专家字段。
2. **自动审核身份显式。** v2 每个判定记录审核方法（`official_source_checked` / `exact_span_checked` / `structured_rule_checked` / `published_gold_reused` / `model_assisted_uncalibrated` / `expert_verified` / `unresolved`），前五项不冒称本项目专家签认；自动判定同时保存 `human_review_performed=false`。新台账模式 `auto_verified` 表示机器权利查证，不冒称 `human_confirmed`。
3. **逐用途独立判定，fail closed。** download/index/train/distill/redistribute/external_teacher 六项用途分别保存 eligible、依据、证据引用、版本与原因。unknown 不当 yes；yes 不自动扩散到其他用途；一个用途 quarantine 不阻断其他用途。终态枚举：`accepted_auto`、`quarantine`、`metadata_only`、`rejected`、`duplicate_linked`。
4. **隔离是正常终态，不是等待。** 无法自动确认授权、事实支持或安全条件的材料进入 quarantine 分区并记录原因与未来重处理条件；本轮不设任何"等待人工"的运行依赖。
5. **非空导出是完成条件。** v2 导出必须实际读取资格侧表、流式写出正文/问答/引用，并从实际文件计算行数、字节与 SHA-256；required 角色零行判失败（`partial_ready`/`failed`），不得以空文件冒称完成。
6. **课题指标不预填。** 本次自动运行的完成状态与课题 R1–R9 验收状态分开报告；R7 歧义仍按 ADR-0001 待确认。

## 与 v1 的兼容

- v1 资格运行的台账、sidecar、报告与空正式文件原样保留；v1 `EffectiveLedger` 校验保持原行为。
- v2 台账是新的 ledger 文件（新 ledger_id），引用自己的证据哈希；真实权利冲突仍然阻断。
- v1 门禁要求专家时按 v1 阻断的测试保留；v2 测试用 v2 自身依据，不用假 reviewer 通过旧闸门。

## 局限（如实声明）

- 自动许可查证不是法律意见；非确定自由推断不进入直接使用的答案。
- 未测量的指标（近重复全局召回、事实泛化、自动判定误差、检索命中率等）报告为 not_measured。
- 本协议授权来自用户对执行方式的授权，不等于权利主体授予数据许可，也不等于批量付费 API、数据外发、GPU 租用或公开发布授权。
