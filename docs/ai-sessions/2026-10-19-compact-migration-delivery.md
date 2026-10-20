# 小于1GB迁移实际交付记录

2026-10-19（Asia/Shanghai）。可见交互和执行结果整理，非客户端全历史导出，不保存隐式思维链。

## 用户请求与决定

用户原话：「将旧的200多GB的压缩包进行删除 生成一个新的1gb以内的压缩包和一份详细的提示词用于在另一台新的电脑上面复原成现在的情况要求完全一致」。随后用户实际选择：「只带小包、重新下载和计算，接受无法保证完全一致」。按此选择生成种子，不伪造完整数据一致还原；原.env/API key仍加密携带。

准备/代码依据见2026-10-19-compact-migration-preparation，已归档并以08069f3推送私有SSH远端。正式代码为build_compact_transfer.py、rebuild_compact_project.py、10项专项测试、动态发布run看板及详细提示词。没有暂存原4个用户脚本。

## 实际命令、结果与证据位置

在data/interim/migration/compact-20261019-01下准备_seed、_history.bundle及4环境规格；脚本prepare包含原stat冻结/有效Git历史重建/缺失清单。_pack_compact.py复用transfer_project.pack（level8、threads2、冻结好的stage不重复复制）和verify，生成1个807,940,292字节加密payload，ZIP_STORED外壳最终808,081,336字节，CRC通过。

_test_zip_restore.py检查ZIP路径/非链接、真实解压，使用随包restore_transfer.py认证恢复到独立_restored，全部12,941文件hash、871字节原.env、4个用户脚本、Git HEAD及外置工具hash一致。恢复目录426项unittest通过（40.043s）；新configs入口和data-unify --dry-run通过，verify-all实际36份session/220条归档通过。dry-run仅计划，不冒称执行全量清洗/下载。

日志：_prepare.log、_pack.log、_restore.log、_restored-tests.log；结果：_package-result.json、_roundtrip-result.json、_deletion-precheck.json，均在上述受控interim。源目录完整回归426项35.630s，专项10项通过；前端Node语法/4项实际函数检查通过。stdout不含实际key，明文9个交付文件对原.env的4个长凭据值扫描未发现匹配。

官方AGRIS目录/AB0.xml的带证书校验GET各读取128字节并返回200；目录HEAD曾HTTPError，已区分方法，未关闭TLS。Wikipedia目录HEAD200；未完整下载大数据。公开参考URL见迁移说明和准备记录，没有上传项目材料到网页服务或调用教师API。

## 自动审批拒绝与保留状态

删除前独立检查确认旧包51文件/65,014,709,422字节、原manifest HMAC和完整文件集合，根/outputs/migration/目标及后代均无重解析点；26,691个原data文件全部存在且大小/mtime匹配旧认证快照，总233,673,887,057字节。新ZIP的SHA、真实恢复和426测试均再次确认。

第一次原生PowerShell在绝对路径/作用域验证后Remove-Item，被工具自动审批拒绝（CreateProcess前，原因只有“blocked by policy”）；第二次缩为固定绝对路径的单条Remove-Item仍被拒绝。旧包始终未删除，没有用其它解释器、代理或UI绕过；保留实际失败，不声称释放65GB空间。

提供remove_obsolete_migration.ps1供用户手动执行：默认预览，-Apply才删除固定旧包；验证新ZIP大小/SHA/新key、旧文件数/字节、路径边界及无链接。只检查PowerShell语法和绝对路径规范化，未执行Apply。当前种子/恢复测试副本也留在受控interim，不虚报临时清理成功。

正式交付报告明确package_ready_old_deletion_blocked、complete_data_backup=false、full_byte_identity=false。新机仍需真实安装Conda环境、下载/清洗/发布/索引/看板验证；不将源码迁移、测试或历史数量当课题验收。当前工作数据、原.env和旧/新key均保留。

本轮根目录无新增非标准工作文件；代码/提示词/文档在标准目录，一次性工作文件位于受控interim且_前缀。最终归档仅显式代码/文档/脱敏统计，不含ZIP/key/原数据/内部完整清单；提交/推送以此manifest对应git log和实际结果为准，不预写未来SHA。
