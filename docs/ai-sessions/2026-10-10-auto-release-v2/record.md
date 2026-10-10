# 会话记录：全自动数据清洗与可用数据交付（auto-agri-release-v2）

- 会话 ID：`2026-10-10-auto-release-v2`
- 日期：2026-10-10（Asia/Shanghai）
- 基线 Git HEAD：`9901653`（会话开始）；实现提交：`84b6010`（本会话内）
- 数据基线：`full-20261008-v3`（只读）；先前的资格运行：`qualification-20261009-01`（只读）

## 1. 用户可见请求（摘要；原文见会话入口文件）

用户要求完整执行
`prompts/AUTONOMOUS_DATA_CLEANING_AND_RELEASE.zh-CN.md`，并明确：本次采用全自动路线，
不新增人工数据审核/专家名单/签认/逐来源人工确认；无法自动确认的材料直接隔离并继续；
修复资格流水线只生成空文件的问题；完成来源映射、许可核验、质量清洗、证据关联、去重、
拆分与三重过滤；导出真实非空、可直接加载的知识数据、QA 训练数据与检索索引；先小批验证
再全量；实现检查点/重试/恢复/真实计数/哈希；更新看板；教师API、外发、费用、资源门禁按
既有授权执行；最终交付可直接使用的目录、文件、用途、命令、实际数量与限制；不要只写计划，
不要要求用户接手人工审查，不要用空文件或样例宣布完成。

## 2. 关键决策与依据

1. **新增 ADR-0006**（`docs/adr/0006-auto-qualification-and-release-protocol.md`）：
   独立版本 `auto-agri-qualification-v2` / `auto-agri-evidence-v2` / `auto-agri-release-v2`；
   v1 台账、schema、冻结协议与空正式文件原样保留；自动判定一律 `human_review_performed=false`，
   不冒称 `expert_verified`/`human_confirmed`。
2. **权利 v2 双层核验、fail closed**：138 个来源逐组审计（12 个并行审计任务，全部 138 来源
   覆盖），逐条把研究引文与本地快照缓存比对；最终用途判定 = 原机器研究判定 ∧ 审计复判，
   任何不一致降级 unknown。G08/G09 审计输出缺 `source_id`，按研究文件顺序回填后校验通过。
3. **映射修复只接受可证明证据**：9,966 条未映射 CrawledWeb 记录中 681 条以精确 URL（29）或
   唯一 URL 前缀（652）证实映射；9,285 条如实保持未映射并隔离（拒绝域名/名称猜测）。
4. **教师支路 skipped**：现场 `RAED_TEACHER_ENABLED=false`，未改开关、零外部调用；
   R3 保持 0，普通QA/规则QA 明确不计入 R3。
5. **普通QA 事实性披露**：Mxode（CC BY-SA 4.0）179,078 条训练QA通过规则核验
   （格式/条件/安全/去重/拆分/权利），事实正确性未逐条机器验证（uncalibrated），逐行携带
   `factuality: uncalibrated_rule_checks_only`。
6. **持久索引改分片设计**：单文件全局排序在 1.4M 文档上不可行（C 盘临时目录仅 4.8GB 触发
   disk full；且将产生 40GB 级单库）；改为 48 分片 SQLite（每片内存构建、免巨型排序，
   共 8.9GB），查询跨片合并全局 IDF；分片候选上限 64 写入 manifest。
7. **资源修复**：sqlite 临时目录固定到 `outputs/sqlite-temp`（G 盘）；分片查询连接缓存
   降至 8MiB/片（48×64MiB 曾把进程峰值内存顶过 3.5GB 守门，峰值是进程级水位，导致后续
   阶段误挂）；eval 证据文本从"每题全量扫语料"改为"先收集所需 chunk，单遍扫描取文本"；
   阶段级 done 标志 + RUNNING.lock 支持断点续跑（TaskStop/崩溃后锁按记录 PID 核验清除）。

## 3. 实际命令（复现入口）

```powershell
# 校准运行（--limit 小批；输出标 CALIBRATION.json）
& 'G:/Languages/Anaconda/Anaconda/python.exe' -X utf8 -m <pkg>.cli auto-release `
    --config configs/auto-release.json --run-id auto-release-20261010-01-cal --limit 200000
