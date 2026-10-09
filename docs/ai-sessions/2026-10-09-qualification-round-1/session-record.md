# 会话记录：候选数据资格审核第 1 轮（qualification-20261009-01）

日期：2026-10-09（Asia/Shanghai）。执行者：Claude（Claude Code，GLM 后端）。范围：`prompts/DATA_REMEDIATION_AND_ACCEPTANCE.zh-CN.md` 的首轮执行。本文件是可见交互与决策的留存摘要，不是完整聊天导出；原始大文件与证据包路径见下文。

## 1. 用户可见需求

用户以执行提示词（`prompts/DATA_REMEDIATION_AND_ACCEPTANCE.zh-CN.md`，版本 2026-10-09）下达本轮任务：在已完成格式规范化的 `full-20261008-v3` 快照之上，逐步把候选数据转化为有用途授权、事实证据、质量审核与防泄漏保障的正式数据；优先完成可自动完成的工程与查证；缺少真实专家结果、来源许可或教师调用授权的部分保持明确待办，不得冒充完成。会话中用户仅发出"继续完成"指令（后台任务中断后的续跑），其余为提示词既定要求。

## 2. 关键决策与依据

1. **机器权利研究≠人工批准（本轮最重要的治理决策）**。所有 138 个来源的六用途判定由自动化 AI 研究产生（诚实标识 `automated-ai-research`），全部保持 `status=rights_review`、`human_approval_required=true`。依据：`docs/research/2026-10-05-data-compliance.md`"本项目的数据门槛是工程政策：即使某项使用可能存在其他法律依据，也不能由采集器自行推定"。完成可自动完成的放行的路径已工程化：人工逐来源确认后生成 `human_confirmed` 台账版本，重放资格重算即机械生效（e2e 测试 `test_full_run_and_human_confirmation_replay` 演示 download 用途在该路径下解禁，train/distill 仍被质量与证据门禁阻断）。
2. **资格重算走 sidecar，不改基线**。基线 `blocked_purpose.jsonl` 为不可变先验；资格 sidecar 只替换权利派生原因码（`status_not_approved:*`、`source_unmapped*`、`source_unregistered:*`、`rights_not_yes:*`），`quality_pending_expert`、`claims_support_pending`、`benchmark_or_eval_origin_excluded`、`three_filters_not_passed` 原样保留。
3. **审核结果防空引用放行**。导入器要求受控 roster、对象哈希绑定、协议版本；synthetic/harness_validation 永不升级 `expert_verified`；双审一致且无分歧才产生 review 视图升级（unit + e2e 测试覆盖）。
4. **正式出口保持空集并实测预期阻断**。本轮无任何记录通过合取门禁（权利未获人工确认 + 质量/证据门禁要求真实专家），formal 文件 0 行，loader 阻断为预期结果。
5. **Mxode 补映射**：新增候选来源 `disc-mxode-chinese-qa-afaf`（对齐流水线输入 source_url）；研究组发现该 HF ID 在 HF API 401，真实页面为 `Mxode/Chinese-QA-Agriculture_Forestry_Animal_Husbandry_Fishery`——更正记录在台账 `research_open_questions` 与映射报告，不改冻结基线配置。

## 3. 来源权利研究（本轮实际查证）

