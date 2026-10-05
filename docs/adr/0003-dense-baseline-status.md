# ADR 0003 向量检索基线的落地状态

日期：2026-10-05。**2026-10-06 更新**：dense 路径已通过 provider 路线首次跑通，本文相应修订；权重自托管路线仍保留为后续选项。

## 背景

调研报告确定的基线顺序是 dense → BM25 → RRF 融合 → 融合+重排，并明确"首版只启用 dense，不能把 learned sparse 当 BM25"。

2026-10-05 时 dense 侧有三个未解决前提：BGE-M3 权重 revision 未锁定；开发机 `huggingface.co` 不可达（20 秒超时）；没有任何经过审核的第三方镜像。因此当日只实现了代码路径，未产生任何真实 dense 结果。

2026-10-06 出现了新条件：国内 API 服务可直连（与 HF 形成对比），用户提供了硅基流动的访问凭据，且实测其 `/embeddings` 端点返回 `BAAI/bge-m3` 的 **1024 维**向量，与 `configs/baseline.json` 锁定的维度一致。

## 决定

**dense 基线改走 provider 路线，权重自托管路线保留但暂不执行。**

- `src/raed_agritrust/providers.py` 的 `SiliconFlowEmbedder` 经 OpenAI 兼容 `/embeddings` 端点取向量，文本在 provider 侧编码，本项目不下载权重。
- CLI 上 dense 检索必须显式 `--embedder siliconflow --allow-network`。把语料文本发给外部服务是数据外发决定，不允许靠省略参数而默认发生。
- `embedder_id` 记为 `siliconflow:BAAI/bge-m3`，会写进每份评测报告，保证结果可追溯到具体的模型与通道。
- `HashingEmbedder` 保留，仅用于测试与管道打通，其 id 明确标注 "not-a-semantic-model"。
- `configs/models/bge-m3.lock.json` 与 `scripts/fetch_model.py` **保留不删**：当未来需要本地权重（离线部署、成本、数据不出域）时，仍按原流程锁定 40 位 revision 后下载。

## 理由

1. **绕开不可达的网络**：HF 直连超时且无已审核镜像；国内 API 可直连，且维度与既有配置吻合。
2. **成本与算力**：48GB 单卡是验收约束而非已有设备；编码 49 个片段的夹具几乎零成本，本地自托管目前无硬件可跑。
3. **口径不变**：评测协议、防泄漏闸门与指标实现都已冻结，换 embedder 不改变比较基准。
4. **可追溯**：`embedder_id` + 配置哈希 + git sha 足以复现一次 dense 运行。

## 代价与风险（必须如实陈述）

- **数据外发**：文本被发送到项目控制环境之外。夹具是虚构内容无风险，但**真实农业语料一旦入库，未经权利审核与外发确认前不得送入该通道**。`SiliconFlowEmbedder` 的文档字符串已写明这一点。
- **许可与合同未审**：provider 的服务条款、数据保留期、是否用输入训练其模型，本轮均未审核。在负责人确认前，这条通道只能用于合成夹具。
- **可复现性弱于锁定权重**：provider 侧模型更新不受本项目控制。缓解手段是记录 `embedder_id` 与调用日期；若要做正式对照实验，仍应回到锁定本地权重的路线。
- **无本地推理能力**：离线、内网部署或成本敏感场景下此路线不可用。

## 当前状态

- 首次真实 dense 运行已完成：夹具集上 dense(BGE-M3) nDCG@5=0.9205，BM25=0.9705，RRF 融合=0.9850/MRR@5=1.0000。**scope 为 harness_validation，不是研究结论**——49 个片段无法区分检索器优劣。
- 权重仍未下载，`bge-m3.lock.json` 仍为 `null/NOT_LOCKED`。
- 48GB 单卡验收仍未在任何真实硬件上验证。

## 若回到自托管路线

按顺序：锁定 40 位 revision → 核验模型卡与加载器许可原文 → 在批准的 Linux/WSL2 容器用 `scripts/fetch_model.py` 下载到受控外部目录并记录 `MANIFEST.sha256` → 回写 lock 文件并在 `dependencies.csv` 登记 → 在同一冻结测试集上重跑并报告与 provider 路线的配对差值区间。
