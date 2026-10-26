# AGRIS摘要的独立自动发布入口

按ADR-0007处理具体XML包的`dc:title`、`dc:description`元数据，不获取其链接指向的全文，不推导训练、蒸馏、再分发或外部教师权限。当前版本只提供自动研究摘要索引，不能用其数量证明R1或独立R2。

来源依据包括[FAO专门ODS说明](https://www.fao.org/agris/agris-ods)、[FAO发布说明](https://aims.fao.org/index.php/news/fao-releases-agris-open-data-set-enhance-global-access-agricultural-knowledge)及逐包哈希、实际Dataset许可头。官方[提供者说明](https://aims.fao.org/news/how-submit-data-agris-instructions-data-providers)列出Description/abstract元数据属性，也说明不收集关联全文。旧页面的CC BY3 IGO与新ODS的CC BY4差异保留，不能将适用范围推广到所有出版物。

`scripts/release_agris_metadata.py`与`auto_release/agris_metadata.py`执行以下检查：

- 必须有已完成规范化标记及report_done；数据库以只读方式打开，发布前后重核SHA；失败产物留interim，成功产物原子移动到新输出ID，不覆盖旧发布。
- 每个选择包必须在范围证据和包头审计中，两套SHA、实际原件字节/哈希、Dataset类型、CC BY4和metadata复用文字一致；官方证据缓存也逐一核对哈希。
- 逐候选chunk核对父记录、原文位置和hash。重新核验AGRIS摘要字段组合及边界；纯题录、短摘要、未支持语言、版权异常、个体许可不一致、含农药或施用风险信号的记录隔离。继承基线domain、质量、benchmark和来源族拆分，机器判断不冒称专家事实正确性验证。
- 摘要长度/语言辅助规则和正文交集阈值冻结在配置中。该启发式尚未校准误拒/漏放；不表示英文词出现即证明农业内容正确。低风险摘要不强制为每条另找第二篇论文。
- 全量配置额外冻结此前7份索引语料。规范化文本完全重复和观测到的来源族拆分冲突会隔离；无family的旧语料数量另报。该检查不替代完整语义、翻译近重复及来源族召回测量。
- 逐用途decision保存在本地；实际构建BM25，并从全部索引SQLite分片读取IDs与所有准入IDs比较。源码/规则/输入/语料SHA随结果记录。query smoke不是独立检索命中率。

整包校准入口（已执行完成，不应覆盖重跑）：

```bash
PYTHONPATH=src python scripts/release_agris_metadata.py \
  --base-run global-agris-calibration-20261026-01 \
  --output-id global-agris-calibration-20261026-index
```

该运行使用最初版本模块；执行前的模块SHA保存在其`_release-binding.json`，原始模块同哈希副本在`data/interim/agris-release-20261026-01/_pilot-module-v1.py`。后续新增全局精确排除与机器依据字段，未覆盖该校准结果。需重跑时用新ID及当前代码，结果与初始版本分别比较。

982包完整批次的真实后台命令：

```bash
PYTHONPATH=src python scripts/release_agris_metadata.py \
  --base-run global-agris-normalized-20261025-01 \
  --output-id global-agris-full-metadata-20261026-index \
  --config configs/acquisition/global-expansion-20261024/agris-full-metadata-release-v2.json \
  --wait-hours 24
```

它实际等待完成标记，再对同一个完整批次发布；等待期间绑定脚本、模块和配置SHA，变更即拒绝执行。运行前核对实际PID与lease，勿重复启动。24小时只是本地运行时限，不代表任务或持续目标已经完成。

源XML、作者署名、数据库、语料、索引及逐条decision都留本地。Git仅保存程序、配置、台账及统计，单独克隆不能消费这些真实数据；需按原件URL/版本/hash及受控恢复说明准备输入。
