# 2026-11-05 全库存逐用途数据基础交付会话

本记录只保存可见需求、决策、实际命令/结果、失败与修正、版本、限制和下一步；不是客户端完整聊天导出，不含隐式思维链。基线 HEAD `2ac03a6`，remote `git@github.com:12334rrr/RAED-AgriTrust-SLM.git`（private，SSH）。

## 用户可见需求（原话）

「请在本地项目中工作：/Users/wangchunbo/Code/RAED-AgriTrust-SLM 完整读取并执行：prompts/WORKBUDDY_DATA_FOUNDATION_HANDOFF.zh-CN.md。先读取 AGENTS.md 和 .claude/CLAUDE.md，从当前活动数据快照及最新稳定审计接续。实际完成数据基础处理的代码实现、全量运行、验证和可用交付，不要只返回计划，不重复从零下载，不只展示已有数量。持续推进已授权且可独立完成的工作。普通可自动核验的数据不要统一等待专家；真正缺失的授权、专家依据必须如实隔离和记录。处理结果必须能查看、检索、下载和实际加载。保持项目private，不覆盖冻结历史，不默开教师门禁或默认付费、外发数据。只有R1–R4全部具备合格证据时，才能宣布数据部分完成。」

会话中另有一次上下文压缩，用户要求生成结构化总结；本轮随后按「基于总结继续、保持同等细节与帮助程度」接续实施，未改变原始目标。

## 启动实查

完整读取 `AGENTS.md`、`.claude/CLAUDE.md`、`README.md`、`docs/requirements.md`、`docs/architecture.md`、`docs/ai-sessions/README.md`、两份旧执行提示词、7 份 `docs/data/*` 数据说明、交接文档全文（17 节 353 行）。另通过只读研究代理实际读取 ADR-0006/0017/0022/0026–0031、三份 protocols、source-math/knowledge-quality 文档说明及四个 `docs/research/*` 目录的报告与 external-artifacts 清单，共 44 个文件；结论是无实质冲突，但 ADR-0006 的终态枚举含 `rejected`（本交付采用 4 种更保守子集，理由写入数据卡）。

Git 干净、HEAD `2ac03a6`、SSH remote 正确、Python 3.13.9、磁盘 164 GiB 可用；8767 看板 PID 84089（cwd 为项目根、项目 conda Python、run-id `rebuild-20261020-01-full`）。18 个活动指针与交接表逐项比对。严格就绪审计 `data-readiness-20261105-02` 为 R1 正式 0 / R2 未测 / R3 0 / R4 0。已有出口 CPT 129,548、SFT 97、阅读 11,408 全部实查可用。

## 关键决策

1. 主题/研究主体规则不是关键词命中即删：保留药用植物/生物质作物、中草药栽培、CROP 基因名、机构署名、伦理声明与原文歧义（不改写 `SRL-treated patients`）；隔离心理健康人口研究等非农研究主体。
2. 所有新数据用唯一 run ID + 冻结输入绑定（bytes/mtime_ns/SHA-256）+ 全量 verify + 原子激活；源码被旧 manifest 绑定时不改旧文件，改用新版本文件/适配器。
3. 六用途独立判定，`index=yes` 不推导 train/distill/external_teacher；来源层有 train/distill/外发 eligible 决定但片段仍 `pending_semantic_validation`，行级保持 unknown。
4. 用途规则可用与正式 R1–R4 严格分开；全部记录显式 `false`，不伪造专家、qrels、教师生成或正式计数。
5. 评测保留 765 族、主题掩码、词面近重复（仅无数字/条件差异）分别落盘；语义重复召回等保持 `not_measured`。

## 实际代码与数据版本

新增：`src/raed_agritrust/topic_scope.py`、`paragraph_topic_remediation.py`、`data_foundation.py`、`topic_scope_mask.py`；`scripts/release_topic_scope.py`、`release_paragraph_topic_scope.py`、`data_foundation.py`；`configs/data/topic-scope-20261105-01.json`、`paragraph-topic-remediation-20261105-0{1,2}.json`、`data-foundation-20261105-01.json`；`tests/test_topic_scope.py`、`test_data_foundation.py`、`test_topic_scope_mask.py`；`dashboard/static/data-foundation.{html,js}`；`docs/data/data-foundation.zh-CN.md` 与本轮 research/会话记录。

