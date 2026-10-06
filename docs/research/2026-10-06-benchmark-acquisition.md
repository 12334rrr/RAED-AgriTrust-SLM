# 农业评测数据集获取与盘点报告

执行日期：2026-10-06。任务：获取并核验 5 个公开农业评测数据集（AgriEval、CROP、LIVED、AgMMU、KrishokChat），实测条数、核验许可、登记台账。

下载通道：GitHub 经 `api.github.com/repos/<owner>/<repo>/tarball`（codeload 的 `/tar/refs/heads/main` 返回 404，`/legacy.tar.gz/` 可用）；HuggingFace 一律经 `hf-mirror.com`。**未使用 raw.githubusercontent.com 与 huggingface.co（本机不通）**。

本轮 **没有使用任何付费 LLM 调用**；`RAED_TEACHER_ENABLED=false` 保持不变。

## 0. 与任务提示词不符之处（以实物为准）

| # | 提示词描述 | 实测 | 影响 |
|---|---|---|---|
| 1 | codeload 路径 `/tar/refs/heads/main` | **404**；可用路径是 `/legacy.tar.gz/refs/heads/main`（经 api.github.com 302 确认） | 无（已换通道） |
| 2 | The_Crop 约 67MB | **1.66MB**（tarball） | 体积差异大；内容完整性以解包结果为准（见 §5） |
| 3 | AgriEval 论文声称 14,697 选择 + 2,167 开放 | **实测 14,500 + 2,167**；`中文.md` 却写 20,634 + 2,104 | 三个数字互相矛盾；以实物为准 |
| 4 | LIVED 公开版 1,000 条（open-ended 80） | **998 条**（600/165/155/**78**） | −2 条 |
| 5 | AgMMU 评测集 = 746 MCQ + 746 开放 | 下载到的 `agmmu_e_filtered_hf1.json` 只有 **772 行**，且 **全部带 images 字段、全部为选择题** | 与声称严重不符；该文件对纯文本中文评测**基本不可用** |
| 6 | AgriEval 字段含 `domain`/`class` 嵌套字典 | 实际只有平铺的弃用字段 `type`（如"植物生产类"），无 `domain`/`class` | 字段文档与实物不符 |

## 1. AgriEval（中文，哈工大，AAAI 2026）

- 仓库：`YanPioneer/AgriEval`，tarball 对应 commit **46f9280**，SHA-256 `c74289b8…`
- 许可：代码 `LICENSE.txt` = **Apache-2.0**（全文已读）；数据 = **《AgriBench 数据集社区许可协议》**（就在仓库根目录，UTF-8，全文已读）
- 协议关键条款：非排他、全球、不可转让、不可再许可、**可撤销**、免版税；**非商业用途可用**；**商业用途须事先登记并获书面授权**；禁止军事/非法用途；向第三方提供须附来源与本协议副本；修改须显著声明；**衍生品须显著标注"基于 AgriBench 二次开发"**；许可方保留最终解释权；适用中华人民共和国法律
- 实测：选择题主文件（shuffle）**14,500**；RAG 子集 1,074；简答主文件 **2,167**；简答 RAG 子集 541
- 领域分布：植物生产类 11,186（77%）、动物类 1,442、中药类 396、水产类 387、林学类 379、草学类 144、动物科学与技术类 39、空 527
- 题型：单选 10,621、判断 1,957、多选 1,922
- ~~**农药相关条目：选择题 1,640（11.3%）、简答 240（11.1%）**~~ **本数字已作废**，见[内容分析报告](2026-10-06-benchmark-content-analysis.md) §0：该口径把"剂量/浓度/用药量/施药/残留"等通用词计入农药相关，且在整条记录（含选项）中匹配。严格农药关键词下：选择题 **556**、简答 **49**；同时含剂量词的选择题 **126**、简答 **6**；同时含剂量与安全词的各 **1** 条
- 字段：`id / type / question_type / question / options / answer`
- 质量初评：未见编码问题；题目为考试文体，题干常带"下列说法正确的是"式表述；**无证据段落字段**

## 2. CROP（中英双语，NeurIPS 2024 D&B）

- 仓库：`RenqiChen/The_Crop`，tarball commit **bbc4707**，SHA-256 `08f4382e…`（**1.66MB，非提示词所称 67MB**）
- 许可：仓库含 `LICENSE`（**Apache-2.0**）与 `LICENSE-CC-BY-NC`（**CC BY-NC 4.0**）双文件；README 未见对"哪个文件覆盖代码、哪个覆盖数据"的明示；**HF 两个数据集的 `license` 字段均为 `None`**
- 数据不在仓库：HF `AI4Agr/CROP-benchmark` 实测 **5,045 题**（与论文声称一致），字段 `Question / Option A-D / Answer / Level`；难度 Level 0=722、1=2,710、2=1,613；**含中文条目 2,563/5,045**
- `AI4Agr/CROP-dataset`（21 万条 SFT）本轮**只登记不下载**
- 质量初评：结构干净；是作物科学考试式基准，同样非咨询文体

## 3. LIVED（中文畜牧业）

- 仓库：`llmlivestock/LIVED`，tarball commit **42934b9**，SHA-256 `b872eda5…`
- **无 LICENSE 文件**（已确认）→ 权利 unknown
- 公开版 `minidata/` 实测 **998 条**：multiple-choice 600、judgment 165、completion 155、open-ended **78**（提示词写 80）
- 完整版 11,037 条需邮件联系作者（`yb_20020727@webmail.hzau.edu.cn`）。**未获书面授权前一切按 998 条、unknown 许可处理**
- 评测脚本参考：`utils/Accuracy.py`（选择/判断）、`utils/CosineSimilarity.py`（填空/开放）

## 4. AgMMU（英文多模态，UIUC）

- 仓库：`AgMMU/AgMMU`，tarball commit **d3b1204**，SHA-256 `27231ad4…`；**仓库内无 LICENSE 文件**（已确认）
- HF `AgMMU/AgMMU_v1`：README YAML 写 `license: cc`（**只有 "cc"，无版本号**），API `license` 字段为 `None` ——**不构成可核验的许可**
- 本轮只下载了评测 JSON：`agmmu_e_filtered_hf1.json`（0.57MB，SHA-256 前 16 位 `541d1024e8cc24ed`）
- 实测 **772 行，全部带 `images` 字段、全部为选择题**（qtype：symptom/visual 179、management 163、species 146、insect/pest 144、disease/issue 140）
- **结论：与"746 MCQ + 746 开放题"的声称不符；且全部条目依赖图像，本项目不扩展图像诊断，故该数据集对本课题基本不可用，仅登记**
- 未下载任何图像包（遵守禁令）

## 5. KrishokChat（孟加拉语，HF `RaiyanKhaan/KrishokChat`）

- 许可：**CC BY 4.0**（`DATA_LICENSE` 为标准 CC BY 4.0 全文，无附加限制条款）；附 `DATASHEET.md`（Gebru 框架，质量很高）
- 实测下载：`full_1000.jsonl` **1,000 条**（与声称一致）、`eval_350` 350 条、`officer_verified_69` 69 条、`t3_refusal` **3,216 条**、`t4_requery` **16,896 条**、taxonomy/slots/schema
- DATASHEET 关键事实：85,979 核心实例、5 种地区方言、Safety QA 轨 20,112 条、"unsupported dosage, timing, or application condition can make a fluent answer unsafe" ——**与课题的安全关注点完全同构**
- **价值不在数据本身（孟加拉语不进中文评测集），而在设计**：
  - `taxonomy.json`：12 类安全类别，每类 `minor/moderate/severe` 三档，分别绑定"追问/拒绝/坚决拒绝"处置与触发条件（如 `chemical_misuse`：未确认病虫害就不该荐药；`scope_unknown_pest`：不知道虫种就问"用什么药"）
  - `t4_requery`（16,896 条）：构造"**信息缺失 → 追问槽位 → 才作答**"的成对样本
  - `t3_refusal`（3,216 条）：不安全施药请求的拒答样本，含 over-refusal 反向测试
- 未下载 `checkpoints/`（模型权重，禁令）

## 6. 权利状态汇总

| 数据集 | 代码许可 | 数据许可 | 权利判断 |
|---|---|---|---|
| AgriEval | Apache-2.0 | 自定义社区协议（非商业免费/商业须授权/**可撤销**/PRC 法律） | 非商业评测可初步判定可用；商业与训练用途须授权；**可撤销性使其不能作为不可替代的依赖** |
| CROP | Apache-2.0 + CC BY-NC 4.0 双文件 | HF `license=None` | **unknown**：双许可与 HF 数据的对应关系未确认，quarantine |
| LIVED | **无** | **无** | **unknown**：完整版须邮件授权 |
| AgMMU | **无** | `cc`（无版本） | **unknown** 且用途不匹配 |
| KrishokChat | — | **CC BY 4.0**（全文已读，无附加限制） | 五者中唯一权利完全清晰；孟加拉语不作中文题源，仅借鉴设计 |

