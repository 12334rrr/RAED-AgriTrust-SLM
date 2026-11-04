# 2026-11-05：开放许可恢复，新增20,181段实际训练正文

当前已发布**129,548段、5,461篇论文**，较原109,367段实际新增20,181段。入口http://127.0.0.1:8767/text-training ，可检索、核原件与许可、看上下文并下载两种JSONL；两种视图不相加。当前MF SHA为c64b31110aff8b7a9a782b08503bed39cce04199334f5d1eff50d62a7d497751，路径data/processed/paragraph-cpt/pmc-paragraph-license-recovery-20261105-01/manifest.json。

## 真实隔离原因和处理

从原06版实际886个source_or_rights_replay_failed决定接续，逐项发现是未覆盖的许可版本：CC BY 3.0有466篇、2.0有318篇、2.5有14篇、CC0有88篇，不能统称为没有授权。没有重新下载农业源文，使用现有原件/元数据和冻结来源族。

本轮访问并缓存五份官方页面：准确2.0/2.5/3.0、CC0条款及CC训练署名指导。新local-open-license-training-terms-v2逐版本核授权/署名或放弃/后备许可范围，实际JATS仍逐篇确认主许可、官方元数据/MD5/原件SHA、身份及署名一致、无额外例外。2.0署名条款与2.5/3.0措辞不同，首次证据预检正确拒绝通用措辞假设；查官方原文后按2.0的准确条款改为版本独立检查，未放宽出处或用途。

新paragraph-open-license-recovery-v1复用旧冻结生产器及原参数：完整body段落、train/765评测保留族排除、93个已有dev/test定义词面检查、源风险、媒体/二手范围、格式/长度、主题/出版声明全部保留；实际新cfg的base_config与scope_config均与旧源MF一致。原XML数学风险重放，主标题风险传播全篇，其余按段落重叠；不猜写数字、指数、单位或适用条件。

原109,367段及用途逐条保留，所有886个恢复目标已核验，新增885篇实际有训练段落，1篇全部段落不满足范围。新增候选520段因数学风险隔离，4段精确重复关联；精确去重种子仅取当前真正发布的旧段落，不让历史已隔离代表重入。行政前缀额外扫描命中1段，实读是方法局限及统计误差陈述，保留其研究限定，未按宽泛“We acknowledge”误删。

原17,455父文档账本保留，未解析段落库存886降为0；已知原始段落库存从694,006补至730,727。这不是730,727段都已资格通过。当前129,548个规范文本SHA均不同，train来源族5,461个，与765保留族交集0；语义重复召回未测，不把精确/词面核对冒充语义等价。

| 准确许可 | 当前实际段落 |
|---|---:|
| CC BY 4.0（保留原批） | 109,367 |
| CC BY 3.0 | 10,589 |
| CC BY 2.0 | 7,275 |
| CC BY 2.5 | 297 |
| CC0 1.0 | 2,020 |

来源URL/文档5,461个，非空不同DOI5,454个，7篇无DOI保持null；没有把null当一个DOI或补造编号。per-source新用途决定仅在本版放行本机download/index/train，其他用途unknown；不改原全局来源台账，不开启教师门禁，不外发或发布项目。

## 实际运行和消费

首次20篇探针629个通过规则段落只是预检，未当发布量。完整构建214.20秒、最大RSS332,693,504字节；完整verify156.68秒、最大RSS306,020,352字节，均退出0。旧全量源审计只在原MF、已执行日志、原producer及全部闭包哈希仍匹配时复用；本版再逐条比较旧记录/用途，逐篇重放全部新增目标/许可/数学范围及决定，核对实际JSONL和129,548物理索引ID。

950项软件测试通过（7.370秒），覆盖准确版本/条款改变、NC/地区版错误绑定、缺署名、伪造人工与其他用途放行、重复链接及不同数字不混并。不是领域事实、数学语义或模型效果验收。

显式MF完整CPU消费129,548段、4,049批、末12条，8.484秒；发布后默认入口再次完整加载，7.633秒。原55组AGROVOC定义、旧23组及11,408阅读记录保留，55组另实际加载通过。没有执行任何教师生成、学生训练或GPU任务。

完整HTTP导出/检索/新源详情/原件许可验证通过。新增CC0源“Field trial analyses of wheat and cassava benefit from spatial correction”已实际在页面可检索，查询cassava spatial correction共3,543匹配；不是独立咨询Hit@5。新详情per-source证明train=yes而distill/egress/redistribute未知。旧view及既有数学隔离CID请求均400，未复活旧风险记录。