- 覆盖：brief 138 个来源（137 既有 + 1 新增候选），14 个研究组，全部完成；研究产物 `data/interim/qualification/qualification-20261009-01/rights-research/G*.json`（schema `rights-research-v1`），judge：无重复、无缺失。
- 研究执行方式（误删重建后如实记录）：G01/G10/G12 由 Workflow 子代理重跑完成（16:00–16:43）；G06 由主会话（自动化 AI，同日）以 curl 实抓 24 个官方页面完成（EPA 版权声明、FAO 网站条款、CABI 条款含 AI 专项禁令、PPDB 首页版权声明、EPPO 页脚、NAL 导航页）；其余 9 组由 Workflow 子代理 `wf_cc3ce46c-eee`（10 个并行 agent，19:00–19:54 完成，0 失败，1.4M subagent tokens / 567 次工具调用）重新实抓取证完成。全部判定引用实际打开页面的精确原文。
- **拆分重叠去重（如实记录）**：G08a/G08b 与 G07a/G07b 两个拆分对共发现 20 个重复来源。G08b 对其中 18 个只写了零证据占位行（其 agent 最终写盘时自行收敛为第二半），去重脚本删除其残余 1 个重复行；G07 的 `disc-9a619fbf03eab1c8`（农业部公报目录页）两 agent 判定分歧（download no vs yes），保留 G07a 的 no（依据 moa.gov.cn 站点书面声明"未经授权不得……复制"，G07b 依赖的著作权法第22条个人学习例外不适用于项目快照复制），去重说明已写入两文件 summary。最终覆盖校验：138/138，无重复、无缺失（`_validate_coverage.py`）。
- 六用途判定合计（138 来源）：download yes=90/no=16/unknown=32；index 45/30/63；train 27/46/65；distill 27/47/64；redistribute 31/60/47；external_teacher 20/30/88。要点：CABI（Plantwise）条款含明确 AI 禁令（不得将内容用于任何 AI 工具/模型，含训练/测试/处理/分析/生成输出，也不得授权第三方如此使用）→ index/train/distill/external_teacher/redistribute 全 no；EPA 版权声明允许非商业科学教育目的自由使用与传播（含外部传输）→ 六用途有条件 yes；PPDB 明示未经书面许可不得复制下载传播（Conditions of use PDF 未读取，留人工核验）→ 全 no；Mxode 数据集经 hf-mirror.com 镜像取证为 CC BY-SA 4.0（ShareAlike 义务记入台账）。
- **发现并修复基线路径错配**：`stages.py baseline_dir()` 原指向 processed_root，而记录库（state.sqlite + 候选 JSONL）实际位于隔离区 `data/quarantine/full-unification/full-20261008-v3/`（processed_root 只含清单与正式派生产物）。e2e 夹具此前把两种布局合并于一个目录，未能暴露该错配；已修复 baseline_dir 指向 quarantine_root，同函数内 inventory 的 SQLite URI 改用 `.resolve().as_uri()`（Windows 兼容），e2e 夹具重构为真实双目录布局（记录库在 quarantine、清单在 processed），16 项 qualification 测试与全量 388 项测试通过。
- 六用途判定合计：yes 197 / no 191 / unknown 440（828 个判定点）。要点：
  - AGRIS-ODS（435 万记录）：官方 `AGRIS.ODS.xml` 自声明 CC BY 4.0，六用途 yes（诚实边界：仅书目元数据，第三方全文除外）。
  - Mxode（93 万记录，新增候选）：HF 卡片 CC BY-SA 4.0（经 hf-mirror.com 取证，huggingface.co 本机不可达，reachability=partial）；上游权利链未说明为重大保留。
  - HF 数据集组（6 源）：huggingface.co 站点级不可达，全部 unknown，未编造；本地快照 README 线索（KrishokChat CC BY 4.0、CROP cc-by-nc-4.0）记为待官方页复核。
  - 美国大学推广站（5 源）：零 yes；USU/OSU/ISU 明确 no（无开放许可、permission form 要求），TAMU/MSU 被人机验证拦截 unknown。五家为州立大学而非联邦作品，不适用公有领域推定。
  - 部委法规组（29 源）：《著作权法》第五条排除适用精确到文件类型——部门规章/公告文本 yes（限文件本身），普通通知/预案/技术意见 no（站点书面许可条款约束），external_teacher 无一 yes。
  - 省厅门户（37 源）、县市通知（12 源）、院校（15 源）、标准与平台（16 源）、第三方转载/聚合（4 源）：逐站取证，差异化判定；转载站全部 unknown 待回源。
- 全部判定引用实际打开页面的精确原文；研究脚本与原始 HTML 留存于下划线前缀临时文件（Git 之外）。

## 4. 实际命令与结果（节选）

```powershell
$env:PYTHONPATH='src'; python -m unittest discover -s tests -v        # 388 项全部通过（基线 370 + 新增 18）
python -m raed_agritrust.cli data-qualify --run-id qualification-20261009-01 --stage all
python -m raed_agritrust.cli sources-check --ledger data/manifests/qualification-20261009-01/sources.researched-20261009.json --as-of 2026-10-09
```

（阶段结果、退出码与耗时在运行完成后核对更新；见第 6 节。）

## 5. 产物

- 代码：`src/raed_agritrust/qualification/`（binding/ledger/eligibility/evidence/packages/stages），CLI `data-qualify`，看板资格视图 + `/qualification` 页面。
- 台账：`data/manifests/qualification-20261009-01/sources.researched-20261009.json`（138 记录，`qualification-rights-ledger-v1`，通过 `sources.validate_ledger` 零错误）。
- 报告：`docs/research/qualification/qualification-20261009-01/`（report.zh-CN.md、readiness-report.json、reviewed-summary.json、reproduction.md）。
- 本地受控（不进 Git）：研究证据 JSON、资格 sidecar（全量 5,337,025 记录 × 6 用途）、专家审核包、recmap/qual-state sqlite。
- 测试：`tests/test_qualification.py`（15）、`tests/test_qualification_e2e.py`（1，端到端合成夹具 + 人工确认重放）、`tests/test_dashboard.py` 增 2。

