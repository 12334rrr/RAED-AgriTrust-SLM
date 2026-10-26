# ADR-0008：保留实际许可版本的研究全文索引

日期：2026-10-26。状态：自动协议 v2 下的增量工程规则，非课题验收结论。

旧 PMC 全文入口只核对 CC BY 4.0。新入口逐篇处理已完成的规范快照，支持官方已核验的 CC BY 2.0、2.5、3.0、4.0 和 CC0 1.0，保留真实版本，不改写为 4.0。官方条款缓存的 URL、字节数和 SHA 见 `data/manifests/article-open-license-terms-20261026-01/evidence.json`。

## 核验和用途

- 原件必须通过获取计划的 MD5/字节及 JATS 校验；PMC 元数据 SHA、S3 对象键及校验和、开放状态、未撤稿状态、主文章身份须一致。规范记录的 source_hash 必须等于本轮审核原件 SHA。
- 主文章许可声明须只对应一个受支持的许可版本，与元数据许可族一致。多个/次级许可、数据专用/混合范围、NC/ND/SA、地区版和未知 URI 均隔离，后续只能建立新的、可验证的范围规则。
- 只发布研究、综述及 brief-report 的原始叙述文本。排除媒体、图注、表格及其交叠块。保存题名、作者、版权声明/权利人/年份、来源、DOI、精确许可和提取变更说明。
- 下载和本地索引用途逐篇审核；train、distill、redistribute、external_teacher 保持 unknown。没有教师调用、上传、付费或训练。
- 原有质量、拆分、测试隔离和高风险门禁继续执行；补充整篇农药/施用条件检查。质量和事实准确性尚未独立校准，不计 formal_R1。

## 版本与消费

新入口为 `scripts/release_licensed_articles.py`。使用全新的 output ID、配置和完成的原快照；旧发布不修改。记录输入 DB、实现、配置、计划、条款及语料哈希，并核对实际 SQLite 索引 ID 全覆盖后才原子发布 consumption。

新 consumption 使用 `acquisition-index-release-v2`，通过 `supersedes`、相同 base_run 和旧 corpus SHA 绑定被替换版本；报告保留/新纳入/移出数量。看板保留历史并明确标记被替换版本。不能把替换前后数量相加，不能用新纳入量直接声称全库净增。

冻结其他语料的文本精确去重和已观察到的来源族拆分冲突仍执行；尚未证明跨全库语义近重复与翻译去重的召回率。自动索引、候选数据、合格 R1 和课题验收分别报告。

## 官方依据

CC BY 的复制/改编许可附带对应版本的署名、通知和许可要求；CC0 的权利放弃及兜底许可亦有范围限制。本文只记录本地逐篇索引规则，不将公开可访问解释为任意用途许可。

- https://creativecommons.org/licenses/by/2.0/legalcode
- https://creativecommons.org/licenses/by/2.5/legalcode
- https://creativecommons.org/licenses/by/3.0/legalcode
- https://creativecommons.org/licenses/by/4.0/legalcode
- https://creativecommons.org/publicdomain/zero/1.0/legalcode
