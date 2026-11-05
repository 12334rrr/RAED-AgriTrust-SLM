# 2026-11-05 全库存逐用途数据基础交付 · 本轮进展

用户原话（本轮起始）：「请在本地项目中工作：/Users/wangchunbo/Code/RAED-AgriTrust-SLM，完整读取并执行 prompts/WORKBUDDY_DATA_FOUNDATION_HANDOFF.zh-CN.md，先读取 AGENTS.md 和 .claude/CLAUDE.md，从当前活动数据快照及最新稳定审计接续。实际完成数据基础处理的代码实现、全量运行、验证和可用交付，不要只返回计划……只有 R1–R4 全部具备合格证据时，才能宣布数据部分完成。」

## 实际新增/修订/隔离的数据

- 主题/研究主体范围：从 `topic-quality-20261105-01/_probe.json` 的 129,548 段诊断出发，形成有反例（药用植物/生物质作物、中草药栽培、CROP 基因名、ImageJ 机构署名、伦理声明、原文歧义逐字保留）的规则，发布不可变 `topic-scope-20261105-03`：扫描 129,548 段、隔离 151 段、候选侧扫描 1,051,981 行定位 162 个成员，SFT 97 组与阅读库 11,408 条实测零重叠。
- CPT 新版本 `paragraph-topic-remediation-20261105-02`：按 ID 移除 151 段，剩 129,397 段 / 5,453 篇，重导 records/cpt-train/eligibility/rights/16 分片索引，完整源回放与通用 `ParagraphData` 加载通过；旧版本不覆盖。
- 全库存逐用途交付 `data-foundation-20261105-01`：把冻结的 **802,956 条**资格记录逐条落盘为四种非空终态（accepted_auto 699,072 / metadata_only 75,922 / quarantine 25,876 / duplicate_linked 2,086），六用途独立判定；`download=yes` 777,080、`index=yes` 701,158，train/distill/redistribute/external_teacher 行级一律 unknown。41 批次、296,639 来源族、23,780 条权利决定（23,771 去重来源）。主题掩码 162 个成员全部传播；765 评测保留族隔离 3,134 行；3,305 条无数字/条件差异的词面关系做 duplicate_linked，999 条有差异的不关联。
- 全部 802,956 条保持 `formal_R1_qualified=false`、`human_review_performed=false`、`expert_verified=false`、`teacher_distillation=false`。`report.json` 明确 `formal_R1_R4_completion=false`。dev/test 没有任何 `accepted_auto` 行，**本交付未放行评测数据**。

## 真实可消费出口

`/data-foundation` 页面 + 5 个只读 API；`purpose-qualification.sqlite`（可查询）、`purpose-qualification.jsonl`（1.28 GB 流式）、四种终态非空 ID 清单、8 份报告、`delivery-index.json` 统一索引、`manifest.json` 全量绑定；CLI `scripts/data_foundation.py` 提供 build/verify/active/summary/query/detail/export/reports/batches。全部产品可查看、检索、下载并批加载。

## 本轮发现并修复的真实缺陷

看板候选范围返回 503：冻结的 `topic_scope.py` 从 `selection_view` 导入的 `verify`（绑定 ref → 已校验 Path）被同模块后定义的 `verify(root, manifest)` 遮蔽，`apply_candidate_mask` 把 dict 当路径传入并抛 `TypeError`。因该文件被 5 个不可变发布版本绑定为冻结证据，未改动原文件，新增带版本的 `topic_scope_mask.py` 适配器复用同一份冻结 `candidate-flags.sqlite` 与同样的掩码顺序；`dashboard/candidates.py` 改用适配器，并在活动主题指针缺失时明确失败关闭。新增 `tests/test_topic_scope_mask.py` 真正调用掩码实现（此前测试只复刻 SQL，未能发现该缺陷），并让候选浏览器夹具提供冻结主题发布。

重启后实测：`engineering` 1,011,524（基线不掩码）、`agri_candidate` 802,794（= 802,956 − 162）、`math_safe_candidate` 778,757（原 778,915）、`topic_scope_review` 162；`total_length` 同步变化，证明掩码在 BM25 N/DF 之前生效。主题隔离 ID 在默认范围上下文返回 400、在复核范围返回 200。

## 运行与验证

全量 build 90 秒 exit 0；verify + 原子激活 exit 0；完整批加载 802,956 行 / 12,547 batch；140,513,472 bytes 下载后 SHA-256 与 manifest 一致；逐用途查询、篡改/旧 view/非法参数失败关闭；活动指针篡改 → CLI 与 HTTP 同时拒绝 → 原子恢复字节完全一致 → 两者重新可用；991 项 unittest exit 0；`git diff --check` exit 0；HTTP 页面/API/流式下载全部通过。严格就绪审计仍为 `integrity=passed`、退出码 2、正式 R1–R4 未完成，未改任何计数或布尔值。

完整命令与结果见 `validation.json`；大文件（约 4.9 GB）按 `external-artifacts.json` 记录完整 path/bytes/mtime_ns/SHA-256，保持单一完整对象留本机，不切块、不上传。

## R1–R4 状态

- R1：正式合格 0 / 目标 ≥1,000,000，实质语义质量证据不足。
- R2：Hit@5 与置信区间 **未测（null）**；24 dev / 48 test 构造候选、1,080 待标关系、真实专家 qrels 0。
- R3：正式蒸馏 0，接地率 **未测**；门禁未开、无 provider 调用、无生成回执。
- R4：正式 0；460 候选 / 4 维 / 农药 0，缺真实领域复核与双人裁决。

误删率、漏检率、语义重复召回、农业事实准确率、数学语义、语言金标、自动判定误差全部 `not_measured`。36 个 `potential_cross_split_members` 实测均不在本交付 802,956 行内，未放行任何跨拆分成员，但不等于泄漏已全局测量。

## 仍需真实授权/外部条件

真实农业/农药领域复核人（农药需双人及分歧裁决）、正式任务书、48GB 单卡、批量付费 API 与数据外发授权、R7 口径确认。Ark→DeepSeek 顺序与 `RAED_TEACHER_ENABLED` 门禁保持不动；未改 `.env`、未打印密钥、未付费、未外发、未新增外部下载。

## 下一项独立工作

按 `docs/requirements.md` 继续补 R1 实质质量证据与校准、R2 真实 qrels 与独立评测适配器、R4 农药剂量原件/双人复核包、R3 调用前工程（仍不实际外发），并针对许可/覆盖缺口定向补源；不要把本轮工程可用数改名或改布尔值制造正式合格量。
