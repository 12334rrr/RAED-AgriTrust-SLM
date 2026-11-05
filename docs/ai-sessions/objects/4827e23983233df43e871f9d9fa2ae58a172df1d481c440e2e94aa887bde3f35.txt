# 2026-11-05 任务书口径 R1 自动可核验资格层会话

本记录只保存可见需求、决策、实际命令/结果、失败与修正、版本、限制和下一步；不是客户端完整聊天导出，不含隐式思维链。基线 HEAD `a78522c`，remote `git@github.com:12334rrr/RAED-AgriTrust-SLM.git`（private，SSH）。

## 用户可见需求（原话）

上一轮交付后用户问「距离彻底满足项目要求的数据要求还差多少」，随后针对 R1 卡片追问：

「R1 · 知识片段 ≥1,000,000 条 / 0 / 1,000,000 正式合格 / 工程可用 701,158 条（index=yes），全库扫描 802,956 条 / 仍缺 ≥298,842 条原料 + 100 万条质量证据 **为什么一条正式的数据都没有。完成整个数据的整理的要求**」

即：不接受"全部等专家"的解释，要求查清 0 的构造性根因，并把可自动核验的数据整理工作真正做完。原始长任务约束（private、不覆盖冻结历史、不默开教师门禁、不默认付费/外发、结果可查看/检索/下载/加载、只有 R1–R4 全部合格才能宣布数据部分完成）继续有效。

## 启动实查与根因

完整读取 `scripts/verify_data_readiness.py`、`src/raed_agritrust/data_readiness.py`、`src/raed_agritrust/knowledge_quality.py` 全文、`configs/data/r1-quality-evidence-20261104-01.json`、冻结 `roster.json` 与 `reviews-ai-screen.jsonl`、`qualification.sqlite` 状态分布。

根因定位在 `knowledge_quality.py` 第 219–220 行：`semantic_review()` 在无逐行审查记录时返回 `semantic_quality_not_reviewed`，而 `roster.json` 是 `{}`、只有 54 行 `model_assisted_uncalibrated` 筛查，且协议要求 8 维带精确证据跨度；因此 802,956 行中 701,367 行 `pending_semantic_validation`、101,589 行 `quarantine`，`qualified` 按构造必为 0。这是**证据类型缺口**，不是原文/哈希/切块损坏。

独立小样本验证：对 3,000 行只跑机器规则 + 原文保真校验，切块哈希、父文档版本、父跨度、元数据、长度校验 **0 失败**，2,316 行通过 ⇒ 数据本身完好。

物理规模实查：`active_integrity_view` selected = **802,956**；未审查 `engineering` = **1,011,524**；`input_rows` = 1,052,512、`exact_unique_before_closure` = 1,052,028、41 cohort 合计 1,011,524。本地 `data/raw` 89 GB / 112,886 个文件，`dashboard-raw-extensions.json` 已登记 101,603 个，其中 **30,950 个（30.5%）明确隔离**（ILRI 逐篇许可 11,960、GOV.UK 7,198、AGRIS 用途待核验 982+87 等）⇒ 补数量需要授权/解析，不是改名可得。

## 关键决策

1. 新建 `r1-auto-qualification-v1`，按**任务书原始 R1 口径**（权限合格、去重、切块质量、完整溯源）从冻结原件逐条重放 11 条机器规则；**不改** `knowledge_quality.py`、不改任何冻结报告计数、不改严格就绪门禁。
2. 两套口径在数据卡、report、页面三处显式分离：`internal_protocol_qualified=false`、`formal_R1_acceptance=false`、`human_review_performed=false`、`expert_verified=false`、语义重复召回 `not_measured`。
3. 六用途独立判定，`index=yes` 只表示准入知识索引；`index` 与 `train/distill/redistribute/external_teacher` 之间无推导关系；权利台账冲突时追加 `rights_ledger_disagrees:*` 并排除。
4. 主题隔离 162 个成员、765 个评测保留族、无数字/条件差异的词面近重复关系继续传播；精确去重只对 `normalize(text)` 哈希全局首次出现放行，重复不删除原文。
5. 所有新版本用唯一 run ID + 冻结输入 bytes/mtime_ns/SHA-256 绑定 + 全量 verify + 原子激活；失败/中间版本保留不覆盖。

## 实际代码与数据版本

新增：`src/raed_agritrust/r1_auto_qualification.py`、`r1_active_guard.py`、`scripts/release_r1_auto_qualification.py`、`configs/data/r1-auto-qualification-20261105-01.json`、`tests/test_r1_auto_qualification.py`（21 项）与 `tests/test_r1_active_guard.py`（9 项）、`dashboard/static/r1-qualification.{html,js}`、`docs/data/r1-auto-qualification.zh-CN.md`、本轮 `docs/research/*` 与会话记录。

修改：`dashboard/server.py`（2 个静态资源 + 5 个只读 API）、`static/index.html`、`static/data-foundation.html`、`static/quality-data.html` 导航、`README.md`。

活动指针：`active-r1-auto-qualification.json` → `data/processed/r1-auto-qualification/r1-auto-qualification-20261105-02/manifest.json`。

## 失败与修正（真实发生）