修改：`dashboard/candidates.py`（主题掩码前移 + 复核范围 + 失败关闭）、`dashboard/server.py`（5 个 API + 2 个静态资源）、5 个静态页面导航、`README.md`、`tests/test_candidate_browser.py`（夹具补冻结主题发布）。

活动指针：`active-topic-scope.json` → `topic-scope-20261105-03`；`active-paragraph-cpt.json` → `paragraph-topic-remediation-20261105-02`（129,397 段）；`active-data-foundation.json` → `data-foundation-20261105-01`（manifest SHA `0b79ce299f25e7ee9…`）。

## 失败与修正（真实发生）

- 早期 topic/CPT 版本因 quarantine ID 未排序、候选 DB 字段比较不一致、修改源码后 `frozen evidence changed` 等失败；按不可变版本规则保留旧版本，用新 run ID 重建，最终采用 `-03` / `-02`。
- `data_foundation.py` 曾出现 `readiness_manifest` / `readiness_report` 配置键不一致；统一为 `readiness_report` 并加入配置一致性测试。
- 完整回归首次 985 项中有 3 个错误：`candidates.py` 无条件读取 `active-topic-scope.json`，测试夹具没有该指针；夹具补上冻结主题发布后修复。
- **最重要的真实缺陷**：看板候选范围返回 503。`topic_scope.py` 导入的 `selection_view.verify`（绑定 ref → Path）被同模块后面定义的 `verify(root, manifest)` 遮蔽，`apply_candidate_mask` 把 dict 当路径传入抛 `TypeError`。该文件被 5 个不可变版本绑定为冻结证据，故未改动，而是新增 `topic_scope_mask.py` 修正适配器并让看板改用；同时新增真正调用掩码的回归测试（旧测试只复刻 SQL，因此没发现该缺陷）。
- zsh 未对未加引号变量做单词拆分导致一组 CLI 查询测试脚本报错；改用显式数组重跑，CLI 本身无误。

## 真实运行与结果

build 90 秒 exit 0（15 个产物约 4.9 GB）；verify + 原子激活 exit 0（802,956 行逐条重放一致）；批加载 802,956 行 / 12,547 batch；下载 140,513,472 bytes SHA 一致；逐用途查询、篡改/旧 view/非法参数失败关闭；活动指针篡改后 CLI 与 HTTP 同时拒绝、原子恢复后字节完全一致并重新可用；991 项 unittest exit 0；`git diff --check` exit 0；严格就绪审计 `integrity=passed`、退出码 2（预期门禁，未改计数）；`verify-all` 与提交推送结果见本会话 manifest 与最终回复。

重启 8767 服务前用 `lsof` 核对 PID/cwd/可执行文件/监听端口及归属，先 SIGTERM 再以 `scripts/start_data_dashboard.sh --port 8767` 重启（新 PID 43443）。重启后 HTTP：页面 200、5 个 API 200、流式下载 SHA 一致、旧 view 400；候选掩码 `engineering` 1,011,524 / `agri_candidate` 802,794 / `math_safe_candidate` 778,757 / `topic_scope_review` 162，且 `total_length` 同步变化证明掩码在 N/DF 之前；隔离 ID 在默认上下文被拒、在复核范围可读。

未新增外部下载、未登记新原件，因此没有新增来源 URL 或 `dashboard-raw-extensions.json` 条目；既有登记未整体替换。

## 限制与未完成

R1 正式合格 0（目标 ≥1,000,000）、R2 Hit@5 与区间未测、R3 正式蒸馏 0 且接地率未测、R4 正式 0（460 候选/4 维/农药 0）。dev/test 无放行数据。误删/漏检率、语义重复召回、农业事实准确率、数学语义、语言金标、自动判定误差均 `not_measured`。真实领域专家（农药双人复核）、正式任务书、48GB 单卡、付费/外发授权、R7 口径仍缺。未开启教师门禁、未改 `.env`、未调用 Ark/DeepSeek、未打印密钥、未付费、未外发数据。

**因此不宣布数据部分完成。**

## 下一步（独立可继续）

按 `docs/requirements.md` 补 R1 实质质量证据与校准、R2 真实 qrels 与独立评测适配器、R4 农药剂量原件与双人复核/裁决导入、R3 调用前工程，并按许可与覆盖缺口定向补源；复现入口见 `docs/data/data-foundation.zh-CN.md` 与 `docs/research/workbuddy-data-foundation-20261105-01/validation.json`。大文件按 `external-artifacts.json` 留本机完整对象，不切块、不上传。
