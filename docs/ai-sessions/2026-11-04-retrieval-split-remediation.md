# 数据优先：拆分、标注与构造缺陷整改

2026-11-04，本轮跨过本地午夜；起点HEAD `7641c9e`，工作区起点干净。总目标保持active，未标完成/暂停/阻塞。本记录是可见请求与执行摘要，不是客户端完整聊天导出，不含隐式思维链。

## 可见请求与范围

用户要求完整执行 `prompts/COMPLETE_DATA_FROM_CURRENT_BASELINE.zh-CN.md`，从活动快照/最新稳定审计实际处理、实现、运行和交付，不能只返计划；仅R1–R4全部有合格证据才宣布数据完成。用户另要求以项目总目标持续推进并使用可用权限/方法；仍不等于第三方逐用途许可、真实专家或无限费用授权。

本轮收到先前问题的明确答复（原话）：“先处理数据问题 先不进行完整的系统的问题”；“目前没有 先处理数据问题”。依上下文，暂无农业/农药领域复核人及48GB设备，继续数据，不重复索取专家/设备，不开展完整系统/R7/GPU验收。

完整读取共享`.claude/CLAUDE.md`、requirements、会话证据协议及完整执行提示，承接已读README/architecture/最新审计、整改提示、R2冻结协议与routing-v2。数据/原文/身份材料留本地受控存储；Git仅代码、结论、清单与内容寻址快照，使用配置的私有SSH远程。

## 实查、修复与实际失败

详细结果、实际参数、路径与限制见 `docs/research/retrieval-split-remediation-20261104-01/progress.md`、`report.json`、`release_manifest.json`，本session同时冻结这些文件及关键源码/清单。

- 工程快照仍 `global-selected-41-wiki-sections-20261103-index`，1,011,524工程片段、41批/17物理索引；原文角色上界804,407、默认原文候选802,956、正式确认0。未更改原文、工程选择、来源族、普通QA或标题/原文掩码。
- 旧R2池240关系有140普通QA、227 train/4 dev/9 test，旧24问题仍为dev。新test48题在本包检索前冻结，诚实标记AI辅助构造、作者已有项目上下文、非农户实录；语义独立性待审。
- 旧R4 590题虽全标test，原文实际542 train/28 dev/20 test；570给逐题隔离建议，20仅拆分一致仍待专家。旧items字节SHA仍 `dbe40b84d4ba2c368cb83a91f5b8a1e7fed8b42dd1856012c6ebc825f6ee26dc`，未重标原文/旧题。
- 第一scope尝试 `retrieval-annotation-scope-20261103-01` 因旧R4非test冲突失败，保留失败目录。v2成功run `retrieval-annotation-scope-20261104-01` 记录冲突、排除dev旧保留族，形成39,383 dev+39,823 test=79,206待标成员；全部无正式quality证据、闸门均阻断。源库实际723,537 train/39,596 dev/39,823 test；family/doc无原文跨拆分，不代表语义无泄漏。
- 新池 `retrieval-review-20261104-01`：72问题、1,080关系（720 top10+360随机非top10）、692上下文，盲包无rank/score，所有真标签null。空roster/reviews实导入72题/1,080关系全待审，require-reviewed退出2，正式R2及Hit@5/CI均未测。
- 新R4首版 `r4-test-source-candidates-20261104-01` 519/4维/59农药，来源绑定通过，但有限字面复查102疑点：25普通词实体、27无辨识度引用线索、50句内无农药cue却套用农药题。版本及逐题处置保留，不当当前稳定材料。
- 严格版 `...20261104-02` 460/4维/0农药，独立原文审计退出1，57引用答案为空白规范化句，不能逐字定位。未激活；原代码/失败MF已归档 `2026-11-04-r4-span-failure`。修复用新run `...20261104-03`：460实际test、精确原文答案、279来源族/每族最多2条，来源审计通过；有限字面检查0标记；4维各115，农药0。严格规则召回未知，不据此断言全库无农药材料；与旧590有11个相同问题，版本不能相加，独立性/语义仍待审。
- 最新R4空真实复核导入460题，expert_verified0。当前候选数量缺40、农药缺100；正式题仍0。没有虚构人、登记标签、PHI或施药剂量。
- 所有冻结版本（含失败/疑点）765族保守并集，换版/隔离不释放训练。CLI附加空排除不能绕过活动清单，教师试点在provider前查门禁/版本；缺清单不构造provider。修复旧试点通过率变量先用后赋值的问题，未运行真实生成。
- 当前765族下合成CLI负例：1条无canonical排除本可机械通过，启用guard后0候选/1隔离/正式0，明确synthetic不计训练。旧705族负例保留，当前用 `heldout-guard-negative-20261104-02`。
- 评测读取器拒绝null/string/int可答性、非整数/布尔相关性、重复qrels覆盖、可答全0相关性；保留正分旁的0级关系，不改冻结指标口径。

