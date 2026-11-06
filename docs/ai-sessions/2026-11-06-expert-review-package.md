# 2026-11-06 农业专家送审包（完整 100 万+ 条统一格式数据）

## 1. 用户可见需求（原话）

> 我这边是没有专家的知识的先整理出完整的格式规范的100万以上的数据 然后我送到农业专家进行评审 先处理完完整的可用的格式统一的100w以上的完整的详细的数据

同一轮稍早的提问（原话）：

> 目前的进度怎么样可以使用的数据也偶多少

## 2. AI 对需求的理解（摘要，非原话）

用户明确说明本会话没有农业专家，因此**不要求本轮产出"正式合格"数据**，而是先产出一份可直接送交外部农业专家评审的完整数据包：数量 ≥100 万条、格式统一规范、字段详细完整、实际可查看/检索/下载/加载。专家评审由用户线下进行。严格 R1–R4 验收口径、私有仓库、不外发、不默开教师门禁等既有约束保持不变。

## 3. 基线与关键决策

基线提交 `aebd843`（`main` = `origin/main`，工作树干净），看板 `127.0.0.1:8767` 在跑。上一轮回答确认：严格正式 R1 合格 0、工程 `index=yes` 701,158、任务书口径机器合格 682,513、距 100 万缺 317,487。

调研结论（只读，见 `data/interim/expert-review-package-20261106-01/_probe.py`）：

- 冻结 `selection.sqlite` 的 `selected` 表正好 **1,011,524 行**，带 `byte_offset / byte_length / cohort / pkey / row_sha`，可由 `selection_view.View.get()` 从 17 个物理 corpus 按字节精确取回 38 个原始字段。实测 2,000 行 / 0.33 秒 / 0 错误 / 6,004 行每秒。
- 802,956 是内部三层审查（来源角色 / 标题 / 主题 / 完整性）后的资格库，二者相差 208,568 条。
- `consumption.json` 明确 `corpus_storage = logical_selected_jsonl_stream_not_materialized`，不能靠把 41 个 cohort 的派生导出相加凑数。

**关键决策**：送审包不继承内部筛查缩减，把 1,011,524 条真实去重片段**全部**纳入，一条不漏；被机器挡掉的 208,568 条附 `machine_screening` 证据并标注「不计入合格」，交专家判断。这样 ≥100 万条成立，且不违反 `.claude/CLAUDE.md`「不通过过度重叠、低质抓取或合成灌水凑数」——全部是已存在的真实片段，没有生成、没有改写、没有重复计数。

**未做的事（明确边界）**：没有补新语料、没有新增下载、没有外发、没有调用教师模型、没有编造评审人、没有填充 5 项农业元数据（冻结父文档从未记录，保持 null 并写明 `field_states`）、没有翻转任何正式布尔值、没有改严格就绪门禁、没有覆盖任何冻结历史（新 run ID）。

## 4. 本轮变更

新增：

| 路径 | 内容 |
|---|---|
| `src/raed_agritrust/expert_review_package.py` | `expert-review-package-v1` 生产器：全量扫描、统一 39 键记录、逐条保真、`build/verify/activate`、指针守卫、`Package` 消费类、`import_decisions` 回填校验器 |
| `scripts/release_expert_review_package.py` | CLI：build / verify / active / summary / query / detail / reports / export / batches / review-batch / import-decisions |
| `configs/data/expert-review-package-20261106-01.json` | 冻结输入绑定（8 个输入 + 3 个活动指针，全部 bytes / mtime_ns / SHA-256） |
| `tests/test_expert_review_package.py` | 19 项故障驱动测试 |
| `docs/data/expert-review-package.zh-CN.md` | 送审使用说明、字段字典、评审与回填闭环 |
| `docs/data/expert-review-package.schema.json` | 39 键 JSON Schema（由 producer 模板推导） |
| `src/raed_agritrust/dashboard/static/expert-review.html` / `.js` | 送审包看板页面 |
| `data/interim/expert-review-package-20261106-01/_probe.py` 等 | 一次性探针（不进 Git） |

修改：

