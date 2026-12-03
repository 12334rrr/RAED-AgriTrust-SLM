# AGRIS DOI 联结官方 PMC 版本并实跑首批原件

延续用户要求持续完成全量数据准备的 active 目标。基线 `0f23320`。记录本轮可见决策和真实执行，不包含完整聊天导出。保持原始数据登记在本机。

- 复查 [PMC 官方标识符 FTP 服务](https://pmc.ncbi.nlm.nih.gov/tools/ftp/)、[ID 转换接口](https://pmc.ncbi.nlm.nih.gov/tools/id-converter-api/)和[官方 S3 取件说明](https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/)。采用保留的公开 gzip 标识符快照在本机做精确联结。实际 HEAD 返回 2026-12-02 10:04:27 GMT、259,489,872 字节，按冻结 0 费用 acquisition plan 下载，HTTP 200，gzip 完整性和原件 SHA 核对通过，已登记到原始数据看板。真实响应及 DOI 列表未放入 Git。
- `scripts/locate_agris_pmc_originals.py --routing agris-doi-preparation-leakage-pmc-w016 --run-id agris-pmc-discovery-20261203-01` 扫描 12,668,611 条 PMC 官方标识符映射记录。对 102,776 个独立 DOI，2,486 有已冻结且未在原采集队列的 S3 版本；1,745 已归档或原队列覆盖；430 需新版库存或逐版本补证；98,115 在本次标识符快照未匹配。全量重载 DOI 决策与报告相符，20 个输入和 3 个输出绑定检查通过。未发出 DOI 查询请求，未由命中推定全文授权。
- 实跑 `scripts/run_agris_pmc_originals.py --discovery agris-pmc-discovery-20261203-01 --run-id agris-pmc-originals-20261203-p01 --batch 1`。复现固定成员顺序，首批 24 份元数据全部获取，DOI 与发现源逐项一致。15 篇进入 JATS 下载，14 篇经验证可规范化，1 篇发生三次传输失败并保留原队列。其余 9 篇在上游选择环节排除。初始检索快照有 460 条候选，实测物理索引成员全覆盖。逐篇许可消费者首次拒绝绝对台账路径，改为其所需的仓库相对路径，并保留原件和已获阶段产物，从许可环节重新执行。统一入口落地 `agris-pmc-originals-20261203-p01-licensed-index`，12 篇通过逐篇许可和范围规则，保留 291 条本地研究候选（CC BY 4.0 为 278 条，CC BY 3.0 为 13 条），190 条隔离。候选语料 SHA 验证通过，物理索引成员全覆盖。后续需要全局拆分与语义复核。
- 为恢复 80 GiB 磁盘保护线，按原内容 SHA、路径、时间与权限无损压缩 128 个历史索引分片，释放 3,101,347,840 字节，日志 `data/interim/resume-preparation-20261202-01/_storage-cpt-dec03.log`。已见第 22 波采集与 R3 原工作者继续运行。统一入口更新为进程 9020。
- 实跑 `scripts/publish_unified_candidate_data.py verify --snapshot unified-candidates-c9b449ea3842f5c02e9d`，四类已发布候选数量为 1,141、861、2,490、545，R4 内含 143 道历史农药题。3,270 个来源族，来源族及规范化问题跨拆分冲突均为零。此数与 AGRIS 发现候选或新原件检查分别记账。未新增 DeepSeek 费用。

全套验证使用 `NO_PROXY=localhost,127.0.0.1,::1 no_proxy=localhost,127.0.0.1,::1 PYTHONNOUSERSITE=1 PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests`。实测 1,092 项通过，覆盖 DOI 精确匹配、冲突保留和最高数值版本选择。完整质量目标与独立校准仍未完成。
