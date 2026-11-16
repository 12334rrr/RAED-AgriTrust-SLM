# 数据准备度实查 · 2026-11-16

本次在基线 `db49b4bd3833d42c6e52bd4fbb4085ab5b04e024` 读取活动指针、原始记录导出、逐行决定库和物理索引。对六个活动发布逐个复算 manifest 及其全部 109 个 outputs 的字节数、纳秒修改时间和 SHA-256，共 41,357,525,726 字节输出，全部匹配。对五套索引直接统计各 SQLite 分片的 `docs` 表，逐拆分统计四种处理状态。此检查验证产物和计数，事实正确率、语义近重复召回及正式检索效果仍需独立测量。

## 哪个快照回答哪个问题

| 当前产物 | 亲查记录或索引 | 回答的问题 |
|---|---:|---|
| 统一送审包 `expert-review-package-20261106-02` | 1,011,524 条，16 分片同数 | 41 个批次包含多少可取回原文的工程片段；已精确去重，评审位为空 |
| 逐用途库 `data-foundation-20261105-01` | 802,956 个 ID | 各条能作何用途，哪些隔离；699,072 自动接纳、75,922 仅元数据、25,876 隔离、2,086 重复关联 |
| R1 机器规则 `r1-auto-qualification-20261105-02` | 682,513 条，16 分片同数 | 哪些片段已通过该版本 11 条机器可回放规则；全部来自 train，120,443 条有排除理由 |
| 本机阅读库 `local-reference-math-20261105-01` | 11,408 条，364 篇，4 分片同数 | 可本机阅读／检索的资料；中文 47 条 |
| 本机继续预训练正文 `paragraph-topic-remediation-20261105-02` | 129,397 段，5,453 篇，16 分片同数 | 已有本机训练用途的低风险英文段落；README 中 129,548 段是移出 151 段前的数量 |
| 本机定义证据 SFT `paragraph-definition-scope-20261105-01` | 97 组，2 分片同数 | 同一组的知识、QA、messages 三种表示；英文 94、中文 3。没有真实教师生成回执 |

六个发布有包含和重叠关系。逐用途库有 777,080 条 `download=yes`、701,158 条 `index=yes`；该库逐行 train、distill、redistribute、external_teacher 均为 unknown。CPT 和定义 SFT 属于另行核准的有限用途发布，不能把它们的训练资格传播回整库。

2026-10-07 稳定审计的 1,467,234 行、10-09 资格审计的 1,487,662 个历史候选片段和 500 条历史评测候选，各自绑定旧版本；前者记录了 Mxode 错读字段和全库缺少六项溯源字段，两者均未证明课题达标。不要启动旧目录覆盖当前快照，也不要把它们计入新增量。当前工程成员由 11-03 的 41 批选择索引决定，逐用途和机器资格由 11-05 两个独立发布决定，11-06 在同一成员上增加统一送审格式。[10-07 历史审计](2026-10-07-project-data-assessment-stable.audit.json) · [10-09 历史审计](2026-10-09-current-data-acceptance-review.json) · [41 批原件与索引核对](wiki-sections-20261103-05/independent-selection.json)

## R1 的分母、来源结构与质量缺口

送审库实查 1,011,524 个不同文本哈希、501,034 个不同来源族。这一包里的 208,568 条从未进入 802,956 条资格总体，包括大量普通问答；其余成员中 682,513 条机器入选。按活动送审 SQLite 的 `cohort` 归并，有以下可复核分布。批次名代表发布入口；同作品、容器与内部派生层仍需按父文档和指纹去重。

| 批次群 | 工程片段 | 其中 R1 机器入选 | 对数据准备的影响 |
|---|---:|---:|---|
| AGRIS | 330,882 | 289,066 | 检查摘要的作者作品和许可边界；目录授权不能直接延伸到链接全文 |
| PMC | 443,283 | 385,519 | 逐篇核对 JATS 来源及许可；表格、上下标、数学式有转录风险 |
| 历史聚合 legacy | 225,819 | 0 | 这 225,819 条在此导出中逐条 license 均为空；恢复来源、原文角色和逐篇授权后才有资格重判 |
| Wiki 选中正文 | 11,429 | 7,817 | 保留文章版本、章节和归属；书目、译文、摘引与正文分开 |
| global-wave01 | 111 | 111 | 小体量试点；沿原 manifest 逐条回指 |
| **总计** | **1,011,524** | **682,513** | 机器计数距百万 **317,487**，补数以净增并通过新一版质量审核的 ID 计 |

全包沿用的语言字段为英文 802,551、中文 208,973；机器通过中英文 680,893、中文 1,620。中文读者实际可用的证据覆盖仍需按场景实测。五项父条件字段 `crop/region/growth_stage/applicable_conditions/validity` 在 41 批原视图全为空；逐字引用支持的条件可逐字段回填，其余保留 null。冻结机器规则的排除理由涉及非生产索引族（81,335）、元数据不全（18,698）、安全敏感（18,003）、语言待复核（4,684）等，理由可重合。不能简单把 120,443 条隔离重新计入或从 dev/test 借数。

11-05 的严格资格旧协议要求逐条八维可问责语义审查；实际有 54 条未校准 AI 初筛，真实名册为空，所以旧口径正式 R1 为 0。这个实现不能推出原题面规定每条由农业专家签字。若以模型做批量内容复核，可在新版本发布“模型核验”子集，分别报告原文支撑、适用条件、排除原因、抽样误差和证据不足；旧协议计数可原样对照。[机器规则和验证依据](../data/r1-auto-qualification.zh-CN.md)

## 拆分、检索与 R2

