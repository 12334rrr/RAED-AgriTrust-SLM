# 权利与第三方材料

本仓库当前为私有研究项目。项目自有代码尚未选择对外开源许可证，不因提交 GitHub 自动授予公众使用权。取得权利人的明确授权后，再通过 ADR 决定商业分发和开源许可。

`docs/source/research-topics.docx` 为用户提供的课题材料，仅用于本项目内部研究与需求溯源；其他课题内容不构成本项目需求。原文 SHA-256：`f49cce993d10dbafd48b224e5875ef6897fd36c9c488b07960b6d7dc366c5f57`。不得将其作为开放数据再发布。

本轮基础工具代码为本仓库新写，未复制第三方 RAG 实现。调研文档中提到的开源项目仅为候选，不代表已安装、集成或获得数据/模型授权。后续实际采用前，在 `docs/compliance/dependencies.csv` 登记准确版本、上游提交、许可证、NOTICE 要求、修改路径及使用方式；源码与模型权重分别核验。

对外分发前生成包含传递依赖的 SBOM，随包保留适用许可证及归属声明。不存在“私有仓库即免除许可证义务”的例外。无许可证或授权不明的代码、数据和权重不得默认为可商用。

全量数据管线复用本机安装的 Apache Arrow / pyarrow 21.0.0，采用其公开 `ParquetFile.iter_batches` API；没有复制库源码、安装新包或将二进制分发进 Git。若后续分发运行时，应随包保留该版本 LICENSE、NOTICE 和附带第三方声明。训练适配器只采用 TRL 0.23.1 的公开 messages 数据格式，没有复制训练代码或安装/执行 TRL。对应版本与官方来源登记在 dependencies.csv。

本地数据看板包含未修改的 Apache ECharts 6.1.0 浏览器 bundle，上游提交 `c5a48f5f97d23e5379720870b8444cd05b50ffb4`。文件位于 `src/raed_agritrust/dashboard/static/vendor/`，随附上游 `LICENSE.echarts.txt`、`NOTICE.echarts.txt` 与嵌入 d3 代码所需的 `LICENSE.d3.txt`。精确下载地址、npm 包 SHA-512 完整性值与各文件 SHA-256 见该目录 `provenance.json`。仅使用本地静态资源，没有运行时 CDN 或外部数据发送。
