# JATS原XML语言范围核对

2026-11-03；基线提交`10234ec`，起点工作区干净。按用户最新要求，本阶段只推进数据问题；训练、GPU和完整系统验收暂缓。用户明确目前没有领域复核人和48GB设备，不能虚构审核身份或把机械检查当专家结论。

## 实际结果

消费当前41批、1,011,583工程片段的活动选择，处理旧语言诊断中剩余10条JATS片段。4份原XML分别冻结校验文件SHA，重新运行现有`jats-body-table-v1`解析，逐项核对父记录原文哈希、完整content、parser_id、language及source_positions，再核对当前chunk文本、doc_version和字符范围。全部通过，旧片段、父文本、拆分、主索引与原件均未改写。

| 本地原件 | 涉及片段 | 观察到的异文性质（工程诊断，非专家金标） |
|---|---:|---|
| PMC4481043.1.xml | 1 | 英文论述中的俄文谚语 |
| PMC5268759.1.xml | 1 | 品种原名中的西里尔字母 |
| PMC5345167.1.xml | 7 | 英文论述中的中文书名、方名及术语 |
| PMC5796098.1.xml | 1 | 科学符号`ФC31`中的西里尔字母；未替换成其他字形 |

4份原件均在`article`显式声明`xml:lang="en"`，没有局部语言覆盖。它仅支持有边界的来源标签记录，不证明整篇或每个拉丁词均为英文。非拉丁词元逐字保留在原文与待审证据中，不按解析噪声删除、翻译或改名。10条记录均保持`resolved_language=null`和`language_gold_verified=false`。

实际记录12,685个可供英文词表处理的来源标签字符位置，70处非拉丁词元出现；这是10条片段内的出现次数/字符累计，片段有重叠，不能当唯一内容量。混合词元的排除范围在完整节点上确定，再与chunk相交，避免切块截断`ФC31`后把Latin后缀误判成独立英文。短范围、没有显式XML语言、内层语言覆盖和表格单元格映射不足时保留待审。无需新依赖或语言模型调用。

## 全部4696条重放与字段消费

新版`language-reconciliation-20261103-04`重跑全部4,696条。与旧03版对照，4,686条非JATS结果除schema版本外逐项相同；没有把其他问题静默置为已通过。重新核对50份AGRIS XML中的2,067个父绑定，并增加上述4份JATS原件及10个片段核对。报告旧`raw_xml_files=50`和`xml_parent_bindings_verified=2067`字段仍是AGRIS口径；新增`jats_raw_files=4`和`jats_chunks_verified=10`单列，合计54份原XML，不混加不同粒度的绑定数。

| 全部问题片段的状态 | 数量 |
|---|---:|
| AGRIS字段语言已记录 | 1,536 |
| AGRIS部分字段仍待审 | 536 |
| Wiki解析标记已排除 | 2,598 |
| Wiki正文语言仍待审 | 16 |
| JATS部分字段已定位、异文仍待审 | 10 |

新`scoped-fields-20261103-02`对相同4,696个ID重建范围提及层：4,301条有支持范围，395条无支持范围，比上一版增加10条可处理记录。作物命中1,474、地区1,357、生育期626、条件710；相对上一版分别增加0/3/4/0。这些是提及，不是研究主体、推荐地区、适用条件或正式质量合格数量。旧整体词表不支持的2,064条中，1,683条有部分可处理范围，较上一版增加3；不能称其整条语言已纠正。无专家混淆矩阵，未测语言识别准确率。

语言与字段JSONL仍留受控`data/processed`。激活前核对输出哈希、相同ID集合、旧结果差异、非拉丁待审范围与英文提及范围无交集。只原子切换`data/manifests/active-data-quality-review.json`，保留旧两版侧表。主知识快照仍为`global-selected-41-scope-20261031-index`、语料逻辑SHA仍为`ca3eaaa079293f83bcadcb5847040f4bea22a009382304ba93951f7416e89d0a`。本轮没有发布正式合格知识库、改变训练权利或更改测试来源族。

看板沿用“当前统一语料→正文、来源与JSON→语言与上下文字段审查”，增加JATS状态中文名称；逐字token、XPath、来源语言节点、解析父文本范围与待审原因可展开。这里的字符位置是冻结解析文本的Unicode位置，非XML字节、原XML字符串偏移或NFKC坐标。

## 运行与验证

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests -p 'test_jats_language.py' -v
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/reconcile_language_fields.py --root . --run-id language-reconciliation-20261103-04
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/build_scoped_fields.py --root . --run-id scoped-fields-20261103-02 --language-release data/processed/language-review/language-reconciliation-20261103-04
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python data/interim/jats-language-20261103-01/_validate_and_activate.py
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python data/interim/jats-language-20261103-01/_http_proof.py
PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests -v
/Users/wangchunbo/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node --check src/raed_agritrust/dashboard/static/app.js
```

9项新增定向测试、完整772项测试通过，JS语法检查通过。负例包含原件哈希、父文、位置/语言元数据变更、含糊/缺失XPath、没有显式xml:lang、内层异文、混合词元跨chunk边界、未做NFKC的字符位置和表格待审。输出10条均通过真实当前成员、doc_version及侧表绑定的看板读取；其余4,686条对照未漂移。无跳过失败项。

真实loopback HTTP临时服务验证科学符号片段`cb4d3135700b983139ccc45be26171e8a4d0b4fbe042e03872b016a4a305397a`，返回200/ready、新review_run、XML重解析状态、原符号`ФC31`及formal_R1=0；错误ID400、外部Host403。临时服务器在finally关闭；未重启既有服务。本轮没有浏览器视觉测试，不复用上一轮截图冒充本轮结果。日志和激活/HTTP证明留`data/interim/jats-language-20261103-01/_*`，结论与哈希见本报告同目录下的Git报告manifest。

## 验收与接续

| 要求 | 当前正式证据 | 目标 | 状态 |
|---|---|---|---|
| R1 | 正式确认0；工程片段1,011,583 | ≥1,000,000合格片段 | in_progress |
| R2 | 独立Hit@5和区间未测 | Hit@5≥85% | not_measured |
| R3 | 正式0；专家样本接地率和区间未测 | ≥20,000且接地率≥90% | in_progress |
| R4 | 正式0；候选590，4维，130农药题 | ≥500正式、≥4维、≥100农药题 | pending_expert_review |

本轮正式合格新增0、未以语言诊断淘汰或放行知识成员。农业相关性、事实/适用条件、切块质量、语义去重和安全均另待证据；JATS全文中医药或生物学内容的农业用途不能由英文范围核对代替。没有领域专家，不能把R2/R3/R4改为passed；教师门禁和逐用途授权仍维持原状态，未调用教师、未付费、未新下载原件或对外传输数据，raw登记无须新增。

继续数据整改：16条Wiki正文问题、536条部分字段问题、103,137条短片段的切块/独立性风险、来源权限范围和去重/泄漏仍可独立推进。补足权威农药标签及原始条件，保留真实审核依赖；暂不推进GPU、模型效果或R7口径确认。复跑必须用新run ID，不覆盖上述冻结输出。只有R1–R4及发布证据全部满足才宣布数据完成。
