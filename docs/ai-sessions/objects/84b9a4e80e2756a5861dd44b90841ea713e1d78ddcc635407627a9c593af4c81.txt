# 2026年10月5–6日 检索评测闭环与来源授权门禁

时间基准：Asia/Shanghai。工作自 2026-10-05 晚开始，跨过午夜，实际收尾于 2026-10-06 凌晨，故标题记为跨日。范围：本聊天中可见用户消息的原文，以及AI工作、来源和执行结果的整理；不是客户端完整消息/工具日志导出，不含隐藏推理、系统提示、凭据或其他聊天。用户尚未提供正式客户端导出。

## 可见用户请求

用户本轮第一条消息为完整总提示词的粘贴（内容与仓库内 `prompts/MASTER_PROMPT.zh-CN.md` 一致，已在库中，此处不重复），其中包含"请实际完成当前阶段可执行的研究与工程任务，不只列技术名词；同时如实说明尚未完成的部分"。

随后AI通过选项提问确认本轮范围，用户选择：

> 本轮增量："A + C 都做"
> 向量检索处理："下载 BGE-M3 做真实 dense 基线"

AI随后执行本机可行性探测（磁盘、Python 环境、网络可达性），该次探测中的两条只读命令被用户拒绝；用户随后原文：

> 继续完成

AI据此停止探测，直接进入实现。

## 澄清与解释

- 用户选择"下载 BGE-M3"时，AI尚未完成网络可达性验证。探测随后显示 `huggingface.co` 在本机**不可达**（20 秒连接超时）。AI未擅自改用未经审核的第三方镜像，也未把该选择静默降级为"不下载"，而是实现了完整的获取与锁定工具链，并如实记录权重未下载。
- 用户拒绝了 modelscope / hf-mirror 可达性探测与包清单命令。AI未重试同类探测，也未使用任何镜像。
- 用户选择的 A+C 中，C 为数据来源治理工具；A 为检索与评测闭环。

## 关键决策

| 决策 | 依据 | 落点 |
|---|---|---|
| 核心运行时保持零第三方依赖 | 项目规则"当前基础工具零运行依赖"；本轮无法核验任何分词库/BM25库的版本与许可 | 全部新增模块仅用标准库 |
| 中文分词自研 `cjk-bigram-v1`（汉字一元组+相邻二元组，ASCII 小写词串） | 调研报告未记录任何分词方案；未核验分词库不得引入 | `docs/adr/0002`、`src/raed_agritrust/text.py` |
| BM25 与 RRF 按公开算法定义自行实现，不复制上游代码 | 调研未核验任何 BM25/RRF 实现库；算法出自论文而非代码 | `docs/compliance/dependencies.csv` 新增登记行 |
| 评测协议冻结为 `retrieval-eval-v1`，口径变更须新建版本 | 总提示词要求"在调参前制定并冻结协议" | `docs/protocols/retrieval-evaluation-protocol.md` |
| 不可答查询不计入 Hit@k 分母，单独统计 | 课题要求"对无可用证据问题另评拒答，不混入分母" | 协议第 2 节、`evaluation.py` |
| 合成夹具禁止标记为 `experiment` | 防止冒烟数字被当作研究结果 | 协议第 3 节，有测试守护 |
| dense 只实现代码路径，不声称有结果 | 权重 revision 未锁定、HF 不可达、无已审核镜像 | `docs/adr/0003` |
| ML 栈依赖惰性导入，不进入核心运行时 | 保持离线可复现与 CI 轻量 | `embedding.py`，有子进程测试守护 |

## 本机环境事实（实测）

| 探测 | 观测结果 |
|---|---|
| `df -h` | C: 163G 已用 163G，**仅剩 371MB**；G:（项目盘）剩 493G |
| `python --version` | 3.13.9（Anaconda） |
| `python -m pip --version` | pip 25.3 |
| `python -c "import torch"` | 2.13.0+cpu 已安装（未使用） |
| `curl https://huggingface.co/BAAI/bge-m3` | **连接 20 秒超时，不可达** |

