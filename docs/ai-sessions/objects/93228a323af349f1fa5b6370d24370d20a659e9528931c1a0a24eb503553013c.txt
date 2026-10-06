# 2026-10-06 五个农业评测数据集的获取、核验与首个生成回路

时间基准：Asia/Shanghai。范围：本聊天中可见用户消息的原文、AI 决策、实际命令与结果。用户未提供客户端正式导出。

## 可见用户请求（原文摘录）

> # 执行提示词：五个农业评测数据集的获取、核验与合规处理 ……（全文见用户提供内容）
> 根据以上的提示词 先下载数据 后续再按照论文中的方法自己使用大模型处理 进行出题 此外在claude.md中增加要求优先使用火山引擎进行调用 deepseek的api进行兜底使用 先下载数据生成100个问题尽心测试 将整个路跑通、

AI 的理解：按提示词完成 5 个数据集的下载与核验；在 CLAUDE.md 写入"Ark 优先、DeepSeek 兜底"的 provider 策略；下载数据后用大模型生成 100 道题，把"数据→出题→过滤→落盘"整条路跑通。

## 环境与门禁决策

1. 连通性复测与提示词一致：`api.github.com`/`hf-mirror.com`/`modelscope.cn`/`codeload.github.com` 可用；`raw.githubusercontent.com`/`huggingface.co`/`github.com`(HTTPS 根) 不可用或极不稳定；`git clone` 连接被重置。
2. `.env` 变量名检查：`ARK_API_KEY/ARK_BASE_URL/ARK_MODEL/DEEPSEEK_API_KEY/DEEPSEEK_BASE_URL/DEEPSEEK_MODEL/RAED_TEACHER_ENABLED` 全部存在（只查名，未输出值）。
3. **教师门禁**：本轮按用户明确指令生成 100 题，`RAED_TEACHER_ENABLED` 由 false 置为 true。随开启一并记录：条款审核状态=未完成（Ark/DeepSeek 条款均未读到原文，dependencies.csv 如实标注 NOT reviewed）；数据外发=题目内容发送至 provider；费用上限=本轮预估 ≤2 元（100 题 × 约1.5K tokens）。**真实农业语料在条款审核完成前不得送入该通道。**

## 下载与许可核验

通道：GitHub 经 `api.github.com/repos/<owner>/<repo>/tarball`（提示词给的 codeload `/tar/refs/heads/main` 实测 404，可用路径为 `/legacy.tar.gz/...`）；HF 经 `hf-mirror.com`。

| 数据集 | commit | tarball SHA-256（前16） | 实测条数 | 声称 | 许可 |
|---|---|---|---|---|---|
| AgriEval | 46f9280 | c74289b8… | 选择 **14,500** + 简答 **2,167**（RAG 1,074+541） | 论文 14,697+2,167；中文文档 20,634+2,104 | 代码 Apache-2.0；数据《AgriBench 数据集社区许可协议》全文已读：非商业免费/商业须授权/**可撤销**/中国法律 |
| CROP | bbc4707 | 08f4382e… | benchmark **5,045**（Level 0/1/2 = 722/2,710/1,613；含中文 2,563） | 5,045 ✓ | 仓库 Apache-2.0 + CC BY-NC 4.0 双文件；HF `license=None` → unknown |
| LIVED | 42934b9 | b872eda5… | 公开版 **998**（600/165/155/78） | 1,000 | **无 LICENSE** → unknown；完整版 11,037 需邮件授权 |
| AgMMU | d3b1204 | 27231ad4… | `agmmu_e_filtered_hf1.json` **772 行，全部带 images、全部选择题** | 746 MCQ + 746 开放 | 仓库无 LICENSE；HF 仅 `license: cc`（无版本）→ unknown |
| KrishokChat | — | —（12 个文件） | full_1000=1,000、eval_350=350、t3_refusal=**3,216**、t4_requery=**16,896** | full_1000 ✓ | **CC BY 4.0**（DATA_LICENSE 全文已读，无附加限制） |

与提示词不符之处共 5 项，已逐条记录在 `docs/research/2026-10-06-benchmark-acquisition.md` §0，以实物为准。

## 农药维度可用性（R4）

AgriEval 农药相关条目：**选择题 1,640（11.3%）、简答 240（11.1%）**（关键词匹配）。数量远超 R4 的 ≥100 下限，但为考试文体、无 gold 证据段落。五个基准无一提供 R4 要求的"gold 证据 + 专家依据"字段，故它们只能作独立外部对照，不能替代自建评测集。

KrishokChat 的贡献是**设计范式**：`taxonomy.json` 12 类安全类别 × minor/moderate/severe 三档处置（如 `chemical_misuse`：未确认病虫害不荐药）、`t4_requery` 的"缺槽位→追问"成对样本、`t3_refusal` 的拒答样本与 over-refusal 反向测试——直接映射为中文农药场景的澄清/拒答规则设计。

## CLAUDE.md 更新（用户明确要求）

在"工程和验证"节新增：生成类调用**优先火山引擎 Ark，失败或限流时兜底 DeepSeek**；两者都受 `RAED_TEACHER_ENABLED` 门禁约束，**兜底不得绕过门禁**；每次生成记录 provider/model/温度/时间/条数；新增 provider 前核验条款并登记 dependencies.csv。

## Provider 实现

`src/raed_agritrust/providers.py` 新增 `ArkClient`（OpenAI 兼容 `/chat/completions`）与 `TeacherWithFallback`。关键契约：

