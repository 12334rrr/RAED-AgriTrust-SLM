# 统一农业数据契约与迁移

版本 `unified-agri-v1`；实现 `src/raed_agritrust/data_pipeline/`。本契约只证明数据结构和回源关系，农业事实与授权须分别审核。可运行入口为 `python -m raed_agritrust.cli data-unify`。

| 字段 | 类型与含义 |
|---|---|
| schema_version | 固定 unified-agri-v1 |
| record_id | 完整 SHA-256：dataset、取得版本、原始 split、真实上游 ID/原条目 hash、内容及原文版本；重复上游同内容合并、不同内容版本保留 |
| record_type | document 有正文；qa 有问题和答案；metadata 只有题录/标识符，不虚构 QA |
| source_id / source_family | 真实台账 ID，可空但仅隔离；可验证作品、DOI、网址、题干或上游关联的 SHA-256 族标识 |
| doc_id | dataset 与稳定上游作品标识；不同正文版本共享作品 ID |
| snapshot_id / source_hash | 文件地址与完整文件 hash 的版本 ID / 原文件 SHA-256 |
| upstream_locator | 真实 dataset、revision、original_split、upstream_id、文件和零起始记录/row 定位；XML 用 BibliographicResource 序号，不伪造页码 |
| original_text_ref / original_text_hash | `sqlite:<受控相对地址>#originals/<hash>`，SQLite 内 zlib 压缩 UTF-8；Store.original 解压解析 / 原文 SHA-256 |
| content | title、text、question、answer、options 原字母键字典、correct_options 正确集合；未裁切原文另存 |
| metadata | 语种与多语种字段、提供者、日期、标识符、原始许可声明、真实派生类型；crop/region/growth_stage 未知为空列表，missing_fields 显式说明 |
| quality | normalized_only/agri_candidate/needs_review/rejected/expert_verified；规则信号、互斥内容终态、原因和审核引用；规则通过不等于专家签认 |
| rights | 每个映射来源的全部台账版本、实际 sources.validate_record/gate 结果、逐用途阻断码；冲突 fail closed，不写死权限 |
| evidence | absent/traceable/support_pending/verified/conflict，引用、主张及审核引用；traceable 仅表示可回源 |
| dedup | 内容精确组、近重复联通组、确定代表项、全出处链接；不将一个获准来源的许可套给相似受限文本 |
| split / split_group_id | unassigned/train/dev/test；作品/精确与已发现近重复/共享片段联通组整体分配；基准关联组整体 test 且排除正式训练、咨询索引 |
| pipeline | 实际解析/规范化/质量版本与配置 SHA；运行时钟只在 run_manifest、invocations |
| row_sha256 | 除自身以外所有字段规范化 JSON（UTF-8、排序键、无多余空白）的 SHA-256 |

JSON Schema 在相邻 `.schema.json` 文件，运行时逐条 schema 与语义校验。受支持 Schema 关键字限于本版本用到的 type/required/properties/additionalProperties/enum/const/pattern/items/minLength/minItems/$ref；内容类型必需条件、row hash、原文与片段范围另由 Python 校验。没有宣称实现通用 Draft 2020-12 验证器。

规范化折叠全角 ASCII、NFC 和版面空白；保留小数、负号、标点、Unicode、上下标、否定。因为 NFKC 会将 m² 与 m2 合并，采用明确的宽度折叠子集而非无条件 NFKC。JSON/XML/HTML 解码由解析器完成，正文合法 `\n` 等反斜杠不再次解释。占位符只在整个正文/问答字段符合随机形状时作拒绝信号，标识符字段不参与。

片段使用 `unified-chunk-v1`。chunk_id 为 doc_id、完整清洗正文版本、切块配置版本、字符范围和片段文本 hash；char_start/char_end 针对 content.text 的 Unicode 字符，非原 XML 字节。长句、表格行保持完整，oversize 显式标记。只有互斥内容候选且为精确代表的源记录进入候选切块；拒绝项、metadata 和待审项不生成可导出片段。

主输入由不可变 input_manifest 发现并绑定 path/bytes/mtime/SHA/实际解析数；XML、Parquet、原始 QA 与全部扩展名网页快照单独统计。旧池、KB、support、教师改写和首批产物作为诊断资产，不重复加入原始分母。上游源码、许可、图表及解压归档单独登记排除理由；未适配数据会列 unhandled，不能隐瞒。

