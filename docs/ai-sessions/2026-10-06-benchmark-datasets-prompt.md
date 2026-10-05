# 2026年10月6日 五个农业评测数据集调研与执行提示词

时间基准：Asia/Shanghai。范围：本聊天中可见用户消息的整理与 AI 工作、来源、实测结果；不是客户端完整导出，不含隐藏推理、系统提示、凭据。用户尚未提供正式客户端导出。

## 可见用户请求

用户第一条消息列出 5 个候选评测数据集（AgriEval、CROP Benchmark、LIVED、AgMMU、KrishokChat/Farmer Benchmark）及规模，并说（摘要）：这些数据集都可以参考；已新增火山引擎调用基础，如需生成数据优先调用火山引擎，DeepSeek API 兜底；先下载数据查看能否下载，按要求处理好数据问题再处理；可用爬虫、模拟浏览器，需要 cookie 可以提供；给出完成提示词完成任务。

用户随后中断并指示（原话）：

> 给出完成上述要求的提示词即可  不需要进行实现

因此本轮**只交付提示词，不执行下载、不写 provider 代码、不建台账**。

## 实测事实（2026-10-06，本机 Windows 11 + curl/GitHub API/HF 镜像 API）

连通性：github.com 200（但 `git clone` 首次尝试 4 个仓库全部失败：connection reset / 连不上 443）；api.github.com 200（元数据、readme、git trees 实测可用）；raw.githubusercontent.com 不通；huggingface.co 不通；hf-mirror.com 200；modelscope.cn 200。

数据集核实结果：

| 数据集 | 官方源 | 许可证 | 关键事实 |
|---|---|---|---|
| AgriEval | github.com/YanPioneer/AgriEval | Apache-2.0 | 数据在仓库 Dataset/ 下 4 个 json；另有 GBK 编码中文协议 md 待读；论文称 14,697+2,167 |
| CROP | github.com/RenqiChen/The_Crop（NeurIPS 2024 D&B） | 仓库 LICENSE + LICENSE-CC-BY-NC 双许可 | 5,045 MCQ 在 HF `AI4Agr/CROP-benchmark`，HF license 字段为空 |
| LIVED | github.com/llmlivestock/LIVED | **无** | 公开仅 minidata 1,000 条（600/165/155/80）；完整版 11,037 条需邮件 yb_20020727@webmail.hzau.edu.cn |
| AgMMU | github.com/AgMMU/AgMMU + HF `AgMMU/AgMMU_v1` | HF 字段 "cc"（待确认版本）；仓库无 LICENSE | 评测集 746 MCQ + 746 OEQ；HF 实际文件 agmmu_e_filtered_hf1.json 等，与 README 文件名不一致 |
| KrishokChat | HF `RaiyanKhaan/KrishokChat` | cc-by-4.0 + DATA_LICENSE | farmer_benchmark/full_1000.jsonl 等；safety_qa/ 含 t3_refusal、t4_requery、taxonomy、slots |

`.env` 已有 ARK_API_KEY/ARK_BASE_URL/ARK_MODEL（用户提供），但 providers.py 无 Ark 客户端，.env.example 未登记 ARK_*。

## 交付内容

- `prompts/DATASET_BENCHMARK_PROMPT.zh-CN.md`：完整执行提示词，含连通性、五源官方地址/许可/文件路径、硬性规则（quarantine、来源族拆分先于切块、教师门禁、凭据规则、爬虫约束）、六步执行流程与验收清单。

## 未执行（按用户指示）

下载、Ark 客户端实现、台账登记、评测集构建、`RAED_TEACHER_ENABLED` 变更均未执行。`git clone` 尝试的 4 个仓库均失败且未产生残留（data/raw 为空）。

## 安全与工作区

- 未打印、未写入任何 key 值；`.env` 变量名检查只输出变量名。
- 仓库根目录 `d2-agriculturebench`（未跟踪）为一次失败的 Tavily 搜索导出（query "--name"，内容为 stackexchange 结果），**与任何数据集无关**；未删除、未提交，待用户处置。
- 用户工作区修改 `docs/adr/0003-dense-baseline-status.md` 保持不动、不入本轮提交。

## 待确认项（需课题负责人/用户）

1. `RAED_TEACHER_ENABLED` 何时置 true（涉及火山引擎/DeepSeek 服务条款、数据外发、费用上限）。
2. LIVED 完整版是否发邮件申请授权；CROP HF 空许可、AgriEval 附加中文协议、AgMMU "cc" 具体版本的权利确认。
3. 评测用途在台账六用途字段中的映射方式。
4. `d2-agriculturebench` 垃圾文件是否删除。

## 复现入口

```powershell
$env:PYTHONPATH = 'src'
python -m unittest discover -s tests -v
python -m raed_agritrust.cli verify-all --root .
```

提示词交付后下一步（新会话）：按 `prompts/DATASET_BENCHMARK_PROMPT.zh-CN.md` 步骤 0 复测连通性后执行步骤 1。
