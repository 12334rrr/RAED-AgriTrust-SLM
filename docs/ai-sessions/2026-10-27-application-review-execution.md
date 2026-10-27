# 申请书备份、全量审查与优化执行记录

日期：2026-10-27，Asia/Shanghai。基线提交：`74c4b318b08c5bbd3df35d9f4cc9cea76dc2438c`。运行编号：`application-review-20261027-02`。

## 可见需求与记录范围

用户原话节选：

> 请以科研项目评审与中文学术编辑的标准，对本仓库已经写好的农业项目申请书进行“原件备份—全文检查—实质优化—语言润色—版式核验”，实际交付完整修改文件，不要只给建议、提纲或示范段落。

> 原稿和备份均不覆盖、不删除；后续只修改工作副本。

AI摘要：用户在前轮提示词基础上，授权实际完成版本盘点、备份、整篇修改和核验；依本地指南及仓库证据保留事实边界，缺失身份、资源、预算审批和指标解释集中待确认。本记录仅保留本轮可见请求、主要决定、命令和结果；未取得客户端正式完整历史导出，不包含隐式思维链、申请书原文、身份资料或完整修改对照。

## 读取依据与版本决定

- 完整读取项目共享政策、需求台账、会话留存协议及ADR-0001，结合README、架构、数据整改提示词、近期相关会话和最新已核验稳定检查点。未启动采集、训练、付费生成或其他数据工程任务。
- 应用本地 documents 技能，读取其文档编辑、质量、审阅和修订规范；调用工作区依赖定位工具，使用捆绑Python、Node、LibreOffice及本地字体，不上传申请材料到第三方服务。
- 逐一盘点已填写DOC、历史DOC、整合DOCX、空白模板及2026本地指南。两个同名DOC哈希不同；比较封面、章节和正文后，以 `docs/申请书.doc` 作为主稿，其研究主体与较早稿一致，另含前期准备及工程实践内容。整合稿未核定的资源陈述不拼接入主稿。
- 先备份12个依赖文件，36551261字节，保留目录与文件名。备份清单、源文件与副本逐一核对；完成时12份原件及备份SHA-256均保持不变。主稿SHA-256为 `9331460871d8835b0d9bc972c3d9f90ff33fd0b38b3a2779f10896a66397c7cb`，历史DOC为 `56e690185c3d9fb13b419d8bf4332c1935ddf2ae1e7a1e588b186cedd7128420`。
- 通过本地LibreOffice可靠转换4份DOC，读取主稿全部259个非空原始段落、表格、图中文字和正式字段。主稿有9图、5表、4处分节；转换件没有脚注、尾注、文本框、原生公式或嵌入文件。原生DOC直出34页，转换基线35页；所有原始非空段落均可在原生PDF中定位，PDF提取差异仅涉及三个顿号与重复表头，不以页数相同作为保真依据。
- 使用2026指南“一般项目／课题1”，与历史课题编号区分；本轮未定位到同版发布方最终网页，地方文件仅作为用户提供的本地依据，最终受理要求待申请人核定。

## 完成的实质修改

- 保持原课题研究主线与正式模板，替换101个原段落，删除11段重复，增加目标验证对应表、必要论证及12条可追踪参考文献，保留原5表和4处分节。
- 对齐知识治理、条件化混合检索、按需图扩展、证据蒸馏三重过滤、学生训练、独立评测及农药规则；区分样本接地率与主张支持率、Hit@5与Recall@5、百分数与百分点、检测能力与幻觉发生情况。
- 所有指南数量和成果保持为拟验收目标；保留R7原句并明确待负责人解释。已有候选、工程索引、普通问答、规则样例与评测候选分别表述，没有写成正式百万合格知识、合格蒸馏、已训练模型或已完成单卡实测。
- 研究基础正向说明已有资料、工具与流程的支撑；历史试点与最新稳定检查点分列。稳定依据为 `docs/research/global-document-extension-20261027-01/checkpoint.json` 及其绑定审计，19批823616条仅称工程检索片段；核对审计SHA-256，未消费正在增长的队列或改变其他任务。
- 原预算为空，提出4万元建议分配并注明待申请人及财务核定；保留真实身份和签章字段，未编造履历、合作、设备、到账经费或个人贡献。
- 本地独立SVG重绘7幅图，保留2幅原位图；清除图像裁剪和浮动定位，统一连续图号与正文；去除未经核实的具体农药登记断言，进度图与正文阶段安排对齐。
- 修复封面/摘要跨页、空段、固定行高、图题跨页、属性继承及表格留白。全部页视觉检查完成，最终未变化页面用PNG字节哈希确认与已逐页打开的页面相同。

## 实际命令、验证与复现入口

全部一次性工作位于 `data/interim/application-review-20261027-02/`，交付及备份位于 `outputs/application-review/application-review-20261027-02/`；未在根目录生成临时文件。以下路径仅指向本地受控材料，不将正文或脚本内容纳入Git快照。

1. 使用 `git status --short`、`git log`、`git remote -v`、`rg`、`cat`、`sed`、Python ZIP/XML/SHA-256检查读取依据及版本。保留原有数据清单修改、锁文件、下载/统一化任务及未跟踪申请材料。
2. 使用捆绑LibreOffice离线转换DOC，入口及完整参数保存在 `_convert-*.log`、`_native-pdf.log` 和 `_converted.json`；原稿仅复制读取，修改只发生在工作副本。
3. 实际运行本地 `_figures.cjs`、`_build.py`、documents技能的 `render_docx.py`、`_validation.py`、`_reports.py`。最后一次渲染为 `_render-v9`；作者脚本、修改前后对照、渲染和原始内容全部本地留存。