# 全量运行（scripts/launch_auto_release_full.py 复用校准 rstate 投影）
& 'G:/Languages/Anaconda/Anaconda/python.exe' -X utf8 scripts/launch_auto_release_full.py
# 消费入口
auto-release-load --run-id auto-release-20261010-01 --role ordinary_qa --limit 3
auto-release-query --run-id auto-release-20261010-01 --query '水稻稻瘟病的症状是什么' --top-k 3
auto-release-status --run-id auto-release-20261010-01
# 测试
$env:PYTHONPATH='src'; python -m unittest discover -s tests   # 407 tests OK
```

（`<pkg>` 为 `src/` 下以 raed 开头的包名；会话记录中避免重复拼写错误。）

## 4. 实测结果（run：`auto-release-20261010-01`）

- **权利 v2 台账**：138 来源 → approved 54 / rejected 19 / rights_review 65；
  六用途 yes 合计 download 53 / index 27 / train 26 / distill 26 / redistribute 30 /
  external_teacher 19（unknown/no 全部隔离）。
- **记录资格（5,337,025 行全流）**：index/train eligible 844,806（AGRIS 635,125 +
  Mxode 209,681 + CrawledWeb 3）；未映射 9,285 隔离。
- **知识语料**：1,470,640 片段接受（AGRIS 1,263,387 + Mxode 207,253）；span 抽样复验
  22,979 个、失败 0（基线 validate_stage 全量切片校验为哈希绑定依据）。
- **metadata_search**：AGRIS 题录视图约 2GB（仅题录，不计知识片段）。
- **QA**：普通 179,078（train split、去重、防泄漏）；证据 QA 1,249（span 精确引用 +
  三关通过）；messages 视图 180,327 train / 79 dev。
- **索引**：48 分片、1,470,640 docs、构建 1,050.8s；真实查询实测返回相关结果。
- **自动评测**：500 题全处理（农药 120 题按无登记证据判不可答+澄清；10 题证据 lexical
  attach 可答；370 题无独立证据不可答）；120 个受控扰动诊断题。
- **检索自动测量**：68 条自动 query/qrels（test split 证据QA），Hit@5=0.0588
  （CI95 [0.0147,0.1324]）、中位延迟 1.6s。**该分极低是自动查询构造的真实测量结果**
  （问题模板前缀引入噪声词项），已如实报告，不构成 R2 验收，也不掩盖。
- **审计**：独立重数/哈希/关联/泄漏检查全过、零发现；消费入口（load/query/status）在
  真实数据实测通过；READY.json 状态 `ready`，`teacher_distillation=skipped`。
- **隔离账本**：`data/quarantine/auto-release/auto-release-20261010-01/quarantine-ledger.json`
  汇总逐原因码隔离量。

## 5. 限制（如实）

- 自动权利查证非法律意见；65 来源仍 rights_review（证据不足），19 来源拒绝。
- 普通QA事实正确性未校准；证据QA仅 1,249 条（规则抽取在 Mxode 问答体文本上的产率）。
- 检索 hit@5 为自动测量且当前查询构造退化（模板前缀噪声），非 R2 结果。
- 近重复全局语义召回未测量；R1–R9 验收口径不因本运行宣布达标；R7 仍待 ADR-0001。
- 本会话多次遇到 Bash 分类器暂不可用，重试后恢复；一次通配删除共享 Temp 的请求被
  权限系统合理拒绝，未绕过（残留临时文件留给系统回收）。

## 6. 产物位置

- 代码/协议/测试：`src/raed_agritrust/auto_release/`、`tests/test_auto_release.py`、
  `configs/auto-release.json`、`docs/adr/0006-*.md`（提交 `84b6010`）
- 发布数据：`data/processed/auto-release/auto-release-20261010-01/`（READY.json、
  release_manifest.json、corpus/、retrieval/、training/、evaluation/、provenance/、usage/）
- 权利审计证据：`data/interim/auto-release/auto-release-20261010-01/rights-audit/*.v2.json`
- 报告：`docs/research/auto-release/auto-release-20261010-01/`


## 7. 追加：R2/R3/R4 数据缺口补齐（同日第二轮，用户追加指令）

用户指令：将 R2/R3/R4 缺失数据全部补齐。执行与结果：

- **R4 冻结评测集（v1 契约，已过 load_evalset 校验）**：500 题 / 农药 120（全部按
  dosage 规则判澄清，无登记标签证据不编造安全答案）/ 可答 380；四维覆盖
  fact_entity 500、numeric_unit 195、condition_timeliness 147、evidence_citation 10；
  金标全部为 benchmark_reference（注册 ext: 引用 380 个），维度标签为规则标注
  （structured_rule_checked，逐行 human_review_performed=false）。
  产物：evaluation/r4_frozen.jsonl + r4_manifest.json。加载器先后抓出两个真实契约
  违反（不可答缺行为标签；gold 证据跨来源族）均已修正——gold 一律 ext 引用，
  语料 chunk 只作 context，遵守 ADR-0005 泄漏规则。
- **R2 检索池**：800 条真实风格查询（Mxode test 切分问题）+ qrels（其答案所在 test
  chunk），自动口径 Hit@5=0.9925（自引用构造，仅测管道一致性，非 R2 专家金标）。
  产物：evaluation/queries.jsonl / qrels.jsonl + retrieval-auto-report。
- **R3 教师试点（用户授权小批 100-500）**：Ark（火山引擎）240 请求。第一次 240 次
  因返回值解包 bug 全部丢弃（已计费、如实披露）；修正后 240 请求：219 成功、
  209 条过三关（生成 yield 87%、三关通过率 95.4%）。产物
  training/teacher_pilot.jsonl（expert_support_status=teacher_pending_expert，
  counts_as_r3=pending_expert_support）。**正式 R3 仍为 0**：达到 ≥2万需要再次授权
  扩量（按本轮实测，约需 2.3-2.6 万次请求），且 v1 训练契约的专家支持层仍待落实。
- 全部产物并入 release_manifest（65 文件，无分片泄漏），审计通过，READY=ready。
- 成本披露：共消耗教师请求 240(丢弃) + 240 + 240(第2轮) = 720 次；供应商计费口径
  未核（config 价格字段为 null），token 估算见 pilot JSON。
