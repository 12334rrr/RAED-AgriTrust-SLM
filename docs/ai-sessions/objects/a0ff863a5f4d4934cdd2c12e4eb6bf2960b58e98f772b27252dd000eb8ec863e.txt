# AGRIS 语义复核与统一参考索引

继续执行用户启用的全量数据准备目标。基线为 `0d6815c`。本次按可见任务、实际回执与加载检查归档，原文、原始答复和逐样本审核保留在本机。

- 新增 `scripts/run_r1_agris_pmc_review.py` 并真实执行 `--audit agris-pmc-split-6a522e1ffd9f54e4e578 --batch agris-pmc-originals-20261203-p01`。采用冻结的拆分关系、精确和词面去重，再复用逐篇核对 CC BY 4.0、出处署名、原始 XML 与导航和安全筛查的队列。首批 275 条，2 条词面重复、13 条未通过原件或许可准入，260 条进入语义复核。第二批实际准备检查 245 条，3 条重复、14 条未通过准入，228 条进入队列。两批合计 488 条。
- 正常的 Codex 两阶段生成与审核完成首个 24 条小批，产生 8 条模型支持与 16 条隔离。实时进程 62295 仍运行。订阅模型使用冻结的来源文本与署名，保留回执与重放位置。无新增 DeepSeek 费用。
- 新增 `scripts/publish_r1_agris_reference.py` 重放当前冻结图、已发布基线、原件与模型回执。统一控制器自动生成 `r1-agris-reviewed-d8a8b4da4dc917156db0`，30 个输入、8 个输出绑定均经独立实查。8 条新片段均通过复核并保留，索引物理成员 1,149 条，三个实际检索探针获得 1、2、1 条结果。后续按已通过复核数量与审计版本更新。切换控制器为 63961，观察到模型复核、AGRIS 采集和统一发布状态正常。
- 实跑 `scripts/publish_unified_candidate_data.py verify --snapshot unified-candidates-a970cf0d8a758588c5de`。实测加载 1,149 条 R1、861 条 R2、2,490 条 R3 与 545 道 R4 候选题，其中 143 道历史农药题。3,276 个来源族。跨拆分的问题与来源族冲突均为零。各项正式资格仍待独立核验。
- 17:30（上海）其余 2,438 个 PMC 版本的批次工作仍在运行，首批已有 69 份全文取件完成，校验和不符的源端记录保留在元数据获取台账。新增回归验证重复片段排除和字节定位重放。全量测试 1,094 项通过，运行命令 `NO_PROXY=localhost,127.0.0.1,::1 no_proxy=localhost,127.0.0.1,::1 PYTHONNOUSERSITE=1 PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests`。
