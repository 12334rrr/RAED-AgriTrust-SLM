# 全库关系审计与空白去重整改

日期2026-10-27 Asia/Shanghai；基线`200a36b`。本轮可见持续请求摘要：继续国际农业数据获取及百万合格数据目标，恢复可执行队列，不用候选/工程量替代正式验收。本轮没有新的澄清或付费/教师/公开发布授权。记录范围为可见执行摘要及结果，未取得客户端完整聊天导出，不保存隐式思维链。

前一轮分类progress。本轮实际确认12批统一索引已完成和激活，716,940物理片段；中英文各返回5项并核对来源字段。全库词面审计实际扫描716,940条，产生6,598关系/174潜在跨拆分簇/795片段；独立重算全部关系并核对全部侧表来源身份。进一步发现429条纯空白表现重复，NFC/全部空白比较下716,511种，不再把物理量说成全部规范化唯一量。已按新配置启动空白比较/完整冻结来源族冲突闭包重建，原索引保留服务，未提前激活或删除不同事实。

真实新增数据：AGRIS原生产PID已退出且18,447条补充自动索引完成，本轮另启原XML独立审计并通过：10,463父记录、71原包、18,447片段及实际索引ID一致；另起13批合并运行，不改原配置、不提前把补充与当前总量相加。CGSpace第3窗227资产、106成功PDF/4失败/3490页隔离，117TEXT。英国检查点699份投影、680正文、1错误，后续继续。212份CGSpace原TEXT SHA复核后记录正文许可URI诊断，未以目录/URI自动放行用途。

主要实际入口（标准本机Python环境，PYTHONPATH=src）：

- `scripts/audit_global_near_duplicates.py --config configs/acquisition/global-expansion-20261024/global-lexical-near-20261027.json --run-id global-lexical-near-20261027-01 --max-hours 24`：完成；短文本2,079单列，候选7,113对，关系6,598。模块/配置/输入SHA在运行前后匹配，明细留本机。
- 本轮interim `_audit_relations.py`、`_audit_member_sources.py`：全部边Jaccard重算及716,940条ID/来源族/分组/split核对通过，发现更严格空白比较差距；正式语义召回/事实质量仍未测。
- `scripts/consolidate_indexes.py --config configs/acquisition/global-expansion-20261024/consolidated-canonical-index-20261027.json --run-id global-consolidated-canonical-20261027-01-index`：已启动，实际PID见本轮`_canonical-process.json`；仅完成后才可审核/计数，随后独立审核全部输入/输出/来源/跨度及实际BM25/lookup ID并通过，已激活716,408片段的新索引（完整新空白去重437行、冲突闭包隔离103种文本），原索引保留历史。
- `scripts/run_licensed_pmc_waves.py --config configs/acquisition/global-expansion-20261024/licensed-pmc-continuation-20261027.json --run-id global-licensed-pmc-followup-20261027-01 --max-hours 24`：已启动，等待实际持有OS控制租约的上游第12波；不重启活进程、不覆盖部分输出、不发明授权或假装186波完成。
- 本轮interim `_audit_access_agris.py`：在真实新增18,447完成后启动独立XML遍历/原件SHA/span/全ID核对；以实际终态报告为准，不把启动当通过。
- `python -m unittest discover -s tests -v`最终541通过。首次新审计小测试出现未关闭文件ResourceWarning，在正式原生运行前改为with并复测；旧不存在路径及zsh空glob的只读发现命令更正后继续，无数据变更。宽泛rg匹配过压缩静态JS，改用限定Python文件/精确路径，未复制上游代码。

来源：原作者[SimHash论文研究页](https://research.google/pubs/detecting-near-duplicates-for-web-crawling/)及[WWW 2007论文](https://doi.org/10.1145/1242572.1242592)仅作为方法依据；自行标准库实现，未引入外部依赖。授权/分层继承ADR-0006/0007/0010；新增边界见ADR-0011/0012。R1/R2/R3/R4均未验收，R3合格教师生成仍0，未新增人工签字、付费/教师调用或公开上传。

验证、原件冻结前缀、已知进程观测及未完成项见 `docs/research/global-near-duplicate-20261027-01/`。根目录、暂存内容及凭据检查通过后建立新的immutable manifest，正常SSH commit/push；结果以工具返回和Git历史为准。原始材料/索引/隔离文本不进Git；`docs/application/`、`docs/申请书.doc`及其他活动批次未跟踪目录不暂存，不宣称工作区全部干净。

本轮后续故障恢复：原PMC上游第12波因1份JATS无body而终态exit1，原许可观察器依实际租约停止。新增逐资产verified/spec/SHA/body预检，991份有效原件复用规范化，1份无body隔离，旧失败不重写；新body-v2逐篇许可版本实际发布14,929片段并另做独立原文审核。新公开ID控制器（prefix global-pmc-continuation-20261027）及许可观察器已启动，170,239个剩余发现ID尚不算取得。原传输时间以attempt/预检at为准，不把旧库存/台账日期冒充新获取时间。新增预检测试及真实队列夹具更新后最终541通过；曾1次测试FakeQueue缺objects报错、1次独立审核漏PYTHONPATH导入退出，分别正确补夹具及设标准环境重跑，不放松生产门禁。

新AGRIS合并配置`consolidated-canonical-supplement-20261027.json`冻结13批并启动`global-consolidated-supplement-20261027-01-index`；当前未完成审核不计入716,408。完整百万目标仍active，R1/R2/R3/R4未验收。

末次独立审核已完成：PMC恢复14,929片段/603篇原文全span/实际索引ID通过，AGRIS18,447/10,463父记录/71原包通过；新当前716,408的选择/完整冲突闭包/BM25/lookup全ID独立复核并激活。实际API中英文各5项，不是独立Hit@5。新增两批不与当前数量提前混加。
