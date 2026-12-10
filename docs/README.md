# 文档中心

代码位于 `src/`，命令工具位于 `scripts/`，运行配置位于 `configs/`。本目录集中保存说明、协议、研究结论和开发记录。

| 主题 | 入口 |
|---|---|
| 项目运行 | [项目首页](../README.md)、[完整命令与历史参考](guides/project-reference.md) |
| 新用户快速上手 | [启动仓库并从原始源下载数据（含仓库文件地图）](guides/quickstart-data-download.zh-CN.md)、[原始数据采集下载说明](data/download-center.zh-CN.md)、[删除—重下—比对验证报告](data/pipeline-download-roundtrip-verification.zh-CN.md) |
| 课题与架构 | [需求及验收](requirements.md)、[架构与研究路线](architecture.md) |
| 全项目实施提示词 | [按申请书推进数据获取、研究实现与完整验收](../prompts/PROJECT_COMPLETION_AND_DATA_ACQUISITION.zh-CN.md)、[编制依据与差异核对](research/2026-10-24-project-completion-prompt-basis.md) |
| 全球农业数据专项提示词 | [广泛扩源、百科/国际库获取与统一处理](../prompts/GLOBAL_AGRICULTURAL_DATA_ACQUISITION_AND_UNIFICATION.zh-CN.md)、[当前缺口与官方入口核查](research/2026-10-24-global-data-prompt-basis.md) |
| 差距与优化 | [课题对齐、2026 指南补充要求与优化建议](research/2026-10-20-topic-alignment-and-optimization.md) |
| 本机数据版本 | [macOS 复现报告](research/2026-10-20-macos-reproduction.md)、[项目整合](research/2026-10-20-project-consolidation.md) |
| 全球扩源执行检查点 | [真实获取、统一与恢复入口](research/global-acquisition-20261024-01/acquisition-report.md)、[冻结数量与任务进程](research/global-acquisition-20261024-01/checkpoint.json) |
| 获取与正文整改试点 | [2026-10-24实测与复现](research/implementation-20261024-01/acquisition-report.md)、[R/A需求进度](research/implementation-20261024-01/requirements-progress.md) |
| 看板 | [运行与数据口径](data/dashboard.zh-CN.md) |
| 迁移与恢复 | [精简迁移](data/compact-reproduction.zh-CN.md)、[完整迁移](data/project-migration.zh-CN.md) |
| 数据协议 | [统一字段](data/unified-agri-v1.md)、[自动发布协议](adr/0006-auto-qualification-and-release-protocol.md) |
| 评测协议 | [检索评测](protocols/retrieval-evaluation-protocol.md)、[R4 评测集](protocols/r4-evalset-protocol.md) |
| 研发协作 | [贡献指南](../.github/CONTRIBUTING.md)、[项目规则](../.claude/CLAUDE.md)、[会话证据协议](ai-sessions/README.md) |
| 安全与权利 | [安全说明](../.github/SECURITY.md)、[第三方声明](compliance/NOTICE.md)、[依赖记录](compliance/dependencies.csv) |

`research/` 保存按日期与运行 ID 组织的结论；`adr/` 保存重要决策；`protocols/` 保存冻结协议；`ai-sessions/` 保存可见开发记录与不可变快照。历史记录按其原始日期解释，不作为当前系统状态。

申请材料只保留本目录下的最新 Word、PDF、官方空白申请书（附件一）和2026年申报指南（附件二），均仅本地保存，不提交 Git。旧稿、备份和申请书制作过程文件已按用户要求清理；项目数据、代码、需求与研发协议继续保留。
