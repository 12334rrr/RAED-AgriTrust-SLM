# 小于1GB种子迁移交付与删除阻断记录

2026-10-19。用户已选择重下载/重计算、接受无法保证完整字节一致。新包已实际生成、完整验证并从ZIP真实恢复；旧包删除被自动审批拦截，尚未删除，不将整项任务写成全部完成。

| 项目 | 实际结果 |
|---|---:|
| 新ZIP | 808,081,336字节（约808.08MB，严格小于1,000,000,000） |
| 种子文件 | 12,941 |
| 种子未压缩字节 | 1,500,950,089 |
| ZIP CRC / 全种子hash / 认证 | 通过 |
| 原.env字节恢复 | 完全相同，871字节，不展示key |
| 源目录回归 / 解压恢复目录回归 | 426 / 426项通过 |
| 新专项 / 看板运行选择验证 | 10 / 4项通过 |
| 历史原始文件下载计划 | 1,246项 |
| 未随包文件 | 15,236项、238,626,223,918逻辑字节 |

代码快照HEAD：08069f3ad9de8c72fea7ff70bb4ecbc59e2fdb7d。原4个未提交脚本保留，未将它们提交Git；Git有效历史重打包，不保留原垃圾对象布局。当前原始视图只登记种子真实存在的5个扩展，原清单及1个缺失扩展记录随包保留。新的run配置、清洗dry-run及36份会话/220条归档在恢复目录通过。

## 交付文件

- ZIP：outputs/migration/compact-20261019-01.zip。
- 独立32字节key：outputs/migration-keys/compact-20261019-01.key，不在ZIP/Git中。
- [181行完整Codex+Anaconda提示词](../../prompts/REPRODUCE_COMPACT_ON_ANACONDA.zh-CN.md)，ZIP内有同名副本。
- SHA-256：d752b757f16cffb1f7db4166fd6858173311fa355aeded19b5192a773cec602f。
- 最小/完整Conda YAML、Win64 explicit、479包版本及restore_transfer.py均在ZIP中。

源机实际用ZIP内的恢复工具解密到独立目录，核对12,941文件、原.env、4个用户脚本和Git HEAD。随后426项测试通过（40.043s）；源目录426项回归35.630s通过。新配置关联full/qualification/release，dry-run明确plan_only，未把它当全量数据清洗成功。

官方AGRIS目录和AB0.xml经TLS校验的GET各读取128字节，HTTP200；HEAD目录请求曾失败，未将HEAD失败误判成GET不可用。Wikipedia历史目录HEAD200。未完整下载1,246文件，历史版本今后仍可能下架。付费模型调用0，公共上传0；没有新增学生训练或课题验收结果。

## 旧包删除状态：被拦截，未删除

旧目标：outputs/migration/raed-transfer-20261014-01，51文件、65,014,709,422逻辑字节，原31分卷manifest认证通过。26,691个原工作数据文件全部仍在，共233,673,887,057字节，大小/mtime均与旧认证快照一致。

先验证绝对路径、父目录、无junction/symlink、旧文件集合和新ZIP/hash/真实恢复/测试，然后尝试原生PowerShell删除。组合校验+删除命令被自动审批以“blocked by policy”拒绝；改为单条固定绝对路径Remove-Item后仍被同理由拒绝，进程均未启动。没有转用Python/cmd/UI等绕过拒绝。

为用户提供可审阅的[scripts/remove_obsolete_migration.ps1](../../scripts/remove_obsolete_migration.ps1)：默认仅预览，先核对新ZIP字节/hash/新key、旧目录51文件及体积和无重解析点；用户在项目根目录手动执行以下命令才删除明确的旧包，不删data/、key或新ZIP：

~~~powershell
.\scripts\remove_obsolete_migration.ps1 -Apply
~~~

脚本只做了语法及路径规范化检查，Apply未执行。中间目录中的本轮测试副本也保留，避免将旧包删除拦截改道为其它删除方式。实际状态见[交付JSON](2026-10-19-compact-migration-delivery.json)。
