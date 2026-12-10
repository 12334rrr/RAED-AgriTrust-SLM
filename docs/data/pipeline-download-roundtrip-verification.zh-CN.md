# 采集流水线下载：删除—重下—比对验证报告

日期：2026-12-10。范围：`configs/acquisition/*.json` 中已登记且 `rights.download=yes` 的公开原始来源，落盘目录 `data/raw/pipeline-download/`。看板下载中心所有"下载"动作都调用 `scripts/run_public_acquisition.py` 从原始 HTTPS 源流式下载，不经过看板数据库导出。

## 基线定义

"可恢复数据"严格限定为采集流水线产物，即 replay 路径下的原始文件。`data/raw/external/hse`（158 文件）、`data/processed`（252G）、`data/interim`、`data/quarantine` 等历史研究数据**不是**下载链路产物，删除后无法靠点击下载恢复，本次未触碰。

| 来源 | 对象数 | 落盘字节 | SHA 可校验对象 |
|---|---:|---:|---:|
| hse-authorisation-notices-20261104-01 | 84 | 14,079,983 | 8 |
| hse-authorisation-products-20261104-01 | 50 | 601,102 | 3 |
| hse-authorisation-products-20261104-02 | 49 | 588,953 | 49 |

合计 183 个已落盘对象，15,279,038 字节。第 184 个对象 `product-32113` 因上游页面内容变更被 fail-closed 拒绝（见下）。

## 验证方法

1. 通过页面"流水线下载"按钮触发的同一 API（`POST /api/pipeline-download/start`）逐来源下载，建立哈希基线（路径 + 字节 + SHA-256）。
2. 将 replay 文件移入隔离备份区，确认源目录消失、replay 文件数归零、磁盘可用空间增加。
3. 再次点击下载，重新从原始 HTTPS 源流式拉取。
4. 对恢复后的每个文件重算 SHA-256 与字节数，与基线逐项比对；同时核对来源清单与样例浏览接口完全一致。

## 验证结果

| 来源 | 删除前 | 恢复后 | 字节级一致 | 路径集合一致 |
|---|---:|---:|---:|---|
| notices-20261104-01 | 84 文件 / 14,079,983 B | 84 / 14,079,983 B | 84/84 | 是 |
| products-20261104-01 | 50 / 601,102 B | 50 / 601,102 B | 50/50 | 是 |
| products-20261104-02 | 49 / 588,953 B | 49 / 588,953 B | 49/49 | 是 |
| **合计** | **183 / 15,279,038 B** | **183 / 15,279,038 B** | **183/183** | **是** |

页面/看板展示基线：`/api/pipeline-download/sources`（3 个来源，对象数 84/50/50）与 `/api/download-catalog`（6 个数据集，records 与 bytes 全量）在删除前后**完全一致**。样例接口每页 10 条正常。

## 发现并修复的真实问题

验证过程暴露 4 个问题，均已修复并加回归测试：

1. **瞬态 TLS 超时使批量下载卡死**：源站偶发 SSL 握手超时，`Queue.run()` 在无就绪任务时直接退出，retry_wait 对象留到下一轮，17 分钟仅下载 1 个对象。修复：仅对瞬态网络错误（含 timed out / handshake / connection reset 等）在同轮等待重试，长退避（429/503 Retry-After）仍留给后续运行。修复后批量下载 3 分 20 秒完成 50 个对象。
2. **孤儿登记锁导致后续下载全部失败**：中途 kill worker 留下 `dashboard-raw-extensions.lock`，使所有登记抛 `FileExistsError`。该锁为运维残留，清理后恢复；锁的 fail-closed 语义与测试保持不变。
3. **删除文件后重下显示"假完成"**：队列仍标记 `downloaded_verified`，但文件已被删除，新任务秒退且 0 字节。修复：`Queue.connect()` 以文件为真相来源，若 verified 对象目标文件不存在则重置为 retry_wait。
4. **重试成功后仍显示"失败"**：任务日志保留瞬态错误行，`queue_failure()` 把所有历史错误都当最终错误。修复：按对象取最后一条结果为最终态；并让磁盘 verified 状态优先于中间快照状态。

回归测试：`tests/test_global_acquisition.py` 20 项、`tests/test_pipeline_download.py` 7 项全部通过。

## 诚实边界：上游内容漂移

`product-32113` 在采集计划冻结后源站内容发生变化：期望 12,166 字节 / SHA `f9040ad9…`，当前源站返回 12,149 字节 / SHA `ae49fac6…`。采集队列按 sha256/字节 fail-closed 拒绝，未做任何哈希或字节覆盖。该对象不计入字节级一致比对，保留为待办：需要重新确认内容、用途权限并刷新采集计划后才能下载。正式 R1–R4 验收状态未改变。

## 项目整理

- 两个已完成使命的临时克隆（`RAED-AgriTrust-SLM-source-download-2`、`-3`，共约 1.2G）移入系统废纸篓，可恢复；`Code/` 下只保留主仓库。
- 验证隔离备份在确认与恢复数据 100% 一致后移入废纸篓。
- 9492 个 `*.lock` 中绝大多数为历史流水线完成标记，未删除；2 个空目录为历史产物，未删除，避免影响功能与数据存储位置。
- 基线证据（before/after JSON、上游漂移记录）保留在 `data/interim/roundtrip-baseline-20261210/`，按项目规则不进入 Git。
