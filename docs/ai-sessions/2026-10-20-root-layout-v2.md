# 根目录精简与文档归档

## 用户原话

> 继续整理一下文件夹 像一个正式的真实的系统代码现在文件根目录下竟然存在很多.md文件

本记录只整理本轮可见请求、决策和执行结果，不是聊天客户端完整导出。

## 完成内容

根目录 Markdown 从 6 份减到 2 份：保留项目入口 `README.md`，以及 Codex 自动读取的 `AGENTS.md`。完整规则从 `CLAUDE.md` 移入 `.claude/CLAUDE.md`；贡献指南和安全说明移入 `.github/`；权利与第三方声明移入 `docs/compliance/NOTICE.md`。原声明完整保留；安全说明同步为已实现离线管线与本地看板、尚未交付生产服务的实际状态。

原 208 行 README 的详细命令、研究链接和历史说明迁入 `docs/guides/project-reference.md`，迁移后的 Markdown 链接重新计算相对路径。根 README 改为 56 行的系统介绍、启动步骤、当前版本和目录说明；新增 `docs/README.md` 统一导航。更新根 AGENTS 和 10 份操作提示词中的规则路径，历史会话、冻结对象和完成快照不改写。用户本轮的精简要求覆盖旧根目录白名单，新白名单限定根目录只有两个 Markdown 入口。

本轮开始时发现用户新增的一份原始申请材料位于 `docs/documents/`，移动至被忽略的 `docs/source/local-documents/incoming-20261020/`，保留文件名，内容哈希、字节数和纳秒修改时间均核对一致，未提交原文。该空目录随后移除。具体移动清单仅存本地 `outputs/layout-cleanup-20261020-01/moves.json`。

迁移脚本 `scripts/transfer_project.py` 的静态目录集合加入 `.claude`，避免未来精简迁移遗漏已移动的规则；精简包选择与完整包分类均包含该目录。没有改动运行中的数据处理实现或数据产物。

## 实际核验

- 根目录只存在 `AGENTS.md`、`README.md` 两个 Markdown 文件。
- 新入口与详细参考共 78 个本地 Markdown 链接存在，AGENTS 规则路径有效。
- `.claude/CLAUDE.md`、贡献/安全说明、NOTICE 和详细参考均通过精简迁移选择检查。
- `PYTHONPATH=src python -m unittest discover -s tests -v`：431 项通过。
- 归档前 `verify-all --root .`：40 个历史会话、242 个归档对象通过；新会话归档后再次核验，实际结果存于本地日志。
- 当前看板 `/api/info` 与 `/api/summary` 可读取，返回统一根目录；完成运行冻结的 17 个处理代码文件哈希保持一致。
- 原始申请材料移动前后 SHA-256、大小与修改时间一致；Git 忽略仍有效。

证据日志目录：`outputs/layout-cleanup-20261020-01/`。新会话归档后检查暂存文件，再提交到 `main` 并通过已有私有 SSH 远端正常推送；最终提交号和远端核验结果写入该目录下 `DELIVERED.json`，以实际推送结果为准。本轮目录整理不改变先前报告中的数据缺口、自动审核边界或模型训练状态。