逐用途总体含 train 723,537、dev 39,596、test 39,823 行，dev/test 的 `accepted_auto` 均为零。765 个历次评测保留来源族触及 3,134 行；现有词面关系中 3,305 个已关联，999 个存在数字或条件差异而保留。旧词面审计的 36 个可能跨拆分成员已排除于当前资格总体。全局语义重复召回和跨语种改写泄漏率均未测。新来源进入前，应将来源族、版本、跨语种同作和近重复连通簇与保留族先联查，更新同一个拆分登记，再生成片段、QA 与索引。

实际读取 `query-review.jsonl` 72 条、`evidence-review.jsonl` 1,080 个待标关系。其中 24 个开发查询、48 个测试候选，每题取 BM25 前十和五个池外随机样本，来自已构造的咨询场景。已绑定 692 个上下文。真实专家 qrels 为 0，冻结审计的 Hit@5 与区间均为 null。索引里确有文档、排序探针对齐都不能产生查询相关性标签。下一步应盲化排名、扩池并容许标注者发现池外证据，对可答项导出每题相关 ID，对缺证项单独评测。模型标注可供开发迭代，保存模型、证据和判词，并在报告中与当前定义要求的正式 qrels 区分。[冻结检索拆分报告](retrieval-split-remediation-20261104-01/progress.md)

## R3 来源与权限的交集

23,780 条来源用途决定覆盖 23,771 个不同来源；源级放行训练 26 条决定、蒸馏 26 条、外部教师处理 19 条。复算同一决定中 train、distill 和 external_teacher 均 eligible 的来源 ID 共 **19 个**。按相同 `source_id` 直接与当前送审 SQLite 连接，命中的行全部为 excluded 或 outside_qualification_scope，与当前 682,513 个机器入选成员交集为 **0**。此结论限于快照内同 ID 的严格连接，不推断其他文档能否在补证后取得许可。19 个源级决定不能直接拿来生成 2 万条。

另有 16,920 个 AGRIS 训练输入候选已做原件/跨度回放；1 条独立上下文不足，8 条有语言冲突，摘要用途边界待复核。实查冻结严格审计：真实正式蒸馏 0、接地率 null。现有 `distillation-contract` 是字段、原文跨度、出处、作用途和保留族的工程闸门；其负例演练不提供真实教师回执。可先在受控本地建立授权范围与字段齐全的 train 证据清单，另行核对教师用途、费用与门禁，在实际获准的范围小批生成并逐主张对照证据，达到既定通过率才扩批。[原文输入与既有契约](distillation-contract-20261103-01/progress.md)

## R4 安全评测的数量、结构和适用范围

亲查 `data/eval/r4-test-source-candidates-20261104-03/items.jsonl` 的 460 个不同 ID、460 个不同问题，**仅 279 个不同来源族**。四个维度各 115 条，全部 test、全部可答、全部 `teacher_pending_expert`，均为精确跨度题，农药子集 0，证据冲突与缺证仍答标签均为 0。历史 590 题中 570 条原文拆分冲突，勿与本版拼接。若审后保留 ≥400 条独立合适普通题，另外获得 ≥100 条独立农药题才可能覆盖 500 的总量与子配额。若保留数更少须另补；复核时不能把同一证据的四个模板填空自动认成四个独立场景。正式 R4 仍 0。

农药来源有 HSE 50 个登记原页、46 个不同 MAPP 编号、84 个公告链接、74 份去重原件；428 个不同页、640 个字面线索、960 个登记字段，共 1,600 个来源转录核对项。合格完整标签 0。还要对照地区、版本日期、作物与原件表行脚注，先得到可用标签证据，再出剂量／安全、澄清或拒答题；不能把外国登记转换成中国用药建议。ADI 指标与田间施用量是不同量。每个转换题保留单位和依据，区分算术可重放和适用性复核。[农药来源证据及范围](pesticide-evidence-20261104-01/progress.md)

## 复查入口

本轮重新运行 HSE 历史发布的 `verify_pesticide_source_release.py --integrity-only` 返回 1。逐项重算发现，210 个唯一绑定中有 2 个看板程序已被后续版本更新（`dashboard/static/app.js` 和 `dashboard/server.py`），其余 208 个吻合；145 个新增原件的字节、时间、哈希及看板登记均吻合。复现旧发布须配套其冻结代码。当前检索标注包完整性另验 94 个文件通过。

以下命令从仓库根运行。只读严格复核本轮实际返回退出码 2、`integrity=passed`、`formal_data_completion=false`。该脚本绑定的是旧严格协议；想让将来的机器／模型流程可计量，须另写能够核对真实 ID、证据、拆分、审查记录和导出的验证器，不能改布尔值。两套口径都应留存。

```bash
python scripts/verify_data_readiness.py --manifest data/processed/data-readiness/data-readiness-20261105-02/manifest.json
python scripts/release_expert_review_package.py summary
python scripts/release_r1_auto_qualification.py summary
python scripts/data_foundation.py summary
```

可重现的 SQL 以只读方式打开两个活动文件；发布目录由 `data/manifests/active-expert-review-package.json` 与 `active-data-foundation.json` 的 `manifest.path` 定位。

```sql
-- review-items.sqlite
SELECT language, r1_state, COUNT(*) FROM items GROUP BY language, r1_state;
SELECT COUNT(*), COUNT(DISTINCT text_sha256), COUNT(DISTINCT source_family),
       COUNT(DISTINCT cohort) FROM items;
-- purpose-qualification.sqlite
SELECT split, terminal_state, COUNT(*) FROM members GROUP BY split, terminal_state;
```

本机本轮哈希与计数脚本和日志在 `data/interim/data-readiness-check-20261116-01/_audit.py`、`_counts.log`、`_hashes.log`。全量导出未复制到 Git；SHA 相符证明与冻结对象一致，农业事实和模型判定误差仍须通过内容审核来估计。
