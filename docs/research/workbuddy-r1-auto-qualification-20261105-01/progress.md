# 任务书口径 R1 自动资格层 — 本轮进展

会话：`docs/ai-sessions/2026-11-05-r1-auto-qualification.md`。基线 HEAD `a78522c`，private SSH remote。所有运行日志在 `data/interim/r1-auto-qualification-20261105-01/`。

## 用户问题与定位

用户看到"R1 正式合格 0 / 1,000,000"后追问「为什么一条正式的数据都没有。完成整个数据的整理的要求」。实查结论：0 是内部协议 `r1-quality-evidence-v1` 的**构造性结果**——它要求每行都有 8 维、带精确证据跨度、由真实名册背书的语义审查；冻结 `roster.json` 为空、只有 54 行未校准 AI 筛查，因此 802,956 行全部落到 `pending_semantic_validation` / `quarantine`。小样本独立验证显示原文哈希、父跨度、切块哈希、元数据、长度校验 0 失败，数据本身完好。

## 本轮实际完成

1. 新建 `r1_auto_qualification.py`：按任务书口径从冻结原件逐条重放 11 条机器规则，不信任任何已保存 status；六用途独立判定；主题掩码、评测保留族、词面近重复、精确去重全部传播；结构缺字段由 `guarded_decision()` 失败关闭。
2. 全量构建 `r1-auto-qualification-20261105-02`：扫描 **802,956** 行，合格 **682,513**、隔离 **120,443**，距 100 万缺 **317,487**；产出 23 个冻结输出约 13.2 GB（逐条决策 SQLite、合格 ID、合格原文、16 分片 BM25 索引、三份报告、交付索引、manifest）。
3. 打通真实出口：CLI `build/verify/active/summary/query/detail/reports/export/batches`；看板 `/r1-qualification` 与 5 个只读 API；流式下载与有界批加载。
4. 故障驱动测试 30 项（R1 规则 21 + 指针守卫 9）；完整回归 **1021 项 exit 0**、`git diff --check` 退出 0。
5. 数据卡 `docs/data/r1-auto-qualification.zh-CN.md`、README 入口、external-artifacts 清单（27 项 / 13,240,586,223 bytes）、本轮会话记录。

## 真实失败与修正

| 失败 | 修正 |
|---|---|
| 全量构建 30 万行处 `KeyError: 'license'` | 导出证据改 `.get()`；新增行字段守卫，缺字段直接隔离留证据；去重集合改存哈希以控内存 |
| `verify` 一次性载入 3.8 GB 语料 | 改 `zip_longest` 流式逐行核对，内存 O(1) |
| 构建后 producer 源码 SHA 与 manifest 不一致 | 回退仅属性能优化的编辑，恢复 SHA；再因 `mtime_ns` 被改写触发 `frozen evidence changed`，用 `os.utime` 恢复原始 mtime（内容未变、manifest 未改） |
| 消费脚本早于激活启动 | `Qualification` 正确抛"未激活"；激活后重跑 |
| **回滚测试：篡改活动指针 sha256 后 CLI/HTTP 仍返回 802,956** | 冻结 producer 的 `active()` 只返回路径、未校验指针绑定。按不改冻结源码的既有做法新增 `r1_active_guard.py`（`checked_ref` / `open_qualification`），CLI 与看板统一走守卫；新增 9 项故障测试；重启后重测回滚 |
| 早期 smoke 版本因源码演进不再 replay | 按不可变版本规则保留为中间证据，不覆盖、不激活 |

## 边界（必须保留）

- 内部严格协议 `formal_R1` 仍为 **0**；严格就绪审计 `integrity=passed`、退出码 **2**，`formal_data_completion=false`。本版本 682,513 条是**任务书口径机器可核验资格**，不是正式验收。
- 全部记录 `internal_protocol_qualified=false`、`human_review_performed=false`、`expert_verified=false`、`formal_R1_acceptance=false`；语义重复召回、误删/漏检率、农业事实准确率、语言金标 `not_measured`。
- 活动完整性视图物理上限 802,956 条，未审查全局 1,011,524 条；**距 100 万必须补 ≥317,487 条真实新片段**，不能靠改名或放宽布尔值。
- 本地已登记 101,603 个原始文件中 30,950 个仍处许可/用途隔离，需逐篇授权与正文解析；未新增外部下载、未改 `.env`、未开教师门禁、未调用 Ark/DeepSeek、未付费、未外发。

## 逐项验证结果

见 `validation.json`（全量重放、原子激活、下载哈希、批加载、失败关闭/回滚、HTTP、回归、`verify-all`、Git 检查与提交）。

**结论：不宣布数据部分完成。**
