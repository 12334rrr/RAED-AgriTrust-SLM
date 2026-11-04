# 2026-11-05：原始数学风险传播与可用资料交付

已发布实际阅读数据11,408条/364篇（中文47、英文11,361），入口http://127.0.0.1:8767/library 。完整阅读/检索/来源定位/JSONL下载均已验证，浏览器实际下载82,370,942字节，SHA为68635f69821dada9dc04d5f004338154709307628c593ce7d2c065cae092337d。

109,367段完整正文训练和55组AGROVOC定义训练保持原绑定。本轮再次完整CPU加载，正文3,418批、末批23，9.616秒；定义7批、末批7。旧23组论文定义保留，未重复相加。没有执行教师生成、学生训练或GPU验收。

## 实际数据加工

接续用户要求把本地现有数据整理成真正可用数据，以及前轮发现的数学标记传播问题。完整盘点802,956个原文候选/299,995个父记录；其中JATS共17,457篇/442,179窗口，全量核对原件SHA、父payload、完整正文/位置与文档版本，再检查每个JATS窗口的原字段签名、正文SHA和父跨度。其余360,777非JATS窗口未由本轮数学规则认证。

识别25,398个风险节点，隔离24,041个窗口，当前默认候选778,915条。按每窗口原因计：数字底数上标13,786、数字Unicode上标77、富数学10,577，存在重叠不可相加。窗口不是源论文错误；原件、旧规范化文本和拆分保留，不猜填指数、单位或条件。

发布前发现article-title含数学标记，来源栏会在同文其余窗口再次显示该标题。v1首轮受控SIGINT退出130（PID68406），没有完成manifest/没有激活，不因等待时间重启；旧实现先以独立会话归档。v2另建source-math-20261105-02：论文主标题风险传播至全篇当前成员，其他段落/章节标题按半开跨度重叠隔离。最终8篇标题风险来源均不与当前正文训练4,576篇或旧23条论文定义相交；FAO定义出口不属于这批JATS。

在原安全阅读12,262条基础上，实际隔离854个数学风险窗口，重建11,408条正文/接受ID、完整当前上下文和物理四分片BM25，保留364篇。原有14条安全排除保留在excluded.jsonl，本次数学排除为math-excluded.jsonl；不混淆两者。中文47条保持原成员，英文11,361。阅读用途仍仅本机阅读/引用/index，未增加train/distill/external_teacher/redistribute。

## 当前入口及全链验证

- 数学库存：data/processed/source-math/source-math-20261105-02/manifest.json，SHA6fb038502e0a82f2140c0c74c5ab1eca625be38dac9fd2fef0415288786b415a。
- 阅读发布：data/processed/reference-library/local-reference-math-20261105-01/manifest.json，SHA713303bc03f74037d1402ec6ecc10b8b5843352d7e0ce67eb8b8fefb0071f1b3。
- 活动入口：active-source-math.json与active-reference-library.json。原有来源角色/标题/完整性/严格资格及CPT生产指针保持冻结，旧训练发布仍可回放。
- 候选默认CLI/API/页面为math_safe_candidate；math_review为明确复核范围，历史agri_candidate明确标记数学未筛。N、DF、平均长度、排序、分页、读取和上下文均先应用掩码，复核版本进入请求令牌。
- 资格页顶部从真实API显示109,367段/4,576篇和55组训练量，链接可查看、下载和加载的数据；下方严格资格0保留，并说明旧审计/当前候选的区别。

完整库存回放609.76秒、最大RSS185,696,256字节；阅读构建98.57秒、最大RSS574,095,360字节；阅读验证150.56秒、最大RSS538,525,696字节。源/阅读实际导出、成员/物理索引、原件/用途和阅读库全部当前上下文回放通过。944项软件测试通过，7.917秒；不是数学或农业事实正确率。

实际候选消费核对人口和token长度守恒：历史157,437,371，移出5,090,849，当前152,346,522；12个安全同父上下文逐段确认不暴露风险节点，12个风险CID的get/context共24次拒绝，wheat/soil/玉米查询均受当前成员约束。不是独立R2。