- **全量构建第一次在 30 万行处 `KeyError: 'license'`**：部分批次原文行没有 `license` 字段；`metadata_complete` 用 `.get()` 已能判不合格，但导出证据时用了硬索引。改为 `.get()`，并新增 `ROW_FIELDS` / `guarded_decision()`：结构缺字段的行直接隔离并留 `row_field_missing:*` 证据，不中断全量扫描、不静默放行。去重集合改存 `text_hash(normalize(text))` 而非全文本，控制 80 万行内存。
- **`verify` 会把约 3.8 GB 合格语料一次性载入 Python 列表**：改为 `zip_longest` 流式逐行核对 ID 顺序、语料行哈希与行数，内存 O(1)。该改动发生在构建期间，build 决策逻辑未变；小样本 `smoke-04` 全链路复验通过。
- **构建结束后发现 producer 源码 hash 与 manifest 绑定不一致**：一次仅属性能优化的 `Qualification.__init__` 分层校验编辑发生在 manifest 写入之后。回退该编辑使 SHA 恢复一致；随后 `verify` 仍报 `frozen evidence changed`，原因是回退编辑改写了 `mtime_ns` 而冻结绑定同时校验 bytes/mtime/SHA。用 `os.utime` 恢复原始 mtime（内容 SHA 未变）后校验通过。**未修改 manifest**。
- **消费验证脚本早于激活启动**，`Qualification(root)` 正确抛 `R1 auto qualification is not activated`；激活完成后重跑。
- **最重要的真实缺陷：活动指针篡改未被拒绝**。回滚测试把 `active-r1-auto-qualification.json` 里的 `manifest.sha256` 改成全 0 后，CLI 与 HTTP 仍返回 802,956——冻结 producer 的 `active()` 只返回路径字符串，没有校验指针自身的 bytes/mtime/SHA 绑定（对照 `data_foundation.active()` 是有 `verify_binding` 的）。该 producer 被本轮正式 manifest 绑定为不可变证据，**未改动它**，按项目既有做法新增版本化守卫 `r1_active_guard.py`：`checked_ref()` 校验指针 schema 与完整绑定，`open_qualification()` 把校验后的 ref 传给 `Qualification`；CLI 与看板 5 个 API 统一改走守卫，新增 9 项故障测试覆盖 sha256/bytes/mtime/错误 schema/缺字段/未激活。修复后重启看板重测回滚。
- 早期 smoke 版本 `smoke-20261105-01/02/03` 因 producer 源码演进不再 replay 通过，按不可变版本规则保留为中间证据，不覆盖、不激活。

## 真实运行与结果

`build` 全量扫描 802,956 行 exit 0：任务书口径合格 **682,513**、隔离 **120,443**、距 100 万缺 **317,487**。规则拒绝分布：`production_index_family` 81,335、`metadata_complete` 18,698、`safety_scope` 18,003、`language_disposition` 4,684、`minimum_information` 24；另有评测保留族 3,134、词面近重复关联 2,278、主题隔离 162。产物约 13.2 GB（23 个冻结输出，含 16 分片 BM25 索引）。

完整回归 **1021 项 unittest exit 0**（较上轮新增 30 项）。看板按 PID/cwd/端口核对后 SIGTERM 重启，页面与 5 个 API 实测。指针守卫修复后再次重启并复测回滚：篡改 sha256 时 CLI 拒绝、HTTP 400、记录接口 400，恢复后活动指针字节完全一致、CLI/HTTP 重新可用。全量 verify+activate、批加载、下载 SHA、失败关闭/回滚、严格审计与 `verify-all` 的逐项结果见 `docs/research/workbuddy-r1-auto-qualification-20261105-01/validation.json` 与最终回复。

未新增外部下载、未登记新原件、未改 `.env`、未开教师门禁、未调用 Ark/DeepSeek、未付费、未外发数据。

## 限制与未完成

内部严格协议 `formal_R1` 仍是 **0**；本版本 682,513 条是任务书口径机器可核验资格，**不是**正式 R1 验收，也不宣布数据部分完成。距 1,000,000 条仍缺 **317,487 条真实新片段**，且活动完整性视图物理上限仅 802,956 条 ⇒ 必须补新语料并逐篇完成许可/正文解析。

R2 Hit@5 与置信区间未测、真实专家 qrels 0；R3 正式蒸馏 0、接地率未测；R4 正式题 0、农药剂量题 0。逐行可问责语义审查、真实领域专家、语义重复召回、误删/漏检率、农业事实准确率、语言金标全部 `not_measured`；48GB 单卡、正式任务书、付费/外发授权仍缺。

**因此不宣布数据部分完成。**

## 下一步（独立可继续）

1. 按 30,950 个隔离原件的许可/用途分类逐篇核验并解析正文，优先 ILRI / GOV.UK / AGRIS；每篇留许可证据、来源台账与父跨度，再纳入新 cohort 重跑 integrity view 与资格层。
2. 补足 ≥317,487 条真实片段后重跑全量资格与 1,000,000 目标核对；仍须补逐行语义审查证据或经正式批准的替代口径。
3. R2 真实专家 qrels 与检索指标、R4 农药剂量双人复核与裁决、R3 调用前工程与授权，均保持隔离不伪造。
