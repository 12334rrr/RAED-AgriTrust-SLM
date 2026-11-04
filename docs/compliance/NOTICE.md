# 权利与第三方材料

本仓库当前为私有研究项目。项目自有代码尚未选择对外开源许可证，不因提交 GitHub 自动授予公众使用权。取得权利人的明确授权后，再通过 ADR 决定商业分发和开源许可。

`docs/source/research-topics.docx` 为用户提供的课题材料，仅用于本项目内部研究与需求溯源；其他课题内容不构成本项目需求。原文 SHA-256：`f49cce993d10dbafd48b224e5875ef6897fd36c9c488b07960b6d7dc366c5f57`。不得将其作为开放数据再发布。

本轮基础工具代码为本仓库新写，未复制第三方 RAG 实现。调研文档中提到的开源项目仅为候选，不代表已安装、集成或获得数据/模型授权。后续实际采用前，在 `docs/compliance/dependencies.csv` 登记准确版本、上游提交、许可证、NOTICE 要求、修改路径及使用方式；源码与模型权重分别核验。

对外分发前生成包含传递依赖的 SBOM，随包保留适用许可证及归属声明。不存在“私有仓库即免除许可证义务”的例外。无许可证或授权不明的代码、数据和权重不得默认为可商用。

全量数据管线复用本机安装的 Apache Arrow / pyarrow 21.0.0，采用其公开 `ParquetFile.iter_batches` API；没有复制库源码、安装新包或将二进制分发进 Git。若后续分发运行时，应随包保留该版本 LICENSE、NOTICE 和附带第三方声明。训练适配器只采用 TRL 0.23.1 的公开 messages 数据格式，没有复制训练代码或安装/执行 TRL。对应版本与官方来源登记在 dependencies.csv。

本地数据看板包含未修改的 Apache ECharts 6.1.0 浏览器 bundle，上游提交 `c5a48f5f97d23e5379720870b8444cd05b50ffb4`。文件位于 `src/raed_agritrust/dashboard/static/vendor/`，随附上游 `LICENSE.echarts.txt`、`NOTICE.echarts.txt` 与嵌入 d3 代码所需的 `LICENSE.d3.txt`。精确下载地址、npm 包 SHA-512 完整性值与各文件 SHA-256 见该目录 `provenance.json`。仅使用本地静态资源，没有运行时 CDN 或外部数据发送。

PDF原件定位解析可选调用本机已存在的pypdf 6.10.0（BSD-3-Clause）隔离进程；不复制库源码或二进制，不安装新依赖，不改变基础零依赖测试路径。解析器版本、包源码树哈希与运行时路径绑定到每批输入。若将来分发该运行时，须保留对应版本版权、许可和免责声明；具体文本位置、表格与OCR质量按实际测量报告。

World Bank公开JSON来源可选调用既有`/usr/bin/curl` 8.7.1，逐计划固定二进制SHA和版本；不是新安装或随仓库分发的二进制。上游采用curl专用许可（受MIT/X启发但不等同MIT），准确版本、官方发布/许可来源见dependencies.csv。该传输保持HTTPS证书验证，禁用curlrc，不带身份认证、不跟随重定向，沿用本项目原有下载权利、拒绝访问、重试及原件登记门禁；不作为绕过401/403的后备通道。以后分发包含curl的运行时须另行随附适用版权及许可文本。


## Poppler 26.05.0（可选本地只读渲染工具）

本轮使用Codex既有bundle26.1025.11240中的独立pdfinfo/pdftoppm命令；官方26.05.0源码归档、COPYING及pdftoppm头部声明已核验为GPL v2或以后版本。源码、二进制未纳入本仓库分发；使用位置为本地PDF页面检查，非项目Python链接组件。来源：https://poppler.freedesktop.org/poppler-26.05.0.tar.xz；源码/文件hash及运行包版本见本轮poppler-source-review.json。PDF内容自己的许可与工具许可分别管理。

维基语法解析可选使用 mwparserfromhell 0.7.2（MIT），2026-10-28从官方PyPI获取与当前cp313/macOS arm64兼容的wheel，逐包核对PyPI SHA及包内LICENSE后仅安装到被忽略的data/interim隔离运行时。未复制上游实现或将软件源码/二进制纳入Git；新写适配器调用其公开AST API，不执行模板、Lua或外链。运行时与各代码文件哈希已固定；若以后分发该运行时，必须保留其版权、许可及免责声明。解析器许可不替代Wikipedia文本的CC BY-SA、署名、例外及用途审核。版本和官方来源见dependencies.csv及parser-provenance.json。


本地AGROVOC完整定义训练出口 `agrovoc-definition-training-20261104-02` 使用FAO六语种thesaurus许可中的en/zh范围（CC BY 3.0 IGO），只放行逐条低风险、明确FAO出处的完整定义；纯词项、第三方/联合出处和其他未知用途未放行。每条训练内容保留FAO与原始出处、许可链接、改动及不背书说明。没有FAO标志、没有公开发布数据或模型；精确许可快照、哈希和用途范围见本轮rights-report与[使用说明](../data/agrovoc-training.zh-CN.md)。

本地PMC完整段落训练出口 `pmc-paragraph-cpt-20261104-06` 仅包含逐篇原始JATS主许可、官方元数据校验和与原件SHA一致的CC BY 4.0叙述文本；本机train/index用途独立判定，不把旧index权限扩散为训练/外部教师/再分发许可。每条导出保留原作者、版权、来源、许可与抽取说明。表格/媒体及未解决的数学表示等范围单列隔离，不猜写指数或单位，不用本出口冒称事实/专家/R1–R4验收。数据及原件只留本机，详见[正文使用说明](../data/paragraph-cpt.zh-CN.md)。
