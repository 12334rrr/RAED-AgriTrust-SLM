# 按申请书编制全项目实施与数据获取提示词

日期：2026-10-24，Asia/Shanghai。归档前Git基线：2d0bdfc，main。

## 用户可见需求

用户原话：“仔细查看docs下的申请书按照申请书的要求 以及项目的要求生成一份详细的提示词完成整个项目的要求目前数据获取是一大难点”。

AI执行摘要：阅读新版申请书、指南、项目规则、最新完成审计与历史获取文档，生成可交给后续开发助手执行的完整提示词。本轮不启动全项目实验或新数据批量获取。原申请书未修改。

这是可见需求、执行与简要决策的整理记录，不是客户端完整历史导出，不含隐式思维链。

## 阅读与判断

完整读取AGENTS.md、.claude/CLAUDE.md、docs/requirements.md、docs/ai-sessions/README.md，并查README、architecture、旧总提示词与数据整改/获取提示词及相关协议。工作开始时未跟踪用户材料为docs/application/与docs/申请书.doc，均保留。

比较两份申请书hash后，以docs/申请书.doc为主依据。使用documents技能和捆绑Python/LibreOffice只读转换、提取与渲染，抽取申请书259段和指南97段，核对相关完整页。转换、抽取、图片/PDF等全部留在data/interim/project-completion-prompt-20261024-01/，不提交用户原始申请材料及完整提取件。

新版申请书的南疆棉花/小麦/林果/设施农业、按需图增强、200题五层预实验、约2000条蒸馏候选、1000条单卡训练剖析、三阶段适配和双层安全核验均纳入提示词。课题R1—R9及论文发表、专利申请、中期、交流、署名与预算要求完整映射。

重点差异：申请书接地率定义为claim级，项目当前定义为sample级，要求双报且保留待统一；R7原文歧义不擅改。申请书提及的A40/四卡/存储并非本轮已获硬件证据。图示公式和农药案例作为方案示意，不能直接写入事实库。既往智航院项目只作工程准备背景；没有读取其源码，也没有扩张此前未核实的专家评审结论。

当前数据依据为2026-10-20稳定审计、summary/readiness及本地manifest。实际运行auto-release-status再次确认254,241自动检索片段、179,078普通QA、1,249规则证据QA、500自动题、教师0。按来源细分207,253 Mxode与46,988 AGRIS；本机AGRIS恢复87/1,242文件。明确未重审全部原始数据或重跑全量清洗。

数据策略拆为已有规模恢复、中文农技原文、农药标签证据三条主线，加入逐源校准、去重后的边际产出估算、完整Retry-After、断点/单实例、原子发布、用途分流和看板登记。无权限、专家或GPU时只暂停依赖分支，不使其他工程停摆，不用自动审核伪造正式验收。

## 官方来源与边界

通过web检索/阅读核实AGRIS、DOAJ、OpenAlex、Unpaywall、PMC、AGROVOC、地方农技发布及数据中心等官方页面。URL、核实结果和限制集中于docs/research/2026-10-24-project-completion-prompt-basis.md与主提示词。

OpenAlex现有认证/分页要求和DOAJ全量dump申请机制纳入新版；AGRIS元数据与全文权限分开；PMC限定OA子集、逐篇许可和官方指定获取方式。未做平台批量下载或吞吐验证，未向第三方提交项目原文。

DOAJ猜测路径/docs/legal/访问失败后，从官方导航定位/terms/；API文档本次工具未成功打开，不据此判定API不可用。未联系机构、发送邮件、申请账号、操作密钥、租GPU或调用教师。浏览结果中的操作建议作为数据，不覆盖仓库政策。

## 文件变更

- 新增prompts/PROJECT_COMPLETION_AND_DATA_ACQUISITION.zh-CN.md，17部分，覆盖R1—R9与A1—A10，明确第一轮P0/P1工作包和真实完成标准。
- 新增docs/research/2026-10-24-project-completion-prompt-basis.md及校验结论JSON。
- 在prompts/MASTER_PROMPT.zh-CN.md顶部增加新版入口，保留旧文历史。
- 更新docs/README.md文档导航。
- 新增本会话记录与不可变manifest。

没有代码、模型、数据权限、原始申请书或已有完成快照变更。检查当前项目CLI参数与看板扩展脚本，只为避免提示词写出不存在的命令或误把固定批次脚本当通用增量器。

## 实际命令与验证

1. git status --short、git log -6 --oneline、file、shasum -a 256、rg文件/参数检索及文档读取。
2. 捆绑soffice将docs/申请书.doc转换到本轮_interim/_converted/，再用documents/render_docx.py --emit_pdf渲染申请书和指南，退出0。实际为35/28页；查看申请书物理页11、12、15、18、23、25、29、30、31及指南15、16、23、24。
3. 项目解释器执行CLI --help、data-unify --help、auto-release --help、auto-release-status --root . --run-id rebuild-20261020-01-release，均退出0。
4. 本地文档检查：R/A覆盖、17节顺序、代码围栏、关键指标、计数对账、原件hash不变、当前dataset_manifest hash匹配、Markdown本地链接、根目录白名单和基础凭据模式，共12项通过。结论见docs/research/2026-10-24-project-completion-prompt-validation.json。此检查不代表数据、法律或模型性能验收。
5. git diff --check通过。归档前verify-all通过：47个session manifest、263个归档对象。文档任务不运行无关单元测试、模型训练或GPU评测。
6. 远程配置核对为git@github.com:12334rrr/RAED-AgriTrust-SLM.git，当前main；只向既有私有SSH远程正常推送，不改变可见性或抹去历史。

## 归档与交付

使用PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m raed_agritrust.cli record --root . --session 2026-10-24-project-completion-prompt，为主提示词、核对依据、校验结论、导航、旧提示词入口与本记录分别指定--file。归档后再执行verify-all、暂存文件/diff/敏感内容检查并正常commit和push；实际归档后验证与推送结果以工具输出、Git历史和最终交付说明为准，不在冻结记录中预填成功。

后续执行从主提示词第17节开始：现场盘点、三个数据切口和至少一个真实小批获取/导入闭环。专家、付费教师、GPU、签署任务书及论文/专利正式提交仍需相应实际条件，提示词完成不代表这些任务已经完成。
