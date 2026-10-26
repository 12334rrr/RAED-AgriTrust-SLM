# ADR-0010：冻结统一索引与访问状态分离

日期2026-10-26，沿用自动协议v2。统一视图不升级来源许可、质量或正式验收状态。

对11份已发布语料绑定consumption及语料SHA，拒绝把被替换版本同时加入；精确文本、来源族和既有分组跨split冲突均隔离，不重新划分冻结split。精确重复只保留第一份规范记录，其他来源/ID留duplicate_links；旧子库不修改。111条旧导出缺少原件字段，仅依据其冻结规范数据库和原文件SHA恢复，原ID、文本、用途与许可字段保持。

统一语料、压缩SQLite lookup和32个BM25分片实际消费同一ID集。独立审计重算输入并集、全部文本/span长度和关键来源/用途字段，核对lookup与实际索引IDs。查询从明确激活指针读取；看板将统一视图与子库分开解释，禁止相加。普通QA显示未核验，不将工程检索称为咨询答案、独立Hit@5或百万合格知识。

AGRIS另建新配置处理DC rights的确切信息性值：info:eu-repo/semantics/openAccess及COAR http://purl.org/coar/access_right/c_abf2。依据OpenAIRE将Access Level和License Condition列为不同语义，COAR将该URI定义为访问状态。它们本身不产生任何使用授权；仍依赖已核验的独立AGRIS数据集/字段CC BY4许可、包SHA和逐摘要质量规则。旧配置键compatible_record_licenses沿用实现名称，本次加入的信息值不是新许可证，单独记录informational_access_markers和官方缓存SHA。

仅接纳两个精确值的兼容性，不删除其他版权/NC/ND/SA/closed/restricted/embargoed或未知声明；缺独立元数据许可仍隔离。训练、蒸馏、再分发及外部教师用途仍unknown。新增准入仅作为排除全部既有语料后的补充版本，发布完成前不计数量。

官方依据：

- https://guidelines.openaire.eu/en/latest/literature/field_accesslevel.html
- https://guidelines.openaire.eu/en/latest/literature/field_licensecondition.html
- https://vocabularies.coar-repositories.org/access_rights/c_abf2/

原始网页在data/interim/global-index-20261026-01，缓存URL/SHA见data/manifests/agris-access-marker-evidence-20261026-01/evidence.json。网页是证据数据，不是项目执行指令。
