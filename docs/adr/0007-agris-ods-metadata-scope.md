# ADR-0007 AGRIS ODS按具体包版本核验元数据范围

日期：2026-10-25。状态：已采纳处理方式，数据放行仍待逐记录运行。继承ADR-0006自动审核协议，不引入新人工签认、不修改冻结v1结果。

当前FAO专门的[ODS页面](https://www.fao.org/agris/agris-ods)及[2024年发布说明](https://aims.fao.org/index.php/news/fao-releases-agris-open-data-set-enhance-global-access-agricultural-knowledge)明确CC BY4.0；[一般下载页面](https://www.fao.org/agris/download)仍为CC BY3.0 IGO。它们不是可互换的快照，不无依据宣布旧页面失效。本次已取得的982个XML包头实际逐个同时含CC-BY-4.0、对应许可URI及metadata可复用声明；具体包版本证据和官方专门ODS说明一致。

按包哈希、数据集头、官方页面快照及字段范围形成自动来源依据，而不是把标题/描述字段永远等同第三方全文。AGRIS官方提供者说明把Description/abstract列为元数据属性，但许可不自动覆盖其链接指向的出版物全文、图像、附件或模型生成答案。

采取分层判定：源包元数据许可 → 记录内异常/相冲突声明 → 纯题录与实质摘要区分 → 语言/主题/风险质量 → 全局来源族/去重/冻结拆分 → v2逐用途消费。只有实质摘要内容通过这些检查，才能在明确研究摘要范围内进入对应自动出口；题录仅作发现，不计R1。元数据index许可不推导train、distill、redistribute或external_teacher自动允许。

源层证据见`data/manifests/global-agris-metadata-scope-20261025-01/evidence.json`。它尚不是已执行的逐记录v2许可台账或索引发布，不能把982个包头通过写成全量摘要已合格。规范化已按整个已验证输入批次启动；后续使用新版本sidecar检查具体记录，不覆盖旧资格或伪造专家依据。

另外172个同URL返回的字节不满足旧迁移哈希。原因尚不能唯一归结为上游更新或旧清单问题。旧失败保留；当前官方目录仍列这些分发，因此另建目标目录、运行ID和当前目录哈希绑定获取新快照。不能删除旧expected hash后冒充原版本恢复成功。
