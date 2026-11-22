# 加载验证：R1 原文索引和统一四类候选数据

本轮接续用户的 active 持续目标。上一轮恢复总控并实际发布 R2、R3、R4，属于进展。本轮从已提交基线 2149f82 继续，核实原总控和子任务真实进程，保留历史产物、下载清单与用户改动。重读共享政策、课题要求与会话归档协议，正式 R1 至 R4 保持原始口径。无额外付费模型调用。

新增 `scripts/publish_r1_reviewed_reference.py` 读取知识审核 SQLite 的一致事务，按原文审核包记录位置与 SHA 核对输入，重放生成和复核两次真实请求、回执以及字面引文定位，再以原件 SHA、索引权限和冻结拆分检查决定接纳。模型摘要作为审核注释，索引使用原文文本。从 87 条模型支持记录保留 87 条，来自 87 个来源族。物理 BM25 四分片逐 ID 核对，实测三个原文词查询均返回有效结果。目录 `data/processed/r1-reviewed-reference/r1-reviewed-reference-20261122-01`，命令 `scripts/publish_r1_reviewed_reference.py --snapshot r1-reviewed-reference-20261122-01 --audit-run preparation-leakage-20261118-02`。覆盖原六波审计。前九波审计真实进程 15721 已越过全部旧基线并继续新波解析，接续发布器 27906 在同一审计完成后产出 `r1-reviewed-reference-20261122-02`。

R3 实际运行 `scripts/publish_codex_preparation_v2.py --run-id codex-preparation-20261117-01 --snapshot codex-preparation-20261122-01`，冻结 1,332 条模型支持记录。新跑 `scripts/publish_r3_boundary_checked_candidates.py --source-snapshot codex-preparation-20261122-01 --snapshot r3-boundary-20261122-02`，完整回放之后输出 1,319 条研究问答、2,157 个可定位字面引用，隔离 13 条。R4 再发快照 `r4-model-candidates-20261122-02`，已看过 168 个输入，纳入 77 条普通和 143 条历史英国公告，共 220 条，已排除三个冻结跨拆分冲突。R2 沿用已核验的 72 道问题、423 条真实模型一致判定。

新增 `scripts/publish_unified_candidate_data.py` 聚合四个独立组件清单及按用途的本地路径，重算绑定并逐项读取记录、验证 R1 物理分片成员、R2 查询和原文对齐、R3 完整消息校验和与上下文、R4 题目完整哈希与 test 拆分。实跑 `build --snapshot unified-candidates-20261122-02 --r1 r1-reviewed-reference-20261122-01 --r2 r2-model-review-20261122-01 --r3 r3-boundary-20261122-02 --r4 r4-model-candidates-20261122-02`，再执行同工具 `verify --snapshot unified-candidates-20261122-02`，结果一致。另对四组件 2,021 条原文观测重算规范化文本哈希，得 1,916 个不同键，跨拆分完全相同文本 0；统一加载检查来源族及规范化问题跨拆分均为 0。更新统一流水线的 R1 发布和候选整包状态，成品入口与复现写入 docs/data/continuous-preparation-pipeline.zh-CN.md。

项目解释器完整运行 1,074 项测试通过，NO_PROXY/no_proxy 保留回环地址。测试日志 `data/interim/unified-candidate-data-20261122-01/_tests.log`。归档内容为可见目标、结论、经过执行的命令与验证，原文、消息、回执及物理索引均只留本地。跨语言采样召回、相似问题、后续来源、R1/R3 目标量、R4 正式金标、Hit@5 及接地率测量仍待完成。完整目标保持 active。