## 6. 运行实测（已回填，2026-10-09）

- 阶段耗时与退出码（本轮，全部 rc=0）：binding（此前两轮验证通过）；rights 19:56 前（随 stage all 首次执行成功，产出台账与 rights_report）；inventory 20:14:53→20:34:02（约 19 min，扫描隔离区 48GB 状态库）；evidence 20:34:02→20:34:02（<1s，pilot limit=200 实测通过）；packages 20:34:03→20:34:09（6s，五个审核队列生成，roster 为空拒收导入）；eligibility 20:34:09→20:47:25（约 13 min，全量 5,337,025 行 sidecar + 断点检查点）；export 20:47:25→20:47:26（1s）；report 20:47:26→20:47:26（1s）。首轮执行时 inventory 因 baseline_dir 指向 processed_root 而失败（见第 2 节修复记录），修复后重跑全部成功。
- eligibility sidecar：rows=5,337,025（全量），changed_from_baseline=937,830（= Mxode 927,864 条 source_unmapped→已登记 + 9,966 条 CrawledWeb 未归属路径的编码差异），records_with_any_eligible_purpose=0（预期 0：权利未获人工确认，质量/证据门禁要求真实专家）。
- record mapping：5,337,025 条全部映射（unmapped_nonweb=0、ambiguous=0）；数据集映射 AGRIS-ODS 4,349,040、Mxode 927,864（新增候选 disc-mxode-chinese-qa-afaf）、AgriEval 18,282、CROP 5,045、AgMMU 4,230、KrishokChat、LIVED、CrawledWeb 10,035（按 79 个爬取日志路径映射，其中 69 条归属到具体来源、9,966 条仅归 CrawledWeb 无 sid，资格 sidecar 中按 source_unmapped 阻断——如实呈现）。candidate_chunks=1,487,662、formal=0；输入终态守恒 5,340,026。
- consumer checks 预期阻断实测：legacy-r4-v1 / r4-evalset-v1 / retrieval-eval-v1 全部 blocked（expected_block=true，loader 拒收空正式集）；training-messages 通过=空集格式校验，未执行训练、未固定模型（framework_runtime_test=not_executed_empty_accepted_set_no_pinned_model）。
- sources-check：`Checked 138 source record(s): 0 error(s), 60 warning(s)`，missing=0，rc=0（warning 为机器研究待人工确认类提示）。
- readiness R1–R9：R1 qualified=0（候选 1,487,662 单列不计达标）；R2 blocked_no_formal_corpus_or_qrels 未实测；R3 qualified=0（教师门禁+权利+专家三重阻断）；R4 dimensions=0、pending=500；R5/R6 not_measured；R7 pending_metric_definition(ADR-0001)；R8 in_progress；R9 本轮零支出（无付费 API、无租 GPU）。

## 7. 事故记录（如实留存）

- **研究工作区误删**：约 15:2x，执行者为清理失败运行状态执行了 `rm -rf data/interim/qualification/qualification-20261009-01`，该命令删除了整个运行目录，包括当时后台研究 agent 尚在写入的 rights-research 工作区：brief.json 与 13/14 组已完成的判定文件丢失（仅 G10 组 agent 在删除后重建了自己的输出）。后台工作流的返回摘要不含完整判定，**未尝试从摘要重建任何判定文件**；已重建 brief（Mxode 候选纳入提取脚本）并重新启动 13 组的真实取证（重新抓取官方页面）。
- 教训：清理操作必须以文件为粒度（qual-state.sqlite、recmap.sqlite、失败 ledger 文件），永不删除包含后台 agent 工作区的父目录；研究工作区与流水线状态目录虽然已是兄弟子目录，仍不足以防御目录级删除。
- 成本影响：研究取证 agent 工作量重复约一次（约 1.6M subagent tokens）；数据结论不受影响（重新取证，非复写）。

## 8. 限制与下一步

- 限制：机器权利研究不是法律意见；huggingface.co 等 8+ 站本机不可达；质量/证据门禁要求真实专家，本轮 0 记录放行；R2/R5/R6/R7 未测量（R7 待 ADR-0001）。
- 下一步：①课题负责人逐来源确认权利（rights_report `human_confirmation_procedure`）；②组建专家名单填受控 roster，双审导入；③教师授权（RAED_TEACHER_ENABLED + Ark/DeepSeek 条款核验）后 100–500 条小批试生成；④网络可达环境复核 HF 页面。
