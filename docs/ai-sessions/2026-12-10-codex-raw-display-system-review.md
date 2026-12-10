# 2026-12-10 全来源尝试、五千条展示与系统复核

用户原话为“所有数据源都进行尝试 保证总和至少有5000条数据可以进行展示每个类型都要包含此外对整个系统进行检查查看是否存在问题 进行前端的润色优化”。此处保存可见需求及执行摘要，未导出客户端完整聊天。起点为私有分支 `codex/raw-dashboard-recovery` 的 `1d81f80`。保留已有的 1,168 个跟踪删除、71 个未跟踪报告和现有原始库存。

- 对历史基线的 28 个来源族、公网站点的 61 个发现目录和 17 个登记对象或公开端点进行探测。以受约束的 GET 对 11 个来源族已有获准计划的小对象复算历史 SHA-256，CGSpace、GOV.UK、HSE 匹配。其他探针结果保留 HTTP、内容变化或连接状态。源站参考和状态见 `configs/acquisition/dashboard-source-review.json`。不抓取用途未知的材料正文。CGSpace TXT 与 GOV.UK CSV 新增已核对的下载配置，2,555 个全量恢复候选，161,903 个待补。
- `python scripts/build_dashboard_raw_display.py` 回放 5,200 个不同 PMCID 的既有冻结登记并出具本机预览记录。登记只准预览公开元数据字段，读取时重新验哈希。用户操作中的公开内容数直接来自本机，跨来源及类型目录提供 164,448 个文件的元数据。另排除 10 个名称可判定为未完成的旧分片，原件没有移除。以运行中的 HTTP 接口完成 5,200 次逐件返回检查，并对 28 个来源族及 10 个文件类型分别核对明细、汇总和集合分母。
- 改善首页、答辩页和手机布局，新增来源族及文件类型筛选、内容范围标记与详情面板。减少任务轮询中的重复磁盘扫描。修复预览读取和校验竞争，以及启动器可能停止另一检出服务的问题。主动检查路径和请求范围，外部 Host/Origin 返回 403，额外 URL 参数返回 400。此前 README 的历史研究视图与当前 raw-only 页混淆，已更新入口状态。
- 一次隔离启动仍使用正常 Anaconda 入口，从空 `data/raw` 在 Chrome 点击 5 个来源的样例：PMC、FAOSTAT、HSE、CGSpace、GOV.UK，合计 50,987 B，检查任务 ID、SHA-256 和刷新。另在本机 Chrome 点验 10 个文件类型、可预览过滤和 390 px 手机布局。未将预览数量当作干净克隆下载结果。
- `bash -n scripts/start_frontend_anaconda.sh`、`node --check src/raed_agritrust/dashboard/static/raw-recovery.js`、39 项定向回归和完整工作树回归通过。完整回归 1,128 项，18 项按条件跳过。独立测试环境用 CI 已固定的 mwparserfromhell 0.7.2，主环境未改。旧加工库路由需要匹配加工快照，仍不纳入原始数据服务。课题与全量恢复保留待验收。
- 界面截图、探针、精确逐件索引、运行日志在 `data/interim/raw-display-20261210/`，本机登记在 `data/manifests/dashboard-raw-display.json`。登记与原件未进 Git。对外站点只访问公用入口和已获准对象，没有上传项目材料、使用教师或付费 API。可分享摘要为 `docs/data/raw-display-review-20261210.zh-CN.md` 和 `docs/data/raw-display-review-20261210.results.json`。推送目标为项目既有私有 SSH 远端。
