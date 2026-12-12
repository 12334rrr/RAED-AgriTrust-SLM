# 看板独立加载与快照接入

## 用户可见要求

用户原话摘录：“**加工快照待挂载**状态和汇总接口返回 503。原始文件和历史汇总可继续查看。 进行修改优化不要出现任何的错误情况100%可烤可用后续的整个系统都会融入进去”。

本轮处理 8767 看板在正常未接入阶段显示接口错误提示，以及后续接入时的模块加载。继续遵守上一轮的数据和许可边界。归档为可见请求和验证摘要，未通过客户端导出完整对话。

## 决定与变更

- 基线 `1250938`。2026-12-07 严格审计和上一轮看板台账仍为课题指标证据。工作树原有的 `data/` 删除、未跟踪内容和 `src/raed_agritrust/raw_recovery.py` 修改保留。
- 原先入口并行请求全部接口，但在汇总请求被拒后走全局提示。现以 `/api/capabilities` 的 `snapshot.status` 与运行 ID 为准。仅当服务确认已校验快照，才读取汇总与索引状态。缺少快照期间，查看原件、影像、历史图表和独立模块的入口仍可使用。
- 原始库存、历史汇总、服务信息和能力检查独立完成。真实的连接失败可就地重试。历史图表失败时可以回到本机图表范围。快照已接入但缺少可绘图统计字段时保留规范记录和本机图表，并明确该图表的局部状态。
- 使用现有 launchd 服务 `local.raed-agritrust.dashboard-8767` 运行。旧启动脚本的后台进程退出后，用 `launchctl kickstart gui/<uid>/local.raed-agritrust.dashboard-8767` 恢复该服务。进程由 launchd 管理，仍只监听本机。
- 本轮无数据准备、训练、正式验收或发布写入。工作目录根未新增文件。正式统计数据和历史材料均保留，库存接口重新启动后只有扫描时间发生变化。

## 验证

- `PYTHONPATH=src python -m unittest tests.test_dashboard tests.test_raw_only tests.test_pipeline_download -q` 39 项通过。另检查 `node --check src/raed_agritrust/dashboard/static/app.js` 和提交差异。
- `node data/interim/dashboard-availability-20261212/_browser.mjs <本机快照夹具端口>` 7 项通过。覆盖实际首页、390 px 历史图表、能力检查延迟、历史读取失败与恢复、连接中断与恢复、接入快照后的规范记录，以及附加统计缺失时的本机回退。挂载路径使用 `tests.test_dashboard.DashboardTests` 的独立工程夹具。夹具没有历史汇总，浏览器保留该特定请求的真实 503，规范记录与本机库存仍可读。
- `node data/interim/dashboard-availability-20261212/_smoke.mjs --smoke` 25 项通过。另用 curl 核对本机 `/api/capabilities`、`/api/raw/overview`、`/api/historical-charts` 返回 200。直接调用仍未具备数据条件的 `/api/status`、`/api/summary` 返回 503。实际首页启动未发出这两个请求。
- 对账发现原始库存响应只更新 `scanned_at`，历史汇总与上一轮留存逐字节一致。证据与探针脚本保存在 `data/interim/dashboard-availability-20261212/`，没有进入 Git。

当前本机缺少已校验的实际加工快照。前端启用条件已用独立夹具验证，未来发布版本的实测仍以实际数据和对应权限为准。