## 运行、验证和边界

解释器 `/opt/anaconda3/envs/raed-agritrust-migration/bin/python` 3.13，复用既有隔离mwparserfromhell0.7.2。未新装依赖、联网研究或下载新原件。日志/草稿/探针位于 `data/interim/retrieval-review-20261103-02/_*`，原始数据不进Git。

实际运行freeze、scope、pool、独立annotation audit、R4三轮构造/source audit/literal audit、空R2/R4复核导入、reservations、蒸馏guard负例。完整参数与成功/失败run见progress及本地日志，不覆盖旧run。独立审计逐行802,956原文、79,206成员、1,080关系/692上下文；4个dev/test中英原文token标量BM25复算ID/分数一致，不作为农业命中率。

最后完整命令 `PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests -v`：851项、5.958秒、通过。此前846/848/850阶段及失败夹具日志保留，未跳过失败。11个新/改CLI的help实际通过，既有Node对app.js语法检查通过。

`verify_annotation_release.py --root . --manifest docs/research/retrieval-split-remediation-20261104-01/release_manifest.json` 退出2（未完成）；加integrity-only退出0（仅候选完整性），坏SHA复制清单负例退出1。未来正式R1–R4完整合格发布验证器仍须补齐，当前工具不能放行。旧基线complete_data_baseline accept退出1，正确拒绝旧活动指针，不作当前验收。

看板重启前核验完整命令，仅停止本项目原PID1247/3374。当前健康PID4120、端口8767；HTTP200读到460/0、72/1080、765保留族。Mac锁屏、browser.user不可用，本轮无视觉检查/截图通过声明；实际HTTP和脚本核验通过，限制已记录。其他服务未动。

门禁实查false，`.env`未改；新教师请求、费用、GPU/训练均0。先前有限试点授权保留，不复问，但具体外发源范围/货币预算/持久账本与真实专家仍缺。没有新原件，raw扩展清单无新增需求。

归档前verify-all：117个session、1,542个快照引用通过，含本轮initial与span-failure中间冻结。本记录另以新session归档，随后再次verify-all，以实际输出为准。根目录白名单、差异及credential-shape核对通过；`.workbuddy/.cache`为.gitignore明确忽略的现存工具状态，按共享规则保留。Git数据目录仅新增3个活动manifest元数据指针，无原件/SQLite/JSONL/日志/roster/模型/密钥。

## 后续与交付状态

R1正式0/百万；R2真实Hit@5/区间未测；R3正式0/两万、专家接地与区间未测；R4正式0/500，当前候选460/4维/农药0。R1–R4均未完成。接续定向补合法现行登记标签/农技和R1来源缺口，继续语言/主体/条件、跨语种与语义泄漏校准、真实专家包/裁决、正式索引/发布证明与训练导出。缺专家不停止独立数据工程，也不伪造验收。

按已授权私有SSH远程提交/推送；最终SHA由包含本session manifest的提交反查，真实push结果在最终回复报告。本文件不自含最终提交SHA。总目标仍active，本轮交付不是总目标终止。
