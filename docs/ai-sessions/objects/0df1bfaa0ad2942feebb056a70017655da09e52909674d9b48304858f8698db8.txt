# 国际扩源、恢复及数据量询问

日期：2026-10-27 Asia/Shanghai。归档前基线HEAD：`511f672`。范围为本轮可见请求、执行摘要和可核查结果；没有客户端正式完整聊天导出，不包含隐式思维链。

用户可见原话：

> 目前的数据满足要求吗
>
> 目前数据量有多少了

持续请求摘要：按项目要求持续获取国际农业来源，保留完整百万合格数据目标，不把候选、下载或工程闭环当整体完成；无需再次请求常规可逆工作批准。

回应摘要：明确尚未达到可验收状态；询问时实际统一工程索引702,895，新增PMC14,045正在合并；AGRIS1,045,022是候选，维基22/22共51.4GB是原件，英国7,187目录及100页首窗/90正文属于隔离材料，不混加计数。R3/R4及独立检索指标仍未证明。更新了本地看板登记，持续处理后台队列。

本轮关键工作、来源和限制见 `docs/research/international-extension-20261027-01/progress.md`。前一轮分类progress，本轮也有新增实际状态：PMC14,045发布/全量原文审核；维基最后分片恢复，22份完成；CGSpace212份TEXT/193PDF关联；新增英国完整主题目录和首100页真实下载/规范化/独立引用核验；2个澳洲站点403保留。未声明全部国际来源穷尽，未降低资格阈值，未把自动审核伪装专家审核。

实际入口（均已执行，标准Python为本机raed-agritrust-migration环境，PYTHONPATH=src）：

- `scripts/run_licensed_article_series.py --config configs/acquisition/global-expansion-20261024/licensed-pmc-wave11-series-20261026.json --run-id global-licensed-pmc-wave11-series-20261026-01 --max-hours 24`，已完成；独立审核脚本在本轮interim/旧provenance工作目录，结果566篇原文及14,045全部span/实际ID通过。
- `scripts/consolidate_indexes.py --config configs/acquisition/global-expansion-20261024/consolidated-index-20261027.json --run-id global-consolidated-20261027-01-index`，本轮启动；独立全量审核及条件激活进程独立运行，部分产物不计已激活数。
- 本轮interim `_recover_final_wiki.py`：新计划 `wikimedia-recovery-20261027.json`，从已退出队列导入21份已验XML并复核压缩SHA，只恢复最后DNS失败。实际22/22成功，本次HTTP1次、367,078,573字节，51,399,999,254完整原件字节；英文规范化已启动。
- `scripts/acquire_govuk_topic.py --config configs/acquisition/global-expansion-20261024/govuk-food-farming-20261027.json --run-id global-govuk-food-farming-20261027-01 --max-hours 24`，真实公开API获取继续。原始JSON、目录和政策缓存留本机，未知下游用途隔离，附件/图片/外站不在本批获取范围。
- `scripts/normalize_cgspace_recovery_text.py --config configs/acquisition/global-expansion-20261024/cgspace-continuation-text-pdf-20261027.json --run-id global-cgspace-continuation-text-pdf-20261027-01`，完成212份TEXT、193关联PDF，9份TEXT无成功PDF，非版面正确性证明；原PDF超时失败保留。
- `PYTHONPATH=src python -m unittest discover -s tests -v`：528通过，日志本轮interim `_tests.log`。
- `GET http://127.0.0.1:8767/api/global-index`及`/api/acquisition`实际读取，旧统一索引ready，29来源族可见；新增原件持续追加登记。保存观察结果于本轮interim，Git仅保留汇总。

失败与纠正：过时英国browse路径404，按官方taxon API改用现行路径成功；政策原件登记第一次缺PYTHONPATH在import时退出、未写入，重跑成功。澳洲两个robots403后不绕过；MPI为web工具403，尚未证明本机源站访问/逐篇许可。没有新增费用、外部教师调用或公开上传。

归档/验证：本轮新建同名immutable session，通过cli record/verify-all保存本文、报告、配置与汇总审核；最终暂存检查、根目录白名单、凭据扫描及SSH推送结果以本轮执行返回和Git历史为准。`docs/application/`及`docs/申请书.doc`为用户材料，不暂存。保留活动批次及历史中断批次的未跟踪目录，不冒称全工作区干净。