## 7. 对 R4 评测集的可用性结论

- **农药题数量**：严格口径下 AgriEval 只有 556 道农药相关选择题、其中 126 道带剂量词、同时带剂量与安全词的仅 1 道（见[内容分析报告](2026-10-06-benchmark-content-analysis.md)）；它们是考试式多选（73% 为 7 选项），**没有农户语境、没有剂型/浓度/安全间隔期条件、没有 gold 证据段落**。**R4 的 ≥100 农药剂量与安全题不能靠它凑数。**
- **按 R4 要求的差距**：R4 要求每题带 问题/上下文/gold 证据/标签/专家依据/可答性/来源族；五个基准没有一个提供 gold 证据与专家依据
- **正确的用法**：外部基准只做**独立外部对照**（且按规则 5，其题目、答案、改写不得进入训练数据或检索索引）；自建评测集的题目应来自已放行的登记来源文档，用"从权威文档抽 QA + 防泄漏"的方法构造
- **KrishokChat 的贡献**是设计范式：12 类安全 taxonomy + 严重度分档 + 槽位追问（t4）+ 拒答（t3），可直接映射为中文农药场景的澄清/拒答规则设计

## 8. 本轮产生的文件

- 下载物与哈希：`data/raw/*.tar.gz`（4 个，Git 外）、`data/raw/hf/*`（12 个）
- 中间产物：`data/interim/{download-log,inventory,pesticide-analysis,crop-siblings,licence-check}.txt/json`（Git 外）
- 台账：`data/manifests/sources.benchmarks-2026-10-06.json`（11 条，全部 quarantine/unknown，`sources-check` 0 错误）
- 以上原始数据与中间产物**均不进 Git**；本报告与台账进 Git
