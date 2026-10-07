# 数据卡与方法：首批 20,000 条清洗（run_id: fb-20261007-a02be4f）

## 复现

```bash
# 运行时：Anaconda python（pyarrow 读 Parquet）；AGRIS 计数为流式，不整读大文件
G:/Languages/Anaconda/Anaconda/python.exe scripts/process_first_batch.py \
  --config configs/data-first-batch.json --stage inventory --run-id fb-20261007-a02be4f
# 同 --run-id 依次：sample → process（先 --limit 500 校准，后全量）→ report
```

- 规范：`prompts/FIRST_BATCH_DATA_PROCESSING.zh-CN.md`；配置：`configs/data-first-batch.json`（seed=42）
- 代码：`scripts/process_first_batch.py` + `scripts/fb_lib.py`（提交 a02be4f 及后续 fix）
- 产物目录：`data/quarantine/first-batch/fb-20261007-a02be4f/`（Git 外：normalized_records 内容在 process_ledger.jsonl、chunks.jsonl 按需生成、summary.json、run_manifest.json、COMPLETED）
- 断点恢复：process_state.json 记录已处理 record_id；--resume 续跑不重复计数

## 抽样设计（先抽样后过滤）

| 来源 | 总体 N | 抽样 n | 方法 |
|---|---:|---:|---|
| AGRIS ODS | 4,349,040（1,242 提供方文件流式计数） | 10,000 | 按文件（≈提供机构）比例分配、min 1/文件，文件内 sha256(seed\|record_id) 排序取前 k |
| Mxode | 927,864 行 | 8,000 | random.Random(42).sample(row_index)；显式 prompt/response/id 列 |
| 网页唯一快照 | 8,203（内容哈希去重后） | 1,500 | 按主机（43 个）比例分配，min 1/主机 |
| 基准 QA 池 | 24,325 | 500 | 数据集×题型分层，仅开发/补充评测用途 |

覆盖说明：AGRIS 1,242 个文件全部覆盖（每文件 ≥1 条）；各层概率写入 sample_manifest.json。

## 解析修复（相对旧知识库的关键差异）

1. **Mxode 列错位修复**：旧 KB 按"问=id、答=prompt"错误映射（"问：C11hIc2kIVmq"类乱码即此事故），本次显式 question=prompt、answer=response、upstream_id=id，从原始 Parquet 恢复真实回答。
2. **AGRIS 命名空间 XML 解析**：ElementTree iterparse，保留 xml:id、多语种 title/description、语言属性、标识符、日期；长摘要不截断；纯题录（无摘要）单独标记 title_only 用于发现，不计入咨询证据。
3. **占位符判定收紧**：仅"≥10 字符且大小写+数字混合"的随机串判乱码（修复了把 Contribution/Assessment/Covid-19/MOR-Y13-046 误杀的两版旧正则）。
4. **HTML**：复用仓库 extract_blocks（去导航/页脚），fetched_at/source_url 必填修复。
5. **多选题**：答案"A+B"按字母逐个映射选项全文，不造错误负例。

## 数据卡（字段与含义）

- process_ledger.jsonl 每行：record_id（fb-<sha16>，稳定）、source、upstream_locator、status（content_candidate/needs_review/rejected_content，互斥）、reason_code+reasons、flags（structure_valid/readable_complete/is_agri/qa_pair_valid/has_evidence_trace/needs_expert_review/title_only）、language、normalized_text（原文另存 raw_text）、chunks[]（chunk_id=fbchk-<sha16(record_id|char_range|chunker_version)>）
- 用途判断 purpose_eligibility.jsonl：逐条 formal_index/train/distill/download/redistribute/external_teacher + blocked_axis（quality/rights/evidence）

## 权利口径（未自动放行正式用途的说明）

- AGRIS ODS：文件自声明 CC-BY-4.0（已核验）→ 台账现开 download/distill；index/train/redistribute 仍 unknown，待治理签认后才能放行（本批 formal_train/index=0 的原因）
- Mxode：卡片 CC-BY-SA-4.0 但抓取来源未说明 → 全部 unknown
- 网页快照：无明确许可 → unknown
- 基准 QA：按配置仅开发/补充评测，禁止进训练与检索索引
- 本地审计不授予权利；formal 放行需按 sources.gate 流程完成人工审核

## 边界（诚实声明）

- 自动规则只判结构/可读性/域内信号；**事实准确率与接地率：not_measured**
- needs_review（3,242 条）含 title_only 2,586、too_short 525、非中英语言 120 —— 待专家/领域复核，复核包见 review_packet 说明
- 首批内去重（exact 104 + 近重复簇 235）不代表全量全局去重率
- 本报告不宣称课题级验收；百万片段的正式计数须待权利放行与专家审核后按 chunk 精确点数