完整HTTP验证与真实浏览器：阅读wheat命中3,595，详情保留用途/原件/当前上下文，完整下载SHA匹配；移出CID、旧阅读view、默认范围风险上下文、错误候选view均返回400。当前候选778,915、复核24,041及训练109,367/55经实际API确认；页面实际选中默认数学隔离范围并显示当前计数。浏览器下载位于/Users/wangchunbo/Downloads/local-reference-math-20261105-01.jsonl，截图留受控本地。

实际做过两指针缺失拒绝及恢复，既有55训练数据不回退或丢失；未把已知风险旧阅读版重新发布。核对服务命令后仅重启loopback8767一次，PID59887→72123，加载新路由，无重复数据任务。

## 实际命令和留存

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/release_source_math.py inventory --run-id source-math-20261105-02
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/release_source_math.py verify-inventory --manifest data/processed/source-math/source-math-20261105-02/manifest.json --activate
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/release_source_math.py library --manifest data/processed/source-math/source-math-20261105-02/manifest.json --run-id local-reference-math-20261105-01
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/release_source_math.py verify-library --manifest data/processed/reference-library/local-reference-math-20261105-01/manifest.json
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/verify_math_view.py --manifest data/processed/source-math/source-math-20261105-02/manifest.json
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/consume_paragraph_cpt.py --batch-size 32
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/consume_source_bound_training.py --batch-size 8
PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests -v
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/verify_data_readiness.py --run-id data-readiness-20261105-02
```

以上均已运行；已有run不能覆盖。阅读先执行完整verify退出0，再以记录验证日志/MF绑定的本地发布步骤原子激活，见data-evidence.json的activation结果，不把未运行的verify --activate写成执行记录。库存verify实际使用--activate。HTTP脚本、各命令日志、进程/激活/下载证明位于data/interim/legacy-math-scope-20261105-01/_*；不是新增原始下载，raw注册表未改。没有新增依赖、外部消息、付费调用或数据外发。

大数据manifest均超过2MB，原文件完整留受控本地，external-artifacts.json保存bytes/mtime/SHA及受控恢复/回放方法；不拆分或改写它们绕过会话归档限制。Git只存代码、配置、元数据、结论和脱敏会话。机器证据见data-inventory.json、data-evidence.json、acceptance-report.json及delivery_manifest.json；指南docs/data/source-math.zh-CN.md，政策依据ADR-0029。

## 验收与接续

发布后再次实际严格检查，data-readiness-20261105-02退出2（预期未通过），integrity=passed、formal_data_completion=false：

| 项目 | 当前正式证据 | 目标/状态 |
|---|---|---|
| R1 | 严格合格0；该冻结审计扫描802,956，当前数学隔离后候选778,915 | ≥100万，in_progress；实质质量、语义去重、数量仍缺 |
| R2 | 24dev/48test构造候选，专家相关性审核0；Hit@5及CI null | ≥85%，not_measured |
| R3 | 正式蒸馏0，接地率及CI null | ≥2万/≥90%；来源蒸馏/外发和实际调用、三关/独立复核未齐 |
| R4 | 正式0，460候选、4维、农药0 | ≥500/农药≥100；安全场景及真实审核未齐 |

109,367正文/55定义是按自身用途可用的数据，不能用严格0否认，也不能重复计入百万R1或教师R3。R1不是每条都必须专家手审；尚有可独立推进的工程工作，不能全部归因于暂无专家。未测数学语义、风险精确率/召回率、农业事实/适用性及语义重复召回；未认证非JATS的数学保真或其他幂/单位表达。

用户已说明没有真实专家/48GB，优先数据，不重复询问。R5–R9无新增正式通过；R7口径和任务书仍未核实。总目标保持active。下一阶段继续可独立执行的源文质量/用途扩量、语言和条件/语义去重，以及独立评测来源与安全场景建设；真实授权和专家依赖单列，不伪造签认或把候选改名为合格。
