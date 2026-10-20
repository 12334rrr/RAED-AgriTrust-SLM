# 2026-10-20 项目整合与 GitHub 交付

已将迁移材料目录和恢复后的项目合并为 `/Users/wangchunbo/Code/RAED-AgriTrust-SLM`，原 `RAED-AgriTrust-SLM-restored` 目录已移除。移动采用同一磁盘上的重命名，不重新复制或生成大数据。

| 位置 | 内容 | Git |
|---|---|---|
| `src/`、`tests/`、`scripts/` | 实现、测试、工具和启动入口 | 版本管理 |
| `configs/reproduction/20261020/` | 本轮完成运行配置的原样副本 | 版本管理 |
| `infra/environments/macos-reproduction-minimal.yml` | 本机最小依赖版本 | 版本管理 |
| `docs/research/`、`data/manifests/` | 审计结论、自动审核台账和可分享报告 | 版本管理 |
| `data/raw/`、`data/processed/`、`data/interim/`、`data/quarantine/` | 原始输入、处理数据、索引及必要 SQLite 旁路库 | 仅本地 |
| `docs/source/local-documents/` | 原根目录 `documents/` 中的用户材料 | 仅本地 |
| `outputs/migration/compact-20261019-01/` | 原样保留的加密种子及恢复工具 | 仅本地 |
| `outputs/migration-keys/` | 两个独立密钥文件，权限 0600 | 仅本地 |
| `outputs/migration-bootstrap/original-root-20261020/` | 原根目录预检日志和历史交付指针 | 仅本地 |
| `outputs/project-consolidation-20261020-01/` | 移动清单、核验日志、最终推送回执 | 仅本地 |

14,328 个数据文件共 33,175,078,762 字节，移动前后文件大小和纳秒修改时间一致。迁移目录 30 个文件全部保留，非密钥文件 SHA-256 全部一致；不输出或归档密钥内容及密钥哈希。原 `.env` 保留，权限 0600。历史不可变会话、已完成数据快照和原始资料均未重写；历史报告里的 `-restored` 路径代表当时执行位置。

README 首页现展示本机完成运行的实际数据量，并将原电脑的 534 万输入标注为历史快照。新增 macOS/Linux 启动入口：

```bash
conda activate raed-agritrust-migration
bash scripts/start_data_dashboard.sh
```

脚本自动定位根目录；本轮也实际从项目目录外启动并确认 `/api/info` 返回统一后的根目录。当前看板地址为 `http://127.0.0.1:8765`。

## 核验

- 431 项单元测试通过；4 个原有未归档辅助脚本语法检查通过，下载脚本未执行。
- `data-unify --run-id rebuild-20261020-01-full --verify-only` 通过，核验 26 个产物。
- 看板 24 项接口核验通过，覆盖 JSON、JSONL、Parquet、XML、HTML、出处定位、深分页和冻结文件检查。
- 普通 QA 179,078 条、证据 QA 1,249 条，各实际加载 3 条；查询返回 5 个具有正文与来源 ID 的结果；发布数据相邻两页无重叠。
- 归档新会话前，39 个既有会话清单、235 个归档对象校验通过。新会话归档后的完整校验及最终远端提交号写入本地交付回执。

完整机器摘要见 [JSON 记录](2026-10-20-project-consolidation.json)。前一轮复现限制仍然有效：AGRIS 尚缺 1,155 个计划文件，自动发布不等于课题或专家验收，没有执行学生模型训练。

## GitHub 交付

SSH 读取与实际写入均已连通。默认分支 `main` 的原提交 `772451252b69b31a84305507d0eecd897468de41` 已保存到远端 `backup/pre-consolidation-20261020-01`。远端新增的迁移说明和历史会话已合并到当前项目，历史提交保留。

用户本轮明确要求“将目前的情况强制推送到仓库”，因此本轮授权覆盖 `CLAUDE.md` 中通常“不强推”的默认规则。完成本报告归档和暂存检查后，使用下列带远端版本保护的强制推送；如果远端在此期间变化，命令会拒绝覆盖，届时重新核验。

```bash
git push --force-with-lease=refs/heads/main:772451252b69b31a84305507d0eecd897468de41 origin HEAD:refs/heads/main
git ls-remote origin refs/heads/main refs/heads/backup/pre-consolidation-20261020-01
```

本轮不改变仓库可见性或 SSH 远端。未经认证的 HTTPS 探测返回 403，不能据此单独证明仓库私有状态；实际连通性结论来自 SSH 读取和备份分支推送。最终推送成功与否以本地 `outputs/project-consolidation-20261020-01/DELIVERED.json` 和交付回复中的已核验提交号为准。GitHub 只包含代码、配置、台账和报告，本地数据、密钥、环境凭据及用户原文档不随 Git 推送。