C: 盘接近写满这一点影响后续任何 venv 或模型缓存的落盘位置，已记入 ADR-0003 与本记录。

## 交付内容

新增源码（全部零第三方运行依赖）：

- `src/raed_agritrust/text.py`：`CjkBigramTokenizer`，NFKC 规范化，`tokenizer_id` 写入每份报告
- `src/raed_agritrust/metrics.py`：`hit_at_k` / `recall_at_k` / `precision_at_k` / `mrr_at_k` / `ndcg_at_k` / `mean` / `bootstrap_mean_ci` / `paired_bootstrap_delta`
- `src/raed_agritrust/retrieval.py`：`BM25Index`、`BM25Retriever`、`VectorIndex`、`DenseRetriever`、`rrf_fuse`、`HybridRetriever`
- `src/raed_agritrust/evaluation.py`：数据集加载、防泄漏闸门、指标聚合与报告
- `src/raed_agritrust/sources.py`：来源授权逐用途校验与 `gate()` 门禁
- `src/raed_agritrust/embedding.py`：`Embedder` 协议、`HashingEmbedder`、`BgeM3Embedder`（惰性导入）、`cosine_similarity`
- `src/raed_agritrust/cli.py`：新增 `retrieval-eval` 与 `sources-check` 子命令

新增脚本、配置与数据：

- `scripts/fetch_model.py`：唯一允许下载权重的组件，强制 40 位 hex revision、拒绝树内未忽略路径、无镜像回退
- `configs/retrieval-baseline.json`（可运行）、`configs/models/bge-m3.lock.json`（`revision: null`，`NOT_LOCKED`）
- `data/fixtures/`：49 片段 / 8 虚构文档 / 20 查询 / 20 判断行，`manifest.json` 标 `synthetic: true`

新增文档：`docs/protocols/retrieval-evaluation-protocol.md`、`docs/adr/0002`、`docs/adr/0003`、`docs/compliance/model-fetch.md`；更新 `README.md`、`docs/architecture.md`、`docs/compliance/dependencies.csv`。

## 实际执行与验证

| 操作 | 结果 |
|---|---|
| `PYTHONPATH=src python -m unittest discover -s tests -v` | 起始 8 项 → 最终 148 项全部通过 |
| `python -m raed_agritrust.cli verify-all --root .` | 2 个 session、17 份快照全部通过 |
| `python -m compileall src scripts tests` | 通过 |
| 行尾字节检查（Python 逐字节计数） | 工作树与 Git 索引中 CR 计数均为 0，全部 LF |
| `git diff --cached --check` | 无空白错误 |
| 夹具加载校验 | 49 片段/8 文档/16 可答/4 不可答；全部被判片段均属 test split |
| 真实名称扫描 | 夹具中真实作物名、农药名、标准号、地区名命中数均为 0 |
| 不可答查询编号核对 | 确为 q017–q020，与夹具 README 声明一致 |

端到端评测运行（**harness_validation，非研究结果**）：

```powershell
python -m raed_agritrust.cli retrieval-eval --corpus data/fixtures/retrieval-corpus.jsonl `
  --queries data/fixtures/retrieval-queries.jsonl --qrels data/fixtures/retrieval-qrels.jsonl `
  --manifest data/fixtures/manifest.json --config configs/retrieval-baseline.json `
  --retrievers bm25,hybrid --out .cache/retrieval-report.json