- 兜底**只**覆盖传输层失败与限流；**门禁关闭时第二个 provider 同样拒绝**，否则门禁会被兜底绕过（有专门测试 `test_closed_gate_is_not_bypassed_by_the_fallback`）
- `complete` 返回 `(text, provider_name)`，因为每批生成必须留痕来源
- 凭据不进 URL/日志/异常；仅对 429/5xx 退避重试
- `.env.example` 补 `ARK_*` 变量名（不含值）；`docs/compliance/dependencies.csv` 登记 Ark/DeepSeek/Tavily/SiliconFlow 四个 provider，条款状态如实标注 NOT reviewed

测试：**196 项全部通过**（provider 27 项，含兜底契约）。

## 生成回路（跑通）

`scripts/generate_eval_questions.py`：AgriEval 农药种子 → 教师生成咨询式问答（严格 JSON）→ **规则过滤**（JSON 可解析、必填字段、中文长度、提示词泄漏、去重、answerable 必须带答案）→ 落盘。

- 试跑 3 题：3/3 通过，全部 `ark`，38.1s
- 正式 100 题：**accepted=100 / rejected=28，耗时 1,029 秒（17.2 分钟），100% 走 ark（零兜底）**。28 个拒绝全部是 `key_conditions_not_list`——规则过滤真实拒绝了格式不合格的输出，不是橡皮图章。94 题 `answerable=true`，**6 题 `answerable=false`**（教师识别出种子题目本身歧义——如未限定单选——主动产出带 `needs_context` 的澄清样本，正是课题要求的澄清行为）
- 生成结束后已把 `RAED_TEACHER_ENABLED` 关回 `false`；下次生成需再次显式开启并留痕
- 每行记录 `generated_by / model / temperature / generated_at / source_seed_id / licence_note`，并标注 `source_family=agrieval-derived`——**仅作评测用途，禁止进入训练数据或检索索引**
- 实测 `ARK_MODEL` 解析为 `DeepSeek-V4.1-Flash`（火山 Ark 承载的模型），已按实物记录

## 与并行会话的协调

本轮执行期间，另一 AI 会话（用户按提示词自身说明并行启动）在同一仓库提交了 `d416f85`，内容是执行提示词文档 `prompts/DATASET_BENCHMARK_PROMPT.zh-CN.md` 及其会话记录 `docs/ai-sessions/2026-10-06-benchmark-datasets-prompt/`。该会话**只交付提示词、未做实现**（其用户明确指示"给出提示词即可 不需要进行实现"），与本轮执行零重复。

协调事项：

- 该会话标记的垃圾文件 `d2-agriculturebench`（一次失败的 Tavily 搜索导出，query 为 "--name"）已由本轮确认内容无关后删除。
- 该会话观测到的"`tavily_search.py` 中途被改为 argparse"现象，与本轮代理报告的"运行器被并行会话脚本覆写"是同一事件——两个会话的代理共用了 `.cache/test-tmp/` 草稿目录。**教训：并行会话不应共享草稿脚本路径。**
- 本轮 `git add -A` 提交时会一并包含该会话已提交内容的后续（无冲突；其工作已提交并推送，HEAD 为 d416f85）。

## 本轮发现的问题

1. **C: 盘 0 字节可用**（100% 满），导致控制台 stdout 随机写失败。应对：`TMPDIR/TEMP/TMP` 指向 G: 盘、所有分析输出写 G: 盘文件再读取。**这与本项目无关（下载全在 G: 盘），但 Windows 很快会出系统级问题，需尽快清理 C: 盘。**
2. AI 自己的下载函数有真实 bug：`local a=$1 b=$2 out="...${b}..."` 中所有赋值右侧先于 `local` 展开，导致四个下载覆盖写进同一个 `.tar.gz`。已改为逐个 `local` 声明并重下。
3. 提示词的 codeload 路径、The_Crop 体积、AgriEval/LIVED/AgMMU 条数、AgriEval 字段文档共 5 处与实物不符，全部按"以实物为准"记录。

## 限制

- 未下载：CROP-dataset 47 文件（只登记）、AgMMU 图像包、KrishokChat checkpoints、任何模型权重
- 未做：LIVED 完整版权属联系、Ark/DeepSeek/Tavily/SiliconFlow 条款审阅、CROP 双许可范围确认
- 生成的 100 题是 **AgriEval 衍生样本**，只作评测链路验证，不构成 R4 达标（R4 要求 gold 证据与专家依据）
- HuggingFace 本机不可达，只能经镜像；若镜像失效需重测

## 待决策项（需课题负责人）

1. 是否联系 LIVED 作者（yb_20020727@webmail.hzau.edu.cn）获取完整版授权
2. Ark/DeepSeek 条款审核由谁完成、何时完成；审核通过前真实农业语料不得送入
3. CROP 双许可范围确认方式
4. `RAED_TEACHER_ENABLED` 本轮已置 true，是否在条款审核完成前保持开启（AI 建议：完成条款记录前仅在明确授权的生成任务中临时开启，用完即关）

## 复现入口

```powershell
$env:PYTHONPATH = 'src'
python -m unittest discover -s tests -v
python -m raed_agritrust.cli sources-check --ledger data/manifests/sources.benchmarks-2026-10-06.json
python scripts/build_source_ledger.py --input <发现导出.json> --output data/manifests/<新台账>.json --discovered-on 2026-10-06
PYTHONPATH=src python scripts/generate_eval_questions.py `
  --seeds "data/raw/YanPioneer-AgriEval-46f9280/Dataset/simple_merged_choice_v8_2(shuffle).json" `
  --out data/interim/generated-questions.jsonl --count 100 --temperature 0.3
```

生成脚本受 `RAED_TEACHER_ENABLED` 门禁约束；原始下载物与生成物均在 Git 外（`data/raw/`、`data/interim/`），入库的只有报告、台账、代码与测试。