- 训练导出339,274,119字节，SHA fc563b4dc35bcffd8e602468762baf712b8eb6ff8bfadb6a61336a40a2443c3e。
- 知识定位导出585,688,321字节，SHA 907635db3a6098b8392e160c502e3aeca913c5e6ee56ac6ca68ecf9b9797059a。
- 浏览器实际下载/Users/wangchunbo/Downloads/cpt-train (1).jsonl，完整SHA与训练导出相同；截图留受控本地。

验证后原子激活，实际回滚至旧109,367、确认旧版拒绝新增CID，再恢复129,548通过；未覆盖原06版或旧MF。本版复用现有ParagraphData契约和页面/API，不重启现有72123服务，不重复启动数据任务。

五份法律证据以[许可证据-非知识库]追加登记，原始登记101,593→101,598，旧条目逐个不变；真实API已列出五份并逐份打开预览。初次诊断误把source_id当dataset筛选返回0，改按实际路径检索后核对5份均在，不把错误查询当数据不可见。原始HTML不计知识/训练行。无新农业原件/依赖/教师/API/GPU/外部消息/公开上传。

## 复现、证据和未完成项

以下命令均实际运行；已有run不能覆盖：

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/recover_paragraph_licenses.py build --config configs/data/pmc-license-recovery-20261105-01.json --run-id pmc-paragraph-license-recovery-20261105-01
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/recover_paragraph_licenses.py verify --manifest data/processed/paragraph-cpt/pmc-paragraph-license-recovery-20261105-01/manifest.json
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/consume_paragraph_cpt.py --manifest data/processed/paragraph-cpt/pmc-paragraph-license-recovery-20261105-01/manifest.json --batch-size 32
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/consume_paragraph_cpt.py --batch-size 32
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/consume_source_bound_training.py --batch-size 8
PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests -v
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/verify_data_readiness.py --manifest data/processed/data-readiness/data-readiness-20261105-02/manifest.json
```

本轮实际verify未加--activate，先核成功结果和完整消费，再由记录MF/日志绑定的原子发布步骤激活并实测回滚，见data-evidence.json的activation。不把支持但未调用的CLI参数写成运行记录。五页官方URL见ADR-0030和configs/data/open-license-training-20261105-01.json。

数据、原件、索引、许可HTML、截图及批量日志留受控本机，Git仅代码、配置、来源元数据和结论。新MF约5.76MB、既有原始登记约50MB，均按external-artifacts.json记录完整bytes/mtime/SHA与受控获取/验证，未拆分或改写以绕过2MB会话归档限制。原始登记本来在Git中，本轮仅5条追加和生成时间变化，记录流式凭证检查及旧成员守恒；全文不作为会话对象归档。

使用指南docs/data/paragraph-license-recovery.zh-CN.md；机器证据data-inventory.json、rights-report.json、leakage-report.json、data-evidence.json、raw-registration.json、acceptance-report.json及delivery_manifest.json。可从受控原06版、冻结配置/条款和本版producer复现，不依赖聊天记忆。

本轮对未变化的最新严格审计data-readiness-20261105-02再次实际verify，退出2（预期未通过），完整性passed、formal_data_completion=false。该协议不把普通CPT文本计为教师R3：

| 项目 | 正式与候选 | 目标/状态 |
|---|---|---|
| R1 | 严格正式0；旧审计扫描802,956，当前数学筛后候选778,915 | ≥100万，质量/语义去重/足量合格ID仍缺 |
| R2 | 专家相关性0；24dev/48test构造候选 | Hit@5≥85%，指标及CI null |
| R3 | 正式蒸馏0 | ≥2万/接地≥90%，率及CI null，实际生成/三关/独立复核和用途未齐 |
| R4 | 正式0；460候选/4维/农药0 | ≥500/农药≥100，安全证据与真实审核未齐 |

129,548可用训练段落不是正式R1/R3，不能与旧窗口/问答重复相加。R1仍有独立工程工作，并非每条都必须专家手审或全部缺口都源于专家；数学语义、领域事实/适用性、语义重复及模型效果仍未测。当前没有真实专家/48GB，用户要求先数据，不重复询问；R5–R9与任务书/R7口径未新增通过。总目标active，继续质量/用途扩量、独立评测和安全证据处理。
