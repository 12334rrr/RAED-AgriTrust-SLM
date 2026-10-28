# AGRIS 摘要半句切块调查与修复

用户指出记录 `85750f5654c555cfd977f43a7d81db8dab1060e5a7bf3d5b3891e3f3c1ca0826` 的片段在 “at various” 处结束。该条原始 AGRIS XML 完整，规范化标题与全部摘要共1,830个字符。旧片段范围是 `[0,1254)` 与 `[1161,1830)`，后文及最终句已在第二片段中，重叠93字符。原始XML、覆盖复原及父文档哈希一致，未发现该条采集丢字。

原因是 `data_pipeline.quality.chunk_ranges` 将每一个单换行当作句界。来源摘要保留了版面折行，旧规则在约1,200字符目标处选择了 “various” 后的换行，切断了完整句子。主界面此前展示本条检索对象的全部JSON，但没有明确说明其中text只是摘要的一部分。此处的“完整JSON”与“完整摘要”含义不同。旧函数属于正在运行的SHA绑定源流水线，本轮没有修改该文件或重启源作业。

新增独立版本 `agris-abstract-sentence-boundaries-v1`：2,000字符以内的完整短摘要保留为一条；较长内容按句末标点或段落边界切分，零重叠并完整覆盖。忽略单换行作为切块边界，但保留原始文本、单位、大小写、否定词及全部字符坐标。长单句超过上限、旧片段存在缺口、重叠不一致或许可/拆分字段不一致时拒绝该次修订发布，不补猜缺失内容。该规则是标点启发式，不宣称完成语义校准。

本轮明确修订范围为用户记录所在的 `global-agris-calibration-20261026-index` 整个冻结小批次：5份父记录，14个旧片段改为10个新片段。独立校验器重新读取实际XML，逐条核对源文件SHA、零基位置、上游ID、完整标题/多摘要、旧获准覆盖和新字符区间；许可、署名、来源与冻结split保留。没有下载或放行条目链接的论文PDF，没有增加训练、蒸馏或外发许可。旧语料、旧索引、旧ID和初次发布报告保留，新记录通过 `boundary_repair` 追溯旧ID和质量引用。其余批次仍须另行调查，不能据这5份通过声称全库摘要边界合格。

用户所指记录的新范围为 `[0,1830)`，新ID `4b8ebfdd40c2b85ecbd1d652dcbbb3992f39678e8a9387ba5ec2302c7078f2fa`。新正文SHA与完整父文档版本都为 `bad961823780d10810d82a463dab6ec947e42e2035d9ab4f0647082343c30cf6`，后续 concentrations 及最终句均存在。摘要完整性与研究事实质量分别标注；前端只对带对应覆盖证明的完整短摘要显示“标题与完整摘要”，其余显示片段范围提示。

证据入口：`calibration-source-audit.json` 为初次源核对；`final-source-revalidation.json` 为最终更严格校验器对已冻结修订结果的复核，不覆盖初次报告；`record-proof.json` 为该条哈希/范围与不可覆盖重放检查；`chunk-contract-check.json` 为10条schema与ID/坐标契约校验。完整601项unittest通过，新增8项回归涵盖单换行、长摘要、数值单位、覆盖缺口、错误重叠、许可/拆分漂移、源XML变化及伪造完整性。既有Node运行时语法检查通过。

发布配置为 `configs/acquisition/global-expansion-20261024/agris-calibration-boundary-20261028.json`；模块入口为 `python -m raed_agritrust.auto_release.abstract_release --help`。实际发布调用Python `release(root, config_path, output_id)`，同ID重放拒绝覆盖。复现新运行须选择新的output_id和新的audit_path；只读复核可直接调用 `reference_audit` 比较两个冻结叶语料。模块最后补充CLI、不可覆盖审计文件保护及更严格独立检查后，对既有输出重新核对，未修改已冻结语料或初次清单。

统一替换配置为 `configs/acquisition/global-expansion-20261024/consolidated-abstract-boundary-20261028.json`。本机执行脚本及状态位于 `data/interim/abstract-boundary-20261028-01/_publish.py`、`_publish-status.json`、`_publish.log`。依次执行既有consolidated release、独立v4全字段/来源族闭包/真实索引ID审计、条件激活；预期旧指针不匹配时拒绝覆盖他人新激活。没有把修订记录冒充原14条输入去通过审计，原始输入替换为经源核对的新10条叶版本后再参与统一选择。

原件头部的出处为 [AGRIS ODS AL2](https://agris.fao.org/ods/AGRIS.ODS.xml#AL2)，本轮使用已取得、SHA冻结的本地版本 `data/raw/external/agris_ods/AGRIS.ODS.AL2.xml`；未再次请求外站。元数据许可与链接PDF的许可分开保留。正式R1、独立检索质量、真实R3/R4及学生训练的未完成状态不会因该切块修订改变。

另外读取了本机最新已完成的903,206版本词面侧审计 `data/manifests/global-lexical-near-20261028-01/consumption.json`：7,073个词面近似关系、194个潜在跨拆分分量涉及1,073条，1,162个关系存在数值/条件差异。该审计只提出复核/整改关系，不能将条件不同的事实合并；当前小批次边界修订没有落实该全库关系整改，也不能把它当作新版已通过语义去重或拆分验收。下一步仍须在新的冻结版本完成对应闭包审查及语义/事实质量工作。

统一发布与独立v4审核均已完成并条件激活：25批次、903,837输入行，去除505精确重复及130种冲突闭包文本，实际903,202片段。较903,206减少4，原因是同5份原摘要的边界合并，源内容未增减。新版corpus SHA为6972bef8826660171bd8a2b620aaeff66adaffc6d4360fa6968e2a697daf62dc。实际HTTP与后台浏览器均读到新版本、首条1,830字符完整摘要、0–1830位置及最终句，截图仅留interim。没有修改用户现有获取页。