```bash
/Users/wangchunbo/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node data/interim/application-review-20261027-02/_figures.cjs
/Users/wangchunbo/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 data/interim/application-review-20261027-02/_build.py
FONTCONFIG_FILE=/Users/wangchunbo/Code/RAED-AgriTrust-SLM/data/interim/application-review-20261027-02/_fonts.conf /Users/wangchunbo/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 /Users/wangchunbo/.codex/plugins/cache/openai-primary-runtime/documents/26.1025.11240/skills/documents/render_docx.py outputs/application-review/application-review-20261027-02/deliverables/申请书_优化润色稿.docx --output_dir data/interim/application-review-20261027-02/_render-v9 --emit_pdf
/Users/wangchunbo/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 data/interim/application-review-20261027-02/_validation.py
/Users/wangchunbo/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 data/interim/application-review-20261027-02/_reports.py
```

4. DOCX ZIP/XML及属性顺序通过，最终28页、9图、6表、4处分节、12条引用；240段不少于5字符的正文/表格文字在PDF回读无遗漏，页外字符0，全部9个图题与图像同页。短字段和金额另行检查。摘要327字符；立项依据正文733字符，含图1全部文字、图题及标题948字符，符合对应上限。预算分类合计4.00万元、父子项不重复，算术通过，审批未验证。
5. 最终28页均有逐页视觉检查及PNG哈希记录，未发现裁切、重叠、乱码、孤立图题或异常空白页。结论针对捆绑LibreOffice，未在Word/WPS另行重排测试。原稿、备份哈希及稳定审计哈希复核通过。
6. 曾因环境没有fitz模块而改用现有pypdf/pdfplumber，不额外安装；证据CLI一次未设置PYTHONPATH而报ModuleNotFoundError，立即改用 `PYTHONPATH=src` 重跑成功。归档前 `verify-all` 实际验证76个会话、644个对象。项目无代码改动，没有运行无关回归或训练验收。
7. 人工审阅待分享记录及清单，仅包含结论、路径、计数和哈希；原始DOC、完整优化稿、图表源码、个人材料、逐段差异与备份均不进Git。提交前另检查根目录白名单、diff、暂存路径和有限凭证模式。

## 公开来源及核对边界

联网仅使用公开题名、通用关键词和公开标识，未上传私有正文或个人信息。核对政策统计正文及文献元数据/相关方法摘要，未宣称完整复现论文实验。文献逐条核对范围写入本地审查报告。

- 2026年中央一号文件：[工信部刊载页](https://www.miit.gov.cn/xwfb/szyw/art/2026/art_0a88f403f18248909759917cef069a7b.html)。原教育部链接访问超时。
- “人工智能+”行动：[生态环境部刊载正文](https://www.mee.gov.cn/zcwj/gwywj/202508/t20250827_1126207.shtml)。政府网原链接403，改用官方刊载页。
- 智慧农业行动计划：[政府网农业农村部通知](https://app.www.gov.cn/govdata/gov/202410/27/521072/article.html)。
- 新疆2025统计公报：[自治区政府](https://www.xinjiang.gov.cn/xinjiang/tjgb/202607/2bb53ad182344d03a31714993ecd71af.shtml)。
- 2025棉花产量：[国家统计局](https://www.stats.gov.cn/sj/zxfb/202512/t20251226_1962156.html)。
- 喀什林果公开资料：[自治区林草局刊载、来源为喀什地区林草局](https://lcj.xinjiang.gov.cn/lcj/lcdt/202606/09f38da8206244e48c265cf5967b4fbf.shtml)。
- 原始论文页：[RAG](https://arxiv.org/abs/2005.11401)、[GraphRAG](https://arxiv.org/abs/2404.16130)、[QLoRA](https://arxiv.org/abs/2305.14314)、[RAFT](https://arxiv.org/abs/2403.10131)。
- [Crop GraphRAG期刊全文页](https://www.frontiersin.org/journals/plant-science/articles/10.3389/fpls.2025.1696872/full)：核对2026发表日期与卷16/DOI的2025标识。
- [农业农村部规章修改决定](https://fgs.moa.gov.cn/flfg/202508/t20250801_6476248.htm)：相关2026施行内容不代替逐产品登记标签核验。

## 交付、未决项与归档

交付6个完整文件：优化DOCX及对应PDF、审查与修改说明、逐段修改对照、待确认事项、核验记录。另有12份备份及备份清单。路径、字节数、最终哈希和摘要核验结果见 `docs/research/application-review-20261027-02/delivery-manifest.json`；正文与报告仅在该清单指向的本地outputs中。

仍需申请人确认身份履历及成员、校内联系人、预算及分期资金安排、算力专家支持、原工程实践的个人贡献与可引用范围、2026正式指南、R7指标解释及签章。因此交付物为完整优化润色稿，不能宣称已经具备全部提交条件。常规语言结构及版式修改已完成，不以待确认表代替正文修改。

本记录冻结后按下列命令创建新的不可变manifest并核验；后续暂存审阅、提交与SSH推送的实际结果写入本地 `outputs/application-review/application-review-20261027-02/delivery-receipt.json`，未执行项目不记录为成功。只归档本记录及脱敏交付清单，不归档原件、完整修改文件、备份或个人资料。

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m raed_agritrust.cli record --root . --session 2026-10-27-application-review-execution --file docs/ai-sessions/2026-10-27-application-review-execution.md --file docs/research/application-review-20261027-02/delivery-manifest.json
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m raed_agritrust.cli verify-all --root .
```
