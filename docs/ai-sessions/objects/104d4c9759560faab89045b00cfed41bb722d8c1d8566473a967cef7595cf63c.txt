# 2026-11-04 落实首批可直接使用的训练数据

## 可见用户请求和范围

用户原话：“可是之前 就已经让你将目前的数据整理出一部分可以通过可以实际使用的数据了”。延续完整数据目标及本机数据优先范围；不是仅询问0的原因，也不是要求新增专家表或完整学生系统训练。可见回应承认此前只做阅读和筛查、未交付可训练出口的实施偏差，随后实际构建并交付。

本记录为可见交互/执行摘要，不是客户端正式全历史导出，不含隐式思维链。初始Git干净，HEAD d73cff2，既定private SSH remote未变。读共享政策、课题要求、README/架构既有上下文、会话协议、当前资格源码/统计、完整数据提示词的相关要求、ADR0006及无新增人工自动路线；明确既有自动路线允许确定规则的普通低风险源文出口。原R1严格清单和旧结论保留，不伪造质量审核身份。

## 实际数据工作

完整扫描当前12,262条阅读记录定位预先冻结24个定义关系；23个源chunk、21篇来源接受实际许可和原件核对，最终23组关系来自20篇论文、22个源chunk。1条SSI定义因保守否定限定规则隔离，不指称原文已被证实错误。其他阅读成员不在本批声明范围，没有全部升级为训练合格。

每篇重跑已有article_basis的原件/官方元数据校验和、单一主许可/准确版本、JATS身份和撤稿元数据检查；重核CC BY4实际授权及CC官方AI训练署名指导，只新增本机原始叙述文本train用途。21份实际许可声明另作逐份冲突/AI特定条款复查，发现0项，结果只适用于本批21份，不宣称覆盖未来未知来源。没有沿用旧legacy AGRIS许可版本冲突的train=yes。不扩展蒸馏、外部教师、数据/模型再分发，未修改旧台账。

原文父哈希、doc_version、字符位置、来源族、train和冻结评测族排除逐条回放；每条答案是完整定义原句并限定来源，问题由固定术语模板构造。正文/源context保留作者、出处、许可、改动说明。每条三关检查完整引用、主体/条件/版本一致、格式/用途/split/风险，不使用相似度或AI自评代替源文关系。

实际导出23条知识、23条证据QA、23条messages，是同一23组的不同视图，不能相加为69条。定义跨度无重叠、问题/知识ID唯一。所有本批输入关系有终态，无新增人工审核依赖；人工/专家为false，教师生成0。

## 代码、运行和修订

新增source-bound-training-v1构建/核验器、CLI、训练消费者、真实索引、页面/API及ADR0026/使用指南。首个01非空运行保留；加强验收路径/实际索引文件绑定及报告声明核验前，先以 `2026-11-04-source-training-01-before-hardening` 独立归档生产源码/清单/报告。随后以02重建，当前活动入口 `data/manifests/active-source-bound-training.json`，23组保持一致，不覆盖旧数据。

以下均已运行，完整日志/探针位于 `data/interim/first-qualified-20261104-01/_*`，无根目录临时文件：

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/release_source_bound_training.py --root . --config configs/data/source-bound-training-20261104-01.json --run-id source-bound-training-20261104-02 --activate
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/consume_source_bound_training.py --root . --batch-size 8
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/consume_source_bound_training.py --root . --query rhizosphere
PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests -v
```

构建及全部源文/许可/三关/导出/真实索引回放退出0；加载器实际23条为8/8/7批，未执行模型训练。两个CLI帮助、页面Node语法检查通过；904项完整测试通过（6.877秒），新增10项覆盖非空阳性与改引用/主体/许可/split/危险上下文/假专家/原坐标、实际加载/索引、错误角色、文件变化、伪造计数和移用manifest。开发时consumer测试fixture误排除内部index/manifest，导致两项失败，已修正fixture并重新通过；没有删除断言、改正式输入或用fixture凑项目数据。

真实HTTP：摘要、10/10/3完整分页、单条源证据、rhizosphere检索200；旧view、外来sample ID、非法下载角色400；三种下载各23行，SHA与规范产物一致。GUI新建IAB tab3实际打开、查询、检查原文/许可/三关/messages、点击下载；下载messages与规范文件逐字节一致。最终页面已重新加载/截图并标为交付，不沿用前轮不可用浏览器结论。页面优化四列数量卡使正文更易查看，无外部CDN。最终服务PID37615，127.0.0.1:8767，原进程身份核对后才替换。

训练messages规范文件和本机下载均64,319字节/23行，SHA `a0bc83e09d8856f35d31b155a41e9c47b814312efbf50ec896fb27507fa4215d`。下载副本 `/Users/wangchunbo/Downloads/source-bound-training-20261104-02-messages-train.jsonl`；用户可从页面取得知识、问答、messages三个版本。模型/分词器尚未锁定，不宣称token预算、GPU适配或训练效果。

## 来源与隐私

官方新读取URL：`https://creativecommons.org/licenses/by/4.0/legalcode.en`、`https://creativecommons.org/using-cc-licensed-works-for-ai-training-2/`，缓存/哈希在本地 `_license-evidence.json` 及manifest输入；仅2份许可研究网页，不是新训练原始数据，无新raw数据集条目。20篇接纳论文均是本地已有，原件及当前raw清单不改。没有新库或模型依赖，没有付费API/教师/外发/GPU费用。没有将私有正文上传公共服务；训练JSONL、索引、源XML/父数据库、网页缓存、截图和日志留受控本地，Git只保留代码、配置、结论及绑定元数据。

## 实际完成范围与剩余

本批普通证据SFT已经可以读取、下载和交给本机训练器，状态ready，自动审核身份明确。它不是本项目专家签认、真实教师蒸馏或完整R1–R4验收。旧严格质量视图的0保持原证据语义，但不能再用它概括所有用途的可用数据。

23组英文定义规模和覆盖有限，无法代表完整农业模型训练集；总体事实正确率、语义重复召回和模型效果未测。全局原文候选仍802,956，派生定义不叠加凑百万；R2真实专家qrels 0/Hit@5及CI未测，R3真实正式蒸馏0/接地率及CI未测，R4当前460候选/4维/农药0/真实专家正式0。课题数据仍未全部完成。继续沿原件、明确许可和可核验关系扩大可用覆盖，疑难/高风险隔离；不能继续给普通自动路径设置无必要的人工关卡。

本轮对根目录、凭证形状、diff和暂存路径逐项核查，创建独立不可变会话manifest并verify-all；按既定SSH远程提交推送，实际提交锚点由本会话manifest的Git历史与本轮交付结果确定。