```

观测输出：`bm25` hit@5=1.0000、recall@5=1.0000、ndcg@5=0.9705、mrr@5=0.9688；`hybrid-bm25-rrf` hit@5=1.0000、ndcg@5=0.9036。16 条可答查询全部命中；**4 条不可答查询全部仍返回了候选片段**（`returned_any=4/4`）。

这些数字只证明代码路径连通，不构成任何课题指标。其中两点对后续有实际参考价值：(1) 夹具语料过小且主题高度重叠，纯词法基线轻易满分，因此夹具无法区分检索器优劣；(2) 纯词法检索无法判断可答性，无证据问题仍会返回候选——这正是协议要求单独统计不可答查询的原因。

第三次修复后运行已按 `experiments/run.example.json` 的结构落成正式运行清单 `experiments/2026-10-05-retrieval-harness-validation.json`，附完整报告 `experiments/2026-10-05-retrieval-harness-validation.report.json`，`git_sha` 记录为运行所在提交。本次运行成本为 0 元，未调用任何外部 API 或模型。

## 实现过程中的发现

- `sources.py` 的 `gate()` 中 `personal_data_restricted` 分支在当前校验顺序下不可达：`contains_personal_data` 为真且 `retention_rule` 为空时，`validate_record` 会先报 `personal_data_without_retention`，`gate` 随即以该错误拒绝。由并行实现代理独立发现并如实上报。策略结果不受影响（两种路径都拒绝），但该分支是防御性代码而非可触发的独立闸门。
- 本轮并行实现使用三个代理分别编写 `sources.py`、`data/fixtures/`、`embedding.py`+获取工具。其中两个代理在产物落盘后长时间未返回最终报告，工作流被主动停止；其产物由 AI 直接逐文件审查、并在完整测试套件与端到端运行中验证，未依赖代理自述。
- 对抗性验证工作流的完整结果（含未完成部分与其补救）见下节"对抗性验证结果"。

## 对抗性验证结果

本轮安排了五个独立审查视角的对抗性验证工作流：指标数学、评测防泄漏闸门、检索算法、来源授权门禁、文档诚实性。

**必须先说明工作流的实际完成度**：五个视角中只有两个（指标数学、来源授权门禁）真正执行完毕；其余三个（防泄漏闸门、检索算法、文档诚实性）以及全部复核代理都因 API 配额限制（HTTP 429）失败，未能运行。因此工作流返回的 `confirmed` 列表为空——**这是复核代理未运行造成的，不代表没有问题**。若只看该字段会得出"验证通过"的错误结论，本节按实际发现记录。

两个完成的视角报告了 4 个发现。AI 对每一条都手动复现验证，**四条全部属实**，并已全部修复：

| # | 发现 | 复现结果 | 修复 |
|---|---|---|---|
| 1 | `tests/test_metrics.py` 中手算的 nDCG 常量末位错误 | 精确值为 `0.7967075809905066`，原常量 `0.7967075809641131` 偏差 2.6e-11，靠 `places=10` 的容差才通过 | 改为精确断言 `assertEqual`，`places` 提到 12 |
| 2 | `recall_at_k`/`precision_at_k`/`ndcg_at_k` 用列表语义而非协议规定的集合语义 | `["a","a","b"]` 对相关集 `{a,b}` 算出 **recall=1.5**；`["a","a"]` 算出 **nDCG=1.63**，均超过自然上界 | 指标层按首次出现去重；评测层对返回重复 id 的检索器直接抛 `EvaluationError` |
| 3 | `contains_personal_data` 缺失/为 null/0/`""`/`"false"` 时被当作"不含个人信息"，整段个人信息联锁被跳过 | 缺该字段的记录校验零错误，`gate(record,"train")` 直接放行 | 字段改为强制显式布尔，非布尔一律 `missing_personal_data_flag` 错误并拒绝放行 |
| 4 | 被拒绝的来源仅改 `status` 字段即可复活，无任何提示，与模块文档"不会静默恢复可用"矛盾 | `rejected` 记录改 `status=approved` 后校验零错误零警告，`gate` 放行 | 新增 `stale_rejection_reason` 警告 |

三个未运行的视角由 AI 自行补做，其中**防泄漏闸门探测又发现 1 个真实缺口**：

- 对 13 种绕过手法逐一构造数据集实测：12 种被硬性阻断（train/dev 片段被判定、非 test 查询、不可答查询带判定、可答查询缺判定、重复 chunk_id、跨 split 文档、qrels 指向未知片段/查询、重复 query_id、检索器返回重复候选）。
- **第 13 种（A7）成功绕过**：语料清单若完全不写 `synthetic` 键，默认按"真实语料"处理，合成夹具可被标为 `experiment` 产出报告。这与来源门禁"缺失不等于同意"的原则相悖。已修复：清单必须显式声明布尔 `synthetic`；标记 `experiment` 必须随附清单并声明 `synthetic=false`，否则拒绝。`harness_validation` 路径不受影响，仍可在无清单时运行。

检索算法视角补做结果全部通过：BM25 在 `df==N`（词项出现在全部文档）时 idf 仍严格为正；空语料、零长度文档、单文档、纯未知词查询均无 NaN 或异常；多次调用无共享状态漂移；RRF 与手算值在 1e-15 内一致；分词器 40000 次随机 Unicode 模糊测试零空词元。同时补写了 `VectorIndex` 过滤非正相似度这一行为的文档说明。

文档诚实性视角未单独运行，但已由 AI 覆盖其核心检查项：夹具中真实作物名/农药名/标准号/地区名命中数为 0；README 中两条 CLI 命令实际可执行（其中 `sources-check` 初次运行为 6 个错误，原因是示例台账使用旧的四键 `rights` 结构，已修正为与实现一致的六用途结构并同步 `data/README.md`）；所有配置中模型 revision 均为 `null`，无伪造哈希；无任何文档声称存在 dense 结果或训练结果。

验证后的最终状态：**148 项测试全部通过**。

## 未完成与限制

- **没有真实农业语料**，没有采集、没有解析试点、没有数据卡。
- **没有训练**，没有学生模型、没有教师调用、没有蒸馏样本。
- **没有任何课题指标结果**：Hit@5、接地率、幻觉指标、农药安全指标均未产生。
- **没有下载 BGE-M3 权重**，没有真实 dense 检索结果，没有显存/延迟/吞吐实测。48GB 验收要求未在任何真实硬件上验证。
- 来源授权台账只有 schema 与门禁实现，`data/manifests/sources.example.json` 仍是结构示例，未登记任何真实来源。
- 评测协议 v1 只覆盖检索阶段；答案级指标、接地率、农药安全均未纳入。
- 未在 Linux/WSL2 容器验证；全部测试在 Windows + Python 3.13.9 本机完成。
- 未核实远程 CI 运行结果；本记录不把本地测试通过表述为远程 CI 成功。

## 待确认项（需课题负责人）

1. R7"幻觉检出率降低"的验收含义（见 ADR-0001），仍未确认。
2. 合法同规模农业对照模型是否存在且可用，仍未确认。
3. `sources.py` 当前策略允许"含个人信息但已填 retention_rule"的记录用于 `train`/`redistribute`/`external_teacher`。是否需要把 `external_teacher` 改为对任何个人信息一律拒绝，属政策选择，需负责人确认。
4. 首期作物与地区仍未指定；本轮的词法基线与协议对作物无关，不构成对作物选择的预设。

## 复现入口

从具备权限的 SSH 账户克隆指定仓库，读取 README 与总提示词。在根目录设置 `PYTHONPATH=src` 后运行：

```powershell
python -m unittest discover -s tests -v
python -m raed_agritrust.cli verify-all --root .
python -m raed_agritrust.cli retrieval-eval --corpus data/fixtures/retrieval-corpus.jsonl `
  --queries data/fixtures/retrieval-queries.jsonl --qrels data/fixtures/retrieval-qrels.jsonl `
  --manifest data/fixtures/manifest.json --config configs/retrieval-baseline.json
python -m raed_agritrust.cli sources-check --ledger data/manifests/sources.example.json
```

夹具运行会打印 `harness_validation` 提示；`--scope experiment` 在合成夹具上会以非零码失败，这是设计行为。
