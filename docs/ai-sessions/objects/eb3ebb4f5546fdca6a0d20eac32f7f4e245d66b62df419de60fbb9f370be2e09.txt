# R2 官方程序原文和主题定向补证

继续执行用户要求的完整数据基础准备目标，保持 active。上一轮有进展，完成 R1 新来源准入并发布 512 道 R4 候选。当前基线 `9aa4adb`。重新核对项目规则、课题要求、冻结问题范围、本地许可材料和后台真实进程。此文是可见工作与验证的摘要。

- [HSE 许可说明](https://www.hse.gov.uk/help/copyright.htm)、[英国国家档案馆 OGL 3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/) 和所选 [HSE 标签说明](https://www.hse.gov.uk/pesticides/using-pesticides/general/understanding-the-product-label.htm)、[登记指南](https://www.hse.gov.uk/pesticides/databases/new-pesticides-register-database-user-guide.htm)、[授权有效期](https://www.hse.gov.uk/pesticides/applicant-guide/what-happens-after-an-application-is-processed.htm) 为本轮新增第一方公开来源。公共获取队列实际收到 13 个 HTTP 200，11 个程序页面及 2 个许可证据均验哈希并登记原始看板。复核 13 个原件的路径、字节数、时间戳与 SHA。所有来源请求只包含公开原件网址。
- `scripts/acquire_r2_hse_procedures.py --publish` 已实跑并回读原接收状态。生成 `data/processed/r2-procedure-evidence/r2-hse-procedures-20261123-01`。从官方正文产生 38 个可复查片段，dev 20、test 18。真实物理索引分别试检返回 3 个条目。两分区原件来源族互斥，独立检查新库两分区之间以及冻结基线的精确文本与已测词法近重复。用程序主题定位 16 道缺证题的 21 个候选配对。授权说明仅核准本地评测程序资料范围，产品匹配、现行许可和可答性未得证，未作模型外发或正式检索标注。证据配对仅作为研究审核输入。
- `scripts/run_r2_focused_pmc_review.py` 新建并实际启动，复用第 11 波冻结拆分审计，既有证据/旧配对去重，按作物、拉丁属名及咨询主题在 15,156 段原文中补非农药证据。54 道普通缺证题中 50 道找到 165 新配对，分区 51/114。审核原件许可后 163 对进入双轮 Codex，2 对隔离。已实收 48 对，4 对得到部分支持，42 对为无相关、2 对判定未达成一致。4 道暂缺新结果的题号落盘。盲审不读搜索分数。终态会合并既有三个 R2 池并刷新按题缺口。
- R4 真实终态审核 160/160 段，新增 83 道。纠正后的发布器自动在旧进程退出后接管，未修改冻结的旧构建代码与旧输入。终态共 545 道候选，含 402 道一般研究题、143 道历史英国农药公告题，215 个来源族，四个幻觉维度。用 `scripts/publish_unified_candidate_data.py verify --snapshot unified-candidates-cecc4f987795793b9c9b` 独立验证四类 314、702、1,692、545 条，2,137 个来源族，源族与规范化问题跨拆分冲突均为零。正式 R4 金标待验证。
- 实际核对 R3 监督进程重新启动工作者，仍从 1,708 条模型支持候选的旧断点接续。PMC 第 14 波已获得 296 个验证元数据且进程仍在下载。统一入口添加两个 R2 任务，保留健康工作进程，待审结果持续落盘。模型使用订阅，未新增按量付款。

完整测试命令 `NO_PROXY=localhost,127.0.0.1,::1 no_proxy=localhost,127.0.0.1,::1 PYTHONNOUSERSITE=1 PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests` 的 1,082 项通过。新增两条测试验证正文定位排除导航及侧栏、冻结精确文本跨拆分阻断。原件、报告原始行、回执和索引只留本机。R1 百万和 R3 两万规模、R2 正式命中指标、R3 独立接地度和 R4 正式题目资格仍待验证。
