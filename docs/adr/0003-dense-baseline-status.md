# ADR 0003 向量检索基线的落地状态

日期：2026-10-05。状态：已采用。

## 背景

调研报告确定的基线顺序是 dense → BM25 → RRF 融合 → 融合+重排，并明确"首版只启用 dense，不能把 learned sparse 当 BM25"。本轮已实现词法侧（BM25、RRF）并跑通评测闭环，但 dense 侧面临三个未解决的前提：

1. BGE-M3 的权重 revision 尚未锁定。项目规则禁止把 `latest` 或 tag 作为复现依据。
2. 开发机在 2026-10-05 观测到 `huggingface.co` 不可达（20 秒连接超时）。
3. 没有任何第三方镜像经过本项目审核。数据合规报告已明确"避免来源不明的中转站"。

因此本轮**没有下载任何权重**，也没有产生任何真实 dense 检索结果。

## 决定

**实现 dense 的代码路径，但不声称已有 dense 结果。**

具体做法：

- `src/raed_agritrust/retrieval.py` 提供 `VectorIndex`（精确最近邻）与 `DenseRetriever`（把 embedder 适配成检索器）。`VectorIndex` 只接受调用方传入的向量，本身不加载任何模型。
- `src/raed_agritrust/embedding.py` 提供 `Embedder` 协议、`HashingEmbedder`（零依赖确定性替身，仅用于打通代码路径）与 `BgeM3Embedder`（适配器）。
- `BgeM3Embedder` 的 ML 栈依赖（FlagEmbedding / PyTorch）**在 `__init__` 内惰性导入**，因此 `import raed_agritrust.embedding` 不会把 torch 拉进核心运行时。这一条有子进程测试守护。
- `scripts/fetch_model.py` 是仓库中**唯一**允许下载权重的组件：强制 40 位十六进制 revision，拒绝 `main`/`latest`/tag，拒绝写入未被 `.gitignore` 覆盖的树内路径，不使用任何镜像回退，不认证、不上传。
- `configs/models/bge-m3.lock.json` 中 `revision`、`local_path`、`manifest_sha256` 保持 `null`，`revision_status` 为 `NOT_LOCKED`，`downloaded` 为 `false`。`null` 表示尚未完成，不是可用配置。
- `HashingEmbedder` 的 `embedder_id` 固定为 `hashing-embedder-v1-not-a-semantic-model`，`BgeM3Embedder` 在 revision 未锁定时使用 `bge-m3@revision-not-locked`。**标识符本身就携带"这不是语义模型 / 未锁定"的信息**，避免报告里出现一个看起来像真实 dense 结果的数字。

## 理由

1. **诚实性**：把替身向量的相似度当作 dense 基线，或把未锁定的权重当作可复现配置，都会污染后续所有对照实验。
2. **合规**：模型卡许可（MIT）与加载器代码许可（MIT）是不同对象，需要分别核验并在 fetch 时记录许可文件哈希。未核验来源的镜像不满足这一要求。
3. **零依赖边界**：核心工具保持零运行依赖对离线复现与 CI 有价值；ML 栈按 `docs/architecture.md` 的规定在 Linux/WSL2 容器中独立验证，不因本轮需要而放宽。
4. **先冻结口径**：dense 接入时只需替换 embedder，评测协议、防泄漏闸门与指标实现都已冻结，不会因为换检索器而改变口径。

## 已知缺口（不得含糊表述）

- **没有任何真实 dense 检索指标**。`retrieval-eval` 目前只跑词法检索器（`bm25`、`bm25-bigram`、`hybrid`）。
- `hybrid` 当前融合的是两个词法变体（一元组 BM25 与仅二元组 BM25），**不是 dense+sparse 混合**。报告中的 `retriever_id` 写作 `hybrid-bm25-rrf`，命名上不冒充 dense 混合。
- BGE-M3 的实际显存占用、CPU 延迟、吞吐与批大小行为均未实测。48GB 单卡验收要求必须来自真实硬件测量，不能用本 ADR 或任何参数估算替代。
- `VectorIndex` 是精确全量扫描，只适用于试点规模。百万片段的索引选型与压测尚未进行。

## 解除条件

按顺序满足后才可把 dense 结果写入报告：

1. 选定并锁定 BGE-M3 的 40 位 revision，核验模型卡与加载器许可原文。
2. 在批准的环境（优先 Linux/WSL2 容器）用 `scripts/fetch_model.py` 下载到受控外部目录，记录 `MANIFEST.sha256` 与许可文件哈希。
3. 回写 `configs/models/bge-m3.lock.json` 并在 `docs/compliance/dependencies.csv` 登记。
4. 在同一冻结测试集上跑 dense 与 hybrid，报告与词法基线的配对差值区间。
