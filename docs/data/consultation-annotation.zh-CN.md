# 咨询与R4候选复核入口

当前稳定版本、真实计数及接续命令见 `docs/research/retrieval-split-remediation-20261104-01/progress.md` 和同目录 `release_manifest.json`。真实文本、身份记录、审核记录及SQLite均留受控本地；Git只保留代码、方案和结论/哈希。不能用24条历史开发问题代替独立测试。

`configs/retrieval-annotation-v2.json` 在本次池化前冻结；旧v1配置保留。dev原文39,383条、test原文39,823条；排除train及旧R4非test保留族。源库质量未合格，所以这里是待标候选空间，不是正式评测索引。source split来自原文，不能在题目/标注表中重写。

## R2文件与复核

本地 `data/processed/retrieval-review/retrieval-review-20261104-01/`：

- `query-review.jsonl`：72个问题，答得出与否及独立性均为null/待审；原dev24条原文不变，新test48条为项目AI辅助构造，并非农户实录。作者已有项目上下文，尚不能证明语义独立。
- `evidence-review.jsonl`：1,080个query-chunk关系，盲序，不含rank/score。`record`是精确原行；`context_id/context_sha256`连接`contexts.jsonl`的692个入库上下文。排除/缺失跨度保持缺口，不能补回未获准原文。
- `pool-trace.jsonl`：720条BM25 top10+360条确定性随机非top10。评审先看盲包，追踪文件供复现，不据排名自动打分。

相关性2=直接且实质回答咨询及所述条件；1=直接支持必要子问题，仍需其他证据/澄清；0=无可用证据（包括只提到同一种作物）。未标注为null，不能补0。正相关须在当前chunk中给`evidence_span:[start,end]`和逐字`evidence_quote`，使用原文Unicode字符坐标。

审核JSONL每条：`target_type(query|evidence), target_id, item_sha256, reviewer, reviewed_at(含时区且非未来), decision(accept|revise|quarantine), basis`。query接受还需实际布尔`answerable, independence_approved`及`outside_pool_search_record`受控文件绑定（path/sha256/bytes/mtime_ns）；记录应包含检索范围/版本、检索策略、未命中排查、相关证据与限制，不能用“top10没有”证明不可答。evidence接受需实际整数`relevance:0|1|2`，正分需精确跨度。修订不得篡改原包，另建版本。

roster为`{"people": {...}, "synthetic": false}`。每个真实人应为`role:domain_expert`，含受控`authorization_evidence`及`independent_identity_ref`绑定。哈希不证明其身份或资质；仍须独立核实。当前无真实人，不提供虚构名字。测试合成人员必须显式synthetic，不能计真实评审。普通题至少1人，农药题至少2个独立人；重复人拒绝，分歧保持pending_adjudication，无自动多数票/裁决。全部池内关系未完成、可答无正相关、不可答却有正相关均不可完成该题审核。

```bash
PYTHONPATH=src python scripts/import_consultation_reviews.py --root . \
  --pool-manifest data/processed/retrieval-review/retrieval-review-20261104-01/manifest.json \
  --reviews data/interim/REVIEW_RUN/_reviews.jsonl --roster data/interim/REVIEW_RUN/_roster.json \
  --run-id consultation-reviews-NEW_ID --require-reviewed
```

该模板须替换真实受控文件与新ID。0=标注就绪，2=仍有待审，1=异常；**即使全部标注就绪也不是正式R2资格**。当前证据质量未合格，导入器始终不输出正式R2结果，Hit@5及区间保留null。reviewed-qrels仅用于复核，不能直接加入正式测量；可答题保留0级关系，不可答不造正qrels。

## R4与训练隔离

以活动候选指针及来源/构造审计的review-packet为准；旧590、首轮519、失败版和修正版不能相加。不可答背景只在source_bindings的background_not_gold中，gold_evidence必须空。实体、农业相关性、答案核心主张、适用条件/时效、四维标签和安全场景均仍待真实复核；遮蔽题不能代表自然咨询覆盖。

`data/manifests/active-evaluation-reservations.json` 采用所有冻结版本来源族保守并集。`audit_distillation_samples.py`读取它；`--excluded-families`只能再增加排除，传空文件不能取消。教师试点同样先查门禁和该清单；不代表已补齐预算账本、语义三关、正式蒸馏或SFT导出。

本机看板 `http://127.0.0.1:8767/#acceptance` 及 `/api/evaluation-candidates` 展示冻结候选审计与真实待审量，正式R1–R4均未完成。大文件/原始咨询/身份记录不进Git。
