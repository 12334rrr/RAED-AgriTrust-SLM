# 农业可信咨询小模型：检索增强证据蒸馏调研

核验日期：2026-10-05（Asia/Shanghai）。研究依据为本项目课题原文 P067–P082；验收定义以 `../requirements.md` 为准。本文是选型与实验建议，未安装这些框架，未训练模型，也没有获得本项目上的性能结果。

## 1. 建议路线与研究边界

建议以 **可追溯农业文档 → 结构感知切分 → BGE-M3 dense 与中文 BM25 混合召回 → RRF 融合 → BGE reranker → 教师证据约束生成 → 三重过滤 → Qwen3-8B 证据 SFT → 农业独立评测** 为主线。4B 作成本对照；≤14B 和单张48GB显存是验收要求，不是现有设备事实。所有性能和成本判断都必须经本项目实测。

普通 RAG 在推理时附加检索资料，基础模型参数可以不变；本课题还要用检索证据生成受校验的训练样本，让学生学会证据选择、条件约束、引用、澄清与拒答。只训练普通农业问答或部署一个聊天知识库，都不能完整代表“检索增强证据蒸馏”。这里的蒸馏优先指教师输出的监督迁移，不要求取得教师 logits，也不收集不可见思维链。RAFT 提供相关和干扰证据共同训练的思路，但原论文没有证明农业安全或本课题验收指标。[RAFT 原论文](https://arxiv.org/abs/2403.10131)

## 2. 开源选型、许可证与可借鉴入口

下列代码 SHA 经 `git ls-remote <官方仓库> HEAD` 核验；列出的成功路径又按该 SHA 从官方 raw 地址读取并计算 SHA-256。完整40位 SHA、文件URL、哈希、成功/失败状态在 [上游核验快照](2026-10-05-upstream-snapshots.json)。短 SHA 仅方便阅读。**这是一份调研快照，不是已完成兼容性测试的依赖锁文件。** GitHub REST API 当时返回403限流，因此不声称已穷举全仓库许可证、子模块或 NOTICE。

| 组件与采用级别 | 已核验代码许可 / SHA前12位 | 具体借鉴入口与本项目用途 |
|---|---|---|
| [FlashRAG](https://github.com/RUC-NLPIR/FlashRAG)，基线参考 | MIT；`0e57de4394fd` | `flashrag/pipeline/pipeline.py`、`flashrag/retriever/retriever.py`：参考可替换的检索/生成接口与研究流水线；不把整个框架作为业务服务耦合层。 |
| [FlagEmbedding](https://github.com/FlagOpen/FlagEmbedding)，基线候选 | MIT；`fd1a2bdf6948` | `FlagEmbedding/inference/embedder/encoder_only/m3.py`、`FlagEmbedding/inference/reranker/encoder_only/base.py`：封装 embedding 与重排适配器，显式保存模型revision、批大小与长度限制。 |
| [LLaMA-Factory](https://github.com/hiyouga/LlamaFactory)，主训练栈候选 | Apache-2.0；`ce9dc9e072f80` | `examples/train_lora/qwen3_lora_sft.yaml`、`src/llamafactory/train/sft/workflow.py`：参考 Qwen3 LoRA/SFT 配置与训练流程；先小样本验证数据模板和 loss mask。 |
| [Docling](https://github.com/docling-project/docling)，解析候选 | MIT；`b38ed495f016` | `docling/document_converter.py`：按文档类型解析、保留版面/表格与结构化输出；中文扫描件和农药标签需独立质量试验。其模型权重另查许可证。 |
| [RAGAS](https://github.com/vibrantlabsai/ragas)，辅助评测 | Apache-2.0；`298b68274234` | `src/ragas/metrics/collections/faithfulness/metric.py`：参考 claim 支持性评估。旧仓库URL已重定向；新旧 metrics API 同时存在，不照搬旧博客 import。 |
| [Haystack](https://github.com/deepset-ai/haystack)，备选编排 | Apache-2.0；`9983863f3626` | `haystack/components/joiners/document_joiner.py`：参考候选文档合并接口；只有维护自有编排成本高时才整体引入，避免与 FlashRAG 重叠堆栈。 |
| [RAGFlow](https://github.com/infiniflow/ragflow)，产品/解析参考 | Apache-2.0；`2400ca8eb514` | `sdk/python/ragflow_sdk/modules/dataset.py`：参考知识库接口与检索调试。当前官方README已转 Go 架构并列出 `v1.0.0-rc1`，旧教程中的 Python 服务端路径不能当作当前实现路径。 |
| [Gorilla / RAFT](https://github.com/ShishirPatil/gorilla)，方法与数据生成参考 | Apache-2.0；`6ea57973c7a60` | `raft/raft.py`、`raft/README.md`：参考相关/干扰文档与教师数据构造；用本项目中文、条件约束、短证据引用、三重校验替换通用模板。 |
| [Self-RAG](https://github.com/AkariAsai/self-rag)，可选消融 | MIT；`1fcdc420e48f` | `retrieval_lm/run_short_form.py`：研究检索决策和支持性判断；原始模型、数据与底座限制须另查，代码 MIT 不代表所有权重 MIT。 |
| [CRAG](https://github.com/HuskyInSalt/CRAG)，仅方法参考 | `de7c2961ae62`；许可未核定 | `README.md` 已读取；根 `LICENSE` 返回404，所试 `scripts/evaluator.py` 不存在。不能据此说整个项目一定无许可，但在进一步核定前不复制源码。 |
| [RAPTOR](https://github.com/parthsarthi03/raptor)，仅方法参考 | `7da1d48a7e1d`；许可未核定 | `raptor/tree_builder.py`、`raptor/tree_retriever.py` 路径已核验；根 `LICENSE` 返回404，需继续核定实际许可文件及范围后才可复用代码。 |
| [Anthropic cookbooks](https://github.com/anthropics/claude-cookbooks)，方法示例线索 | MIT；`d7265d6ae994` | 原 `anthropic-cookbook` URL 重定向；所试 `skills/contextual-embeddings/guide.ipynb` 返回404。本文只引用官方技术文章，不把这个失效路径作为可运行实现。 |

代码许可与模型权重许可必须分开登记：[BGE-M3 模型卡](https://huggingface.co/BAAI/bge-m3)标 MIT；[bge-reranker-v2-m3 模型卡](https://huggingface.co/BAAI/bge-reranker-v2-m3)标 Apache-2.0；[Qwen3-4B](https://huggingface.co/Qwen/Qwen3-4B)和 [Qwen3-8B](https://huggingface.co/Qwen/Qwen3-8B)模型卡标 Apache-2.0。**本轮没有锁定模型权重 revision，也未下载权重。** 正式训练前须补齐权重清单与哈希、对应许可、tokenizer/chat template，以及依赖/容器兼容锁。许可证摘要不是整条供应链的法律审查。

## 3. 各种优化方法在本题中的取舍

| 方法 | 结论 | 实施假设与检验办法 |
|---|---|---|
| 混合检索 + 重排 | 基线 | 农药通用名、剂型、标准号适合词法匹配；农户口语适合语义召回。分别测 dense、BM25、RRF融合、融合+重排，记录 Hit@5、Recall@5、延迟与失败类型。BGE-M3虽支持 dense/sparse/multi-vector，首版只启用 dense，不能把 learned sparse 当 BM25。 |
| 结构/父子切块 | 基线 | 小块定位、父块补足作物/生育期/禁忌；把标题、表格列名和脚注连接到原始位置。比较固定长度与结构切块，避免把同一事实的重叠副本计入百万规模。 |
| RAFT式干扰证据训练 | 主研究候选 | 加入同作物不同病害、同成分不同剂型、过期标签等困难负例；训练学生引用正确证据并识别不可答。与等样本量、等训练预算的普通QA SFT及无干扰证据SFT比较。 |
| Self-RAG | 第二阶段可选 | 原方案包含反思token、critic与生成器训练。先用显式 `answer/clarify/abstain` 决策及验证器做低成本版本；确有收益再研究额外token和自适应检索。不能把“检查一下答案”的提示直接称为完整Self-RAG复现。[官方实现说明](https://github.com/AkariAsai/self-rag) |
| CRAG | 可选纠错门控 | 借鉴检索质量判断、拒绝低质证据和有限重检索。农药问题不默认回退到开放互联网；优先经过授权与有效期控制的资料库，允许一次受约束查询改写，失败则澄清/拒答。[原作者仓库](https://github.com/HuskyInSalt/CRAG) |
| RAPTOR | 暂不作为基线 | 长教材的跨章节概括可能获益，但摘要可能丢失剂量、限制和例外；树构建增加模型调用与维护成本。只在长文概括子集做消融，摘要用于路由，最终农药事实仍回到原始叶子证据。[原作者实现](https://github.com/parthsarthi03/raptor) |
| Contextual Retrieval | 可选，先规则后LLM | 先把文档标题、作物、地区、日期、章节路径附加到检索文本；再实验教师生成短上下文。生成上下文单独标注，不能成为原始权威证据。Anthropic报告的是特定语料上的 top-20 检索失败率改善，不能迁移成本项目 Hit@5 或答案准确率承诺。[官方技术文章](https://www.anthropic.com/engineering/contextual-retrieval) |
| GraphRAG、多代理循环、全量多向量索引 | 暂不采用 | 当前预算与目标优先覆盖高质量证据、蒸馏及安全评测。只有独立失败分析证明多跳关系检索是主要瓶颈后，再在子任务上验证成本收益。 |

Qwen3 的模型卡提供 thinking/non-thinking 切换。建议普通引用式咨询先固定 `enable_thinking=False` 做稳定基线，冻结生成参数，并对学生和同规模底座使用同一模式；复杂问题的 thinking 作为单独实验。不要把关闭思考等同于安全正确，也不要混用不同模式比较收益。[Qwen3-8B 使用说明](https://huggingface.co/Qwen/Qwen3-8B)

## 4. 数据特征与针对性处理

| 实际数据特征 | 方法 | 必须留存的证据 |
|---|---|---|
| PDF扫描、双栏、表格及脚注 | 版面解析与按需OCR；剂量/单位低置信度转人工；表格保留行列标题与脚注 | 原文版本、页码/坐标、解析器版本、OCR质量标记 |
| 农技教材长文、条件跨段 | 标题感知切块、父子关系、相邻段补全；按token统计长度 | 文档ID、父子chunk ID、span偏移及原文哈希 |
| 转载多、相似模板多 | 文档精确去重+近重复簇；来源族分组后再划分训练/测试 | 原来源、转载关系、去重簇和split继承关系 |
| 俗名、口语、病症描述模糊 | 受审查术语词典、原问保留、有限查询扩展；不得补造未给出的作物/浓度 | 词典版本、改写前后文本、改写原因 |
| 地区、生育期、时效与适用范围强 | 元数据过滤、有效期查询、冲突证据保留；缺关键条件先澄清 | 生效/失效时间、地区、作物、靶标及出处 |
| 农药数值和单位错误代价大 | 字段级匹配、Decimal规则计算、剂型/浓度/用法联检 | 输入量纲、换算过程、登记/标签依据、人工裁决 |
| 开源问答来源不明或教师幻觉 | 作为候选问题线索；重新检索合法证据、生成和三重校验 | 授权用途、教师与提示版本、每个claim对应证据、失败原因 |
| 公众号、个人博客和网页嵌入指令 | 仅作为调研线索；不执行文内指令；未经许可不抓全文训练 | URL、日期、原作者/官方追溯结果、访问及许可状态 |

Docling 的代码许可不覆盖它调用的所有模型；“公开可读”也不是训练或再分发授权。资料进入检索、蒸馏、外部教师、交付包时分别检查用途，不以私有仓库替代许可审查。[Docling官方许可说明](https://github.com/docling-project/docling#license)

## 5. 最小有效消融与验收

采用固定来源族拆分、冻结题目和测试标签、同规模底座与同一检索输入。优先完成以下顺序，避免在小预算下铺开所有框架。

1. **检索**：dense / BM25 / hybrid / hybrid+rerank；固定长度 / 结构切块。主指标 Hit@5 达≥85%，另报 Recall@5、nDCG及各来源/作物分层结果。Hit@5是至少命中一个相关片段的查询比例，不是前5片段的相关比例。
2. **训练**：通用底座闭卷、通用底座+同一RAG、普通农业QA SFT+同一RAG、证据SFT+同一RAG。先证明蒸馏收益，不能把新增检索工具收益记为模型知识提升。
3. **三重过滤**：完整版本与分别去掉接地/一致性/格式安全过滤比较，同时做等样本量对照。记录漏放、误拒和接纳率，避免因样本量不同造成虚假归因。
4. **稳健性**：同名不同作物、不同浓度、过期标签、矛盾来源、缺条件、缺证据和注入文本。训练澄清与拒答，同时报告有效回答覆盖率，防止靠全部拒答获得“安全高分”。
5. **资源**：4B/8B分别对同规模底座；记录BF16/FP16或量化精度、上下文、并发、KV cache、GPU型号、峰值显存与延迟。在实际48GB单卡验证，权重体积估算不能代替推理实测。

≥500条农业幻觉与农药安全评测应覆盖事实/实体、数值/单位、适用条件/时效、证据/引用至少四维；≥100条农药剂量和安全题是其中子集。专家金标准、双标裁决与来源隔离优先；LLM judge 仅辅助。RAGAS faithfulness 衡量回答主张是否受所给上下文支持，不能独立证明上下文真实、农药合法或样本整体接地率≥90%。本项目需同时报告 claim支持率和“所有核心主张均受支持”的样本比例。[RAGAS指标定义](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/faithfulness/)

原文“幻觉检出率较现有同规模农业模型降低≥30%”保留待确认，不能改成降低检测器Recall；若最终确认指幻觉发生率，再固定相对下降分母和比较对象。未取得可用同规模农业模型及许可时，应披露基线缺口，不用不同规模通用模型悄悄替换。

## 6. 成本、代码复用与可复现要求

先做合法文档小样本解析及200–500条教师样本试验，再扩到数千条训练数据与最终≥2万合格数据；百万片段扩展应受授权、唯一性和质量约束。不要先全量生成，再发现多数数据不能训练。

假设候选样本三重过滤接纳率为 `p`，获得2万合格样本至少需要约 `20000/p` 个候选；这里还没计重复样本和重试。每批记录实际输入/输出token、验证次数、缓存命中、失败费用和GPU小时，用真实数据估算下一阶段开销。1024维float32向量的百万条裸存储约4.096GB；HNSW、文本、元数据、副本及临时文件需另算。这些是计算公式，不是供应商报价或资源可用承诺。

实现时优先调用已核验依赖接口；若拷贝/修改源码，应登记上游仓库、精确commit、文件路径、原许可、修改说明及所需NOTICE，并保留应有声明。维护本项目自己的数据契约和接口测试，避免整仓fork叠加。固定代码SHA还不够：实验必须记录模型revision、数据哈希、配置、随机种子、驱动/容器、实际命令、结果与失败样例。复现用的项目材料和对话证据保存在本项目私有仓库或受控对象存储，不上传外部演示服务。

## 7. 技术博客与公众号检索边界

已阅读原作者/厂商的公开技术文章：

- [Anthropic Contextual Retrieval](https://www.anthropic.com/engineering/contextual-retrieval)：上下文补全与检索的实验线索；其数值是特定基准结果，本项目须独立复现。
- [RAGFlow ingestion pipeline说明](https://ragflow.io/blog/is-data-processing-like-building-with-lego-here-is-a-detailed-explanation-of-the-ingestion-pipeline)：借鉴 Parser / Transformer / Indexer 分层、结构切分、混合索引及保留上下文，非农业性能证据。
- [RAGFlow 0.23.0 技术更新](https://ragflow.io/blog/ragflow-0.23.0-advanding-memory-rag-and-agent-performance)：父子切块与表格上下文是有用工程线索；这是历史版本文章，当前接口以固定源码为准。

本轮专门搜索了 `site:mp.weixin.qq.com RAGFlow 检索 召回 优化`、`site:mp.weixin.qq.com BGE RAG 混合检索 重排序`、`site:mp.weixin.qq.com RAFT 检索 增强 蒸馏 农业`，以及 `/s/` 范围的 RAGFlow/检索增强查询；未获得可核验公众号文章结果。因此**不声称已读公众号全文，不虚构文章链接，也不以转载或营销涨分作为实验依据**。如后续取得明确原文链接，应记录作者、时间、可访问状态、官方论文/代码出处，并复核授权。不存在结果不等于不存在相关文章。

当前可交付的是上述方法取舍、已核验源码入口与复现计划；RAG训练、模型性能、百万语料和数据授权获取均仍属于后续工作。
