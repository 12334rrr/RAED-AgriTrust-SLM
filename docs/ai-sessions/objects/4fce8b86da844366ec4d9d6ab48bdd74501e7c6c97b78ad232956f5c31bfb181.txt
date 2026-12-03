# AGRIS 原件恢复、最新版本清单及统一流水线检查

## 用户要求与范围

用户原话为“看不明白我的需求吗 建立一条流水线完成所有的数据的基础准备工作 持续的左右一个一直需要完成的目标”。用户还询问全部数据的处理用时。按已建立的持续目标接续统一入口，优先修复原件采集失败，核对遗漏记录，再验证统一包和 R3 的实际处理速度。基线为 `02fbbf0`。仅记录本次可见需求、操作摘要和结果。

## 本地执行与结果

- `scripts/run_agris_pmc_recovery.py --run-id agris-pmc-recovery-20261203-01 --batch agris-pmc-originals-20261203-p01 --batch agris-pmc-originals-20261203-p02 --batch agris-pmc-series-20261203-01-w001` 在 3 批中定位 7 个失败对象，重放原先核对清单并请求同一版本路径的官方对象头。7 个校验头通过，6 个校验和改变，另一个原件曾遭遇 TLS 失败。按新证据重取并验证了 7 份元数据、3 篇原始 XML。2 篇取得本地研究索引许可，48 条片段经实测重载，另有 61 条隔离。独立核验了恢复冻结清单的 9 项输入和 1 项输出。旧批次和校验规则保留。 [PMC 官方版本说明](https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/)
- 12 月 3 日的精确日期清单请求返回 404，官方目录中可用的最新清单为 12 月 2 日。实跑 `scripts/refresh_agris_pmc_inventory.py --day 2026-12-02 --run-id agris-pmc-unlisted-20261203-01`，对官方清单和 11 个数据分片核对校验和，分片共 258,940,062 字节。430 个待查标识符仍未匹配，缺失状态保留。7 个已知对照均匹配，其中 6 个校验和与更新时的对象头一致。清单证据的 20 项输入和 3 项输出均重新读取及校验。 [官方 S3 目录接口](https://docs.aws.amazon.com/AmazonS3/latest/API/API_ListObjectsV2.html)
- 统一入口已接续原件恢复、新版库存匹配结果及恢复后的拆分审核。审计 `agris-pmc-split-7414cea833aa1368e219` 合计核对 2,119 条，1,710 条通过筛分，较上个版本增加 36 条待语义复核候选。新一波 AGRIS 原件仍在下载。冻结清单、原文与模型结果均保留在本机。为缓解磁盘占用，无损压缩已冻结的检索旧索引，逐文件核对字节哈希、时间和权限，释放 1,181,683,712 字节。记录见 `data/interim/resume-preparation-20261202-01/_storage-retrieval-dec03.log`。
- 实跑 `scripts/publish_unified_candidate_data.py verify --snapshot unified-candidates-b5a53dd8fe21c23010f5`。重载 R1 1,218 条、R2 861 条判定、R3 2,490 条和 R4 545 道候选，其中 143 道为历史农药题。按 3,310 个来源族复查，精确问题和来源族跨拆分冲突均为零。正式资格和独立质量指标仍未验证。
- R3 工作者随后实际入账 2,688 条模型支持记录，下个定期发布点为 2,750 条。12 月 2 日 13:28 至 12 月 3 日 10:08 发布数从 1,751 条增至 2,490 条。以该窗口速度线性推算，补齐 R3 候选数量约需三周，模型额度、路由重试及最终过滤可影响实际进度。整个数据准备仍需要 R1 百万合格片段、R2 独立检索检验、R3 独立接地率以及 R4 标准答案与用途核验，暂不承诺全量日期。有两条并行 Codex 请求通道，本次 DeepSeek 新增费用为零。

## 回归与续跑

全量单元测试 1,095 项通过，日志见 `data/interim/resume-preparation-20261202-01/_tests-agris-recovery.log`。执行环境为 `NO_PROXY=localhost,127.0.0.1,::1 no_proxy=localhost,127.0.0.1,::1 PYTHONNOUSERSITE=1 PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests`。统一运行状态见 `data/interim/data-preparation-pipeline-20261118-03/_status.json`。继续处理剩余来源和 R1 至 R4 的数据资格检查。
