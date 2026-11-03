# 数据拆分整改与候选复核交付

2026-11-04；起点HEAD `7641c9e`，工作区起点干净。总目标保持active，按用户明确答复优先数据，不开展完整系统/训练/48GB/R7验收。暂无领域专家和设备；没有伪造审核或将候选计为合格。

## 当前状态

| 项目 | 当前实际证据 | 目标 | 状态 |
|---|---|---|---|
| R1 | 工程1,011,524；原文角色上界804,407；默认原文候选802,956；正式资格确认0 | ≥1,000,000合格 | 未完成，原始角色上界尚缺195,593，仍须扣质量损失 |
| R2 | 24 dev原问题+48新test构造候选；1,080待标关系、692上下文；专家qrels0 | 独立Hit@5≥85% | 未测，点估计/区间均null |
| R3 | 正式0；本轮教师生成0、费用0；样本接地率/区间未测 | ≥20,000，专家样本接地≥90% | 未完成，门禁/外发用途/具体预算与真实校准仍缺 |
| R4 | 当前460待审span题、4维各115、农药0、专家正式0 | ≥500正式、≥4维、≥100农药 | 未完成；候选数量缺40、农药缺100，正式数量缺500 |

统一入口：[release_manifest.json](release_manifest.json)，机器结果：[report.json](report.json)。本机[达标页面](http://127.0.0.1:8767/#acceptance)和`/api/evaluation-candidates`可见当前候选状态。源码与协议见[复核说明](../../data/consultation-annotation.zh-CN.md)、[ADR-0022](../../adr/0022-original-splits-and-annotation-readiness.md)。不能把字面未命中缺陷当成语义、质量或专家通过。

## 实查与处理

旧R2开发池的240关系中140条来自普通QA；实际证据227 train/4 dev/9 test。它们仍是历史候选，不充作合格证据或正式R2。新池严格按查询dev/test访问对应原文拆分，剔除train及dev里的旧R4保留族。源库默认802,956原文实际为723,537 train、39,596 dev、39,823 test；dev另排除213条旧R4保留族后39,383，test39,823，共79,206标注候选。每条缺quality_evidence_ref，正式闸门均被拦下。实际来源族、文档没有跨拆分；这不等于跨语种/语义泄漏已校准。

旧R4的590题全部标test，但逐项精确匹配原文后为542 train/28 dev/20 test，383族实际350 train/18 dev/15 test。570题为拆分不符隔离建议，20题仅拆分一致仍待专家；原文和旧QA字节不变。逐条文件在`data/processed/retrieval-annotation-scope/retrieval-annotation-scope-20261104-01/r4-split-proposals.jsonl`。未擅自重标原文或把题转开发集。

从实际test证据重建的`r4-test-source-candidates-20261104-01`有519候选/59农药，来源/跨度初检通过。但有限字面复查标记102条：25个普通词组当实体、27个无辨识度的引用线索、50个没有农药线索的句子套农药提问。保留题与逐项构造处置，未作为当前合格材料。

更严格的`...20261104-02`产生460题/农药0；独立原文审计发现57条引用用了空白规范化句而非原文，退出1，未激活。原构造代码和失败manifest已冻结在`docs/ai-sessions/2026-11-04-r4-span-failure/manifest.json`。修复使用新run `r4-test-source-candidates-20261104-03`，460条实际test/精确原文答案/来源族最多2条均通过，279来源族，有限字面检查0标记。四维标签、实体类型、农业相关性、条件时效与语义仍待专家。该版与旧590题存在11个完全相同问题，已公开为跨版本复核限制；不叠加版本，不因此声称独立性。当前规则下未生成农药候选，不能推断全库没有适用材料，规则召回与误删尚未校准。

765个历次冻结候选族（含失败/疑点版本）采用保守并集，不因隔离释放训练资格。蒸馏CLI不能用空附加排除覆盖活动清单；教师试点在provider前检查门禁与排除版本。真实CLI合成负例：不传排除本可机械通过的1条样本，在当前765族清单下候选0/隔离1/正式0。该负例明确synthetic，不充作蒸馏数据。顺便修正旧试点元数据在计算通过率前引用该变量的问题；未执行任何真实生成。

## R2审核包与指标

新test48题为24中/24英，连同旧dev为38中/34英，16个安全问题。诚实记录项目AI辅助构造、作者已有项目上下文，检索前冻结；未冒充独立农户采样。跨集5字符Jaccard≥0.25未见候选，不代表语义去重召回或零语料接触。没有复制旧R4问题/答案，没有提升旧dev为test。

每题BM25 top10+确定性随机非top10五例，共720+360=1,080；评分排名只在trace，盲审包无rank/score。相关性与可答性均为null。真实受控审核需原文依据、池外检索、独立性、身份/授权、时区日期与版本；农药双人，分歧待裁决。空roster和空reviews真实导入后72题/1,080关系全待审，`--require-reviewed`退出2，正式R2仍0。新R4空复核导入460题、真实expert_verified0。没有计算虚假的命中率、接地率或区间。

## 验证与使用

本机解释器 `/opt/anaconda3/envs/raed-agritrust-migration/bin/python` 3.13；测试复用既有隔离mwparserfromhell0.7.2，未安装依赖。命令中的`python`须指向该兼容环境。

```bash
PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src python -m unittest discover -s tests -v
PYTHONPATH=src python scripts/verify_annotation_release.py --root . --manifest docs/research/retrieval-split-remediation-20261104-01/release_manifest.json
PYTHONPATH=src python scripts/verify_annotation_release.py --root . --manifest docs/research/retrieval-split-remediation-20261104-01/release_manifest.json --integrity-only
PYTHONPATH=src python -m raed_agritrust.cli verify-all --root .
```

完整851项回归通过。默认候选验收诊断退出2（未完成），显式完整性模式退出0（只证明候选完整性），篡改绑定清单实际负例退出1。该工具仍是当前候选诊断/完整性验证器，**未来正式R1–R4合格发布证明验证器仍须补齐，当前不能放行**。旧`data-completion-20261103-02`基线验收在当前指针下退出1，正确拒绝旧快照，不能用于当前状态。

独立审计重新逐行检查802,956原文、79,206成员和1,080个包关系/692上下文，4个中英文dev/test BM25按原文token独立标量复算ID与分数一致。这不是农业检索准确率。11个新/改CLI的`--help`实跑通过（前10个批检，新验证器另检）。Node语法检查通过。真实HTTP当前460/0、R2 72/1080、保留族765；看板PID4120。当前Mac锁屏、browser.user不可用，本轮无页面截图或视觉通过声明，HTTP及脚本实际验证已完成。

实际重跑使用新ID，不能覆盖目录：

```bash
PYTHONPATH=src python scripts/audit_consultation_annotations.py --root . --pool-manifest data/processed/retrieval-review/retrieval-review-20261104-01/manifest.json --output data/processed/retrieval-annotation-audit/NEW_ID
PYTHONPATH=src python scripts/build_r4_test_candidates_v3.py --root . --annotation-scope data/processed/retrieval-annotation-scope/retrieval-annotation-scope-20261104-01/manifest.json --run-id NEW_ID
PYTHONPATH=src python scripts/audit_r4_test_sources.py --root . --release data/eval/NEW_ID --output data/processed/r4-source-audit/NEW_ID
```

构造器不自动激活。确认来源/构造/审核报告后原子替换候选指针；正式指针未建立。活动候选指针有旧run绑定可回滚，族排除仅追加，不随回滚缩小。

## 仍须继续

1. 定向补合法、可定位且现行适用的登记标签/农技原文，补R1角色上界缺口与农药材料；逐用途权利不能靠全局完成授权替代。
2. 补农业语义质量/语言混淆、实体类型/主体与适用条件、跨语种和改写近重复召回及误删/漏放校准。字面规则只覆盖有限缺陷。
3. 真实专家到位后审核现有包、池外证据、独立性、分歧裁决及安全场景；不能伪造当前不存在的人。正式R4需完整≥500/≥100及不同安全行为，不能全拒答凑数。
4. 补正式合格索引与全量成员证据、正式数据发布验证器及训练数据导出；实际R2冻结测量尚未进行。
5. R3继续补最小可审核来源/外发范围、具体货币预算、持久请求与费用账本、真实语义三关和专家抽样。在真实门禁条件齐全前不调用、不改`.env`。先前有限试点授权保留，不重复索取，但不等于无限费用/外发许可。

本轮无网络获取、付费模型调用、GPU或新原件；raw扩展清单无新增需求。所有日志/草稿/原始文本/审核包在`data/interim/retrieval-review-20261103-02/_*`与上述data目录，只在本地。来源与用途延用上一稳定审计，新代码/候选不新增权利。