SQLite 全局 exact、alias、near 候选索引、联通组、来源映射、输入位置和计数在同一事务提交。resume 绑定输入、配置、处理源码及运行时；更改任一版本必须新 run_id。输出分片先 `.partial` 后原子提交；最终文件装配、逐条验证、消费者检查、关闭原文数据库并 hash 后才写完成标记。limit/sample 的输出只写 CALIBRATION_COMPLETED。

历史旧 ID 只有文本精确匹配才映射新片段，否则 unresolved_rebuild_gold_required；不能按旧行号配新 gold。旧版本原文件不覆盖。

普通 QA 候选不计 R3。框架视图固定 TRL 0.23.1 的 messages 格式；assistant_only 是声明策略，真正训练还须锁定支持 assistant mask 的模型模板/tokenizer。无 tokenizer 不伪造 token 长度，超长不得静默裁切。当前无正式接纳样本，实际训练未执行。

R4 缺失的 context、labels、可答性、专家及独立证据保持 pending/null；候选包明确不符合冻结 loader，不能伪造“现实无答案”。旧 500 行只合并重复问题；补题和维度重标等待实际证据及专家。两个 v1 协议和 guard 保留原状。

可分享代码、Schema、聚合报告与哈希进私有 Git；原文、候选、SQLite、分片、大数据与逐行复核包仅在 Git 忽略的受控目录。当前存储是本机权限边界，尚无自动跨设备备份。

## 显式小批输入与站点正文规则（2026-10-24增补）

`inputs.selected_paths`可声明非空、唯一的`data/raw/`文件列表；同时用`source_ledgers`指定`data/manifests/`来源文件、`provenance_logs`指定`data/interim/`日志。该模式不自动扫描全库或迁入旧KB映射/评测题，scope为`selected_primary_inputs`。完成标记只证明声明输入全部处理，输入守恒/哈希/拆分/用途检查不变。`--limit`或`--sample-manifest`仍只产生校准标记。旧配置不含此字段时继续原有发现行为。

`inputs.html_profiles`按已经由原件哈希绑定的canonical URL主机选择显式解析规则。当前`nynct.xinjiang.gov.cn: xinjiang-gov-article-v1`只读唯一闭合的`div.detail-content`，保存原HTML Unicode半开范围、ArticleTitle、PubDate和ContentSource；没有正文容器时失败，不回退导航全文。完整原件及source_hash不变；规范正文变化产生新record/chunk版本，旧引用与完成快照保留。该规则未证明正文中的农业事实、适用条件或使用权。

看板登记改为`python scripts/build_dashboard_raw_extensions.py --batch BATCH.json [--dry-run]`。batch含`files`列表，每条声明path/dataset/adapter/source_id/parsed_records；隔离与仅元数据应在dataset名称标明。脚本冻结实际字节数、mtime与SHA，幂等追加，旧冻结漂移即拒绝；缺文件明确报告。登记不授予用途权利，也不自动解析CropDP或重写已冻结原件。


## Wikimedia / JATS 与旧快照约束（2026-10-24）

`inputs.typed_inputs`仅为已声明的原件精确路径指定`wikimedia_xml`或`jats_xml`、dataset/source_url/revision/language；沿用v1 document与现有原文库，不扩充record_type枚举。current XML读取真实命名空间和单页单revision，保留修订时间（不是首次发布时间）、wikitext、分类、ref范围。领域选择单独记录scanned_pages与各排除数量，`parsed_records`是主命名空间非重定向的农业候选，不是全部百科页。选择版本变化应新建运行；未展开模板的wikitext不能自动作为咨询索引正文。

JATS只提取真实body/abstract，保留章节、表格caption/行列/脚注与源XML，输出XPath及规范文本范围；无body、未知schema、实体声明失败。没有用正文前N字符替代全文。真实校准与限制见[全球获取报告](../research/global-acquisition-20261024-01/acquisition-report.md)。这两种适配不证明PDF/OCR、通用文档或observation/graph/media已完成。

可选`inputs.baseline_snapshots`显式绑定本仓库冻结state.sqlite路径与SHA-256。dedup阶段只读检查旧库精确作品、正文和共享片段，在split/chunk前建立关联；继承旧冻结拆分，冲突组保守排除，不修改旧库。旧库已有精确正文与片段不重复切块；跨旧库近重复和翻译召回尚未测量。完成快照及未变正文引用保持原样。

新增局部索引消费入口`release_acquisition_wave.py`复用v2台账、purpose gate、span检查和BM25。只对实际文章元数据与正文许可一致的文本放行download/index，其他用途unknown继续隔离；它产生`acquisition-index-release-v1`的partial_ready消费清单，不冒充完整auto-release READY或正式资格。
