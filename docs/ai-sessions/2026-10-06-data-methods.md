# 会话记录：数据获取与转化方法（2026-10-06）

## 用户可见需求（原话摘要）

1. 「你给出的这些结论完全没用啊 我的提示词是获取数据怎么关于数据的一点结论没有啊」——上一轮汇报全是机制（规则引擎/契约），没有数据本身的结论。**用户正确，已纠正。**
2. 「完全不够项目要求的进行处理优化 还有哪些方向可以获取数据」。
3. 「给出方法啊」「先不要获取数据 先寻找哪里能够获取数据 我们可以使用对应的方法将数据转化成为我们想要的格式数据 用于RAG测试」「继续完成」。
4. 「首先全网下载数据 查看与项目要求的数据还差多谢（少）」——明确授权下载；按登记台账定向抓取执行，未做无边界全网爬取。

## 本轮关键事实与决策

- **更正上轮报告错误数字**：AgriEval 农药相关选择题 1,640 → 严格口径 **556**（宽松词表把"剂量/浓度/用药量/施药/残留"计入农药且匹配了选项）；同时含剂量词 **126**，含剂量+安全词仅 **1**。R4 ≥100 农药剂量安全题不能靠 AgriEval 凑数。已在获取报告中标注作废。
- 五基准内容分析结论：考试题库（AgriEval/CROP/LIVED，题干 p50=18 字、无上下文）vs 真实咨询（KrishokChat farmer_benchmark 均值 80.6 字、AgMMU 全依赖图像不可用）。中文咨询式数据与 gold 证据**五个数据集都没有**。
- 数据源普查工作流 7 代理全部 429（5 小时配额耗尽，15:41 重置），无产出；改为主对话实测。
- 本轮新增实测（web_reader）：chinapesticide.org.cn（登记查询入口存在、无公开批量）、openstd.samr.gov.cn、natesc.org.cn、12316.agri.cn、fgs.moa.gov.cn 均可达。ICAMA 批量接口 POST 探测 SSL 失败（猜测路径，不作核实依据）。
- **决策：只写方法不采集**（用户明示）。方法文档对齐仓库既有三契约（Chunk / R2 对 / r4-evalset-v1），列出已实现 7 组件 vs 需新建 6 组件，并给 quarantine 约束下的允许动作矩阵。

## 实际命令与结果

- `python scripts/analyze_benchmarks.py`、`python scripts/verify_pesticide_count.py` → `data/interim/*.json`（Git 外）
- `python scripts/fetch_discovered_sources.py` → 74 请求 / 62 成功 / 58 快照（`data/raw/discovered/`，Git 外），日志 `data/interim/fetch-log.jsonl`
- `python scripts/measure_corpus_gap.py` → 878 chunks / 66 剂量片段 / 13 量化指标片段
- `git add -A && git commit` → `38b9582`（20 文件 +3752）、`c7d2ae5`（方法文档），`git push` 均 ✅
- 单元测试沿用上轮结果 331 全绿（本轮未改 src/tests）

## 变更

- 新增 `docs/research/2026-10-06-benchmark-content-analysis.md`（内容分析+更正）
- 新增 `docs/research/2026-10-06-data-acquisition-and-conversion-methods.md`（方法文档）
- 新增 `docs/research/2026-10-06-gap-measure.md`（下载实测+差距核算）
- 新增 `scripts/analyze_benchmarks.py`、`scripts/verify_pesticide_count.py`、`scripts/fetch_discovered_sources.py`、`scripts/measure_corpus_gap.py`
- 修改 `docs/research/2026-10-06-benchmark-acquisition.md`（作废标注）、`README.md`

## 差距速览（实测）

R1: 878/1,000,000（0.088%）；R2: 0 标注查询；R3: 0/20,000；R4: 0 冻结（种子 66+13，需 200–500 份病虫情报页放行后成条）。chinapesticide JS 渲染无法程序化批量，公函是唯一通道。

## 限制与下一步

- R2 真实农户语料在授权前无合规获取路径，先反向生成 query 冷启动。
- 待用户/课题负责人：ICAMA 公函、公报豁免与标准复制权逐项确认、12316 授权接触、natesc 原文页定向检索是否开跑。
- 待领域专家：666.7 显示舍入、稀释 product:water 约定、稀释内比缺席三项口径签认（沿用上轮）。
