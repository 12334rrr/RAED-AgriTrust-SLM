# 会话记录：2026-10-07 端到端数据管线（用户长提示词执行）

## 用户可见需求（原话）

> 用户提交一份完整的流水线提示词（数据下载→清洗分块→索引→评测题生成→质量过滤→统计报告），要求"进行完成"。

## 澄清与决策

- 提示词中"知识库 ≥1000 万条"与课题原文"≥100 万条"不符（AGENTS.md/CLAUDE.md/requirements.md），**按课题原文执行**并在统计报告标注。
- 教师门禁 RAED_TEACHER_ENABLED=false：LLM 生成环节**不运行**，评测集改为确定性构造（完全接地）；`scripts/teacher_eval_questions.py` 备好，门禁开启即可跑。
- 提示词列出的数据源逐一核验：AgriEval/CROP/LIVED 已有；Mxode 中文农林牧渔问答（90 万，卡片 CC-BY-SA-4.0 但来源不明）已下载；IndustryCorpus2（403 需 token）、AGRIS API（代理 502）、山东农药间隔期（平台 503）、农知播/农业知库 OpenAPI（需注册）、齐民要术数据集（HF 未检索到）→ 手动清单。

## 实际执行命令

```bash
python scripts/download_sources.py                       # Mxode 172MB ok; AGRIS/IndustryCorpus2 失败已记录
G:/Languages/Anaconda/Anaconda/python.exe scripts/build_knowledge_base.py   # 962,295 条
python scripts/build_evaluation_set.py                   # 500 条 / 4 类 / 安全 100
python scripts/build_retrieval_index.py --limit 100000   # BM25 101,279 行
python scripts/make_statistics_report.py                 # data/eval/statistics_report.md
PYTHONPATH=src python -m unittest discover -s tests      # OK
```

## 关键结果

- knowledge_base.jsonl：**962,295**（crawl 31,871 + dataset 930,424；去重 28,830；领域：作物 6.9 万/畜牧 7.3 万/水产 3.7 万/农药 1.7 万/植保 1.0 万/综合 75.5 万）
- evaluation_set.jsonl：**500**（knowledge 200 / safety 100 / factual 100 / citation 100），含 positive_id、hallucination_answer、distractor_ids
- eval_support.jsonl：400 条正例证据条目；bm25-index.pkl：101,279 行
- 指标对照：评测集 ✅、维度 ✅、农药安全 ✅；知识库 96.2% of 100 万（❌ 未达）

## 新增脚本（模块化管线）

download_sources.py / build_knowledge_base.py / build_evaluation_set.py / build_retrieval_index.py / teacher_eval_questions.py（门禁版）/ make_statistics_report.py

## 限制与下一步

- 评测集为冒烟级（正例含 eval_support 条目；外部基准题不得进锁定 R4 测试集）。
- 知识库达 100 万还差 3.8 万：开教师门禁跑 LLM 增强、IndustryCorpus2 token、地市站点爬取均可补足。
- 全部来源 quarantine 状态未变；训练用途需先过权利审核。