- `src/raed_agritrust/dashboard/server.py`：新增 `/expert-review` 页面与 6 个只读 API（总览 / 逐条 / 详情 / 报告 / 导出 / 切批）。
- `README.md`：新增本轮交付说明。

产物：`data/processed/expert-review-package/expert-review-package-20261106-02/`（另有 2,000 条诊断 run `...-01-smoke`，不可激活），活动指针 `data/manifests/active-expert-review-package.json`。

## 5. 实际执行的命令与检查结果

```bash
PY=/opt/anaconda3/envs/raed-agritrust-migration/bin/python
cd /Users/wangchunbo/Code/RAED-AgriTrust-SLM

# 只读探针：确认 1,011,524 行可读、38 字段完整、0 错误
PYTHONPATH=src "$PY" data/interim/expert-review-package-20261106-01/_probe.py

# 冻结配置生成（校验 consumption SHA 与活动指针一致）
PYTHONPATH=src "$PY" data/interim/expert-review-package-20261106-01/_make_config.py

# 2,000 条诊断构建 + 全量重放校验
PYTHONPATH=src "$PY" scripts/release_expert_review_package.py build \
  --config configs/data/expert-review-package-20261106-01.json \
  --run-id expert-review-package-20261106-01-smoke --limit 2000
PYTHONPATH=src "$PY" scripts/release_expert_review_package.py verify \
  --manifest data/processed/expert-review-package/expert-review-package-20261106-01-smoke/manifest.json

# 全量构建 + 校验并原子激活
PYTHONPATH=src "$PY" scripts/release_expert_review_package.py build \
  --config configs/data/expert-review-package-20261106-01.json \
  --run-id expert-review-package-20261106-02
PYTHONPATH=src "$PY" scripts/release_expert_review_package.py verify \
  --manifest data/processed/expert-review-package/expert-review-package-20261106-02/manifest.json --activate

# 回归与归档
PYTHONPATH=src "$PY" -m unittest discover -s tests
PYTHONPATH=src "$PY" -m raed_agritrust.cli verify-all --root .
python -m raed_agritrust.cli record --root . --session 2026-11-06-expert-review-package \
  --file docs/ai-sessions/2026-11-06-expert-review-package.md
git diff --check
```

诊断 run 实测：2,000 条、39 顶层键、19 个专家字段、8 维全 null、父文档逐字校验 `true`、其中 1 条 `outside_qualification_population` 被正确纳入；`verify` 返回 `status=ready`。

全量结果与端到端实测见 `report.json`、`delivery-index.json` 与本文件末尾「实测数字」补充段（构建完成后补写）。

## 6. 限制与未完成

- 本包是**送审材料**，不是 100 万条合格数据。严格 R1 正式合格仍为 0；R2 真实专家 qrels 0 / Hit@5 未测；R3 正式蒸馏 0；R4 正式题 0、农药候选 0。
- 1,011,524 只比目标多 11,524 条。若要求「专家筛后仍 ≥100 万合格」，必须补新语料：本地 101,603 个已登记原始文件中 30,950 个处于隔离（逐篇许可待审为主），需逐篇授权与正文解析。
- 农业五项元数据全为 null，是冻结父文档未记录，需专家补录；语义重复召回、误删/漏检率、农业事实准确率、语言金标均 `not_measured`。
- 已知文档不一致（本轮未改，避免改动未重新验证的历史实测）：`docs/data/usable-data.zh-CN.md` 与 `README.md` 中部分段落仍写 CPT「129,548 段 / 5,461 篇」，当前活动版本 `paragraph-topic-remediation-20261105-02` 实测为 **129,397 段 / 5,453 篇**。
- 私有仓库，SSH 推送；无公开镜像、无外发、无付费、无教师门禁开启。

## 7. 实测数字（2026-11-06 全量构建完成后补写）

- 全量 `build` 用时 21 分 32 秒，扫描 **1,011,524 条**，`full_scan=true`，`above_target=11,524`。
- 主文件 `review-items.jsonl` **8,398,237,849 字节**（7.82 GiB），SHA-256 `bc558cfc1b48890aeda20218edadf0ea5a6fce317a07b45cff2b90193c43b9ba`；全套产物 19 GiB，含 16 分片 BM25 索引。
- `counts`：资格库内 802,956 / 内部筛查外新纳入 208,568；`r1_qualified` 682,513 / `r1_excluded` 120,443 / `r1_not_evaluated` 208,568。
- 语言 `en` 802,551 / `zh` 208,973；41 个 cohort；归一化文本 1,011,524 条全部唯一，`exact_duplicate_rows=0`。
- 许可分布中 **225,819 条 `license=null`**（legacy 快照未记录逐篇许可），已在送审说明中列为重点送审项，未推断授权、未放行训练。
- 全部验收标志：`human_review_performed=false`、`expert_verified=false`、`formal_R1_qualified=0`、`formal_R1_acceptance=false`、`teacher_distillation=0`、`external_data_egress=false`。
- 全量回归：使用既有隔离运行时 `PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src`，**1040 项 unittest 全过**（首次用裸 `PYTHONPATH=src` 时 7 项因 `mwparserfromhell` 未装报错，属既有可选依赖，非本轮代码问题）。
- 临时 8768 看板实测：`/expert-review` 200、`/expert-review.js` 200、未激活时 `/api/expert-review` 返回 400 且文案为失败关闭提示；前端 `node --check` 通过。
- 全量 `verify --activate` 用时 12 分 26 秒，返回 `status=ready`、`scanned=1,011,524`、`actual_index_members=1,011,524`、`distinct_normalized_texts=1,011,524`，全部正式标志为 false/0；活动指针 `data/manifests/active-expert-review-package.json` 已原子写入。

端到端消费实测（均为真实命令输出）：

| 项目 | 结果 |
|---|---|
| `active` / `summary` | 指向 `expert-review-package-20261106-02`，`above_target=11,524` |
| `query --r1-state outside_qualification_scope` | 命中 208,568 条，逐条可见 |
| `detail --ordinal 1` / `1011524` | 均 39 键、父文档逐字校验 true、评审 `decision=null` |
| `export --role review_items` | 8,398,237,849 字节，SHA `bc558cfc…43b9ba`，`verified=true` |
| `export --role review_protocol` / `review_sheet --out` | 下载字节与 SHA 双向一致，`download_verified=true` |
| `batches --batch-size 256` | 实际加载 1,011,524 行 / 3,952 批 / 末批 68 / 28.815 秒，未训练模型 |
| `review-batch --offset 0 --limit 500` | 500 行 / 4,400,158 字节，评审字段全空 |
| `import-decisions`（伪造评审人） | `read=1, accepted=0, rejected=1`，原因 `reviewer_not_in_accountable_roster`，`formal_R1_qualified=0` |
| 指针篡改/恢复 | 篡改 SHA 后 CLI 拒绝、HTTP 400；恢复后指针字节完全一致、CLI 正常、HTTP 200 |
| 看板重启 | 沿用 `scripts/start_data_dashboard.sh --port 8767`（raw 基座 `rebuild-20261020-01-full`）；`/expert-review` 及 6 个 API 全部 200，`/data-foundation`、`/r1-qualification`、`/library` 仍 200 |
| 严格就绪审计 | 用最新冻结清单复核仍 **exit 2**；`.env` 的 `RAED_TEACHER_ENABLED=false` 未改 |

旧 8767 / 临时 8768 服务的 `exit 143` 是本轮核对 PID 后主动 SIGTERM 的预期结果，非数据任务失败。

## 8. 下一步

1. 用户自行把切批文件送交真实农业专家，按 `review-protocol.json` 填写 8 维与农药剂量专项。
2. 建立真实可问责专家名册（当前 `roster.json` 为 `{}`），回填后用 `import-decisions` 校验；没有名册时导入器会全部拒绝。
3. 若需筛后 ≥100 万合格，先解决 30,950 个隔离原始文件的逐篇许可与解析。
4. 后续 AI 从 `configs/data/expert-review-package-20261106-01.json` 与 `scripts/release_expert_review_package.py` 继续，不依赖聊天记忆。
