# 小于1GB的重建迁移包

2026-10-19用户要求删除旧迁移包、制作1GB以内的新包和新电脑复原提示词；进一步明确选择「只带小包、重新下载和计算，接受无法保证完全一致」。因此本次按种子恢复+大数据重新获取/计算交付，不承诺240GB离线字节一致还原。

源项目盘点为约240.27GB，旧迁移包实际约65.01GB（31个加密分卷），并非200GB。删除目标仅为outputs/migration/raed-transfer-20261014-01；现有data/工作资料保留，旧审计和会话证据不删。只在新ZIP、认证恢复和检查通过后删除旧包，并记录实际释放的逻辑字节。

## 新包内容与边界

新ZIP严格小于1,000,000,000字节，外壳ZIP内含加密种子payload、独立恢复脚本、Conda最小/完整规格、Windows explicit、包版本及完整提示词。原.env（含全部API key）仍按原字节放在加密payload；随机32字节传输.key单独保存，不进入ZIP或Git。

种子保留源码、未提交脚本、配置/文档/实验/原始课题、Git有效历史、Mxode Parquet、主要基准、已有网页快照、来源台账、授权研究和必要QA池。Git历史经bundle重打包，垃圾对象及缓存布局不承诺相同。[Git官方bundle文档](https://git-scm.com/docs/git-bundle)

大型原始输入、数十GB SQLite、中间/清洗/发布大文件、旧索引和缓存不全量携带。包内SCOPE.json和omitted-files.jsonl列明实际范围；download-plan.json给出遗漏AGRIS/Wikipedia原始文件及历史参考hash（有记录时）。下载历史版本不可达、内容变化和重计算差异均如实记录。

旧扩展清单在种子中保留原版副本；当前看板扩展清单仅收录实际携带的数据，避免缺失文件被伪装成可展示内容。新下载AGRIS XML立即追加登记，并保留隔离/用途核验标记。

## 实现与验证入口

scripts/build_compact_transfer.py负责选择种子、冻结原字节、重建本地Git状态、生成缺项与下载计划及ZIP字节上限/CRC检查。加密与防覆盖恢复复用scripts/transfer_project.py，验证全部种子hash和.env。

scripts/rebuild_compact_project.py只做公开HTTPS下载及新运行配置关联；默认无网络，需--allow-network。它保留TLS验证、有限文件大小、磁盘余量、ETag/If-Range续传、失败清单和当前hash。不会调用模型API或自动修改.env门禁。不要用旧关闭证书验证的AGRIS下载脚本。

配置生成统一full/qualification/release的基线、前序和评测候选路径；历史数据/配置不覆盖。v1资格映射和v2无新增人工自动协议分别保留原语义；不把自动审核改名为专家验证。

看板API改为读取真实发布run，清除少数固定历史数量/通过提示，支持新电脑使用新运行ID。

本次实际交付ZIP为808,081,336字节，12,941文件的完整认证/hash及ZIP真实恢复通过，原.env字节一致，源/恢复目录各426测试通过。旧65GB包的删除两次遭工具自动审批以“blocked by policy”拒绝，仍保留；未换工具绕过。可在本机项目根目录手动运行`.\scripts\remove_obsolete_migration.ps1 -Apply`，脚本先验证新ZIP/hash/key、旧文件数/字节与路径边界，只删除旧包。未执行的全量下载/新电脑重建不冒称完成。具体见[交付与阻断报告](../research/2026-10-19-compact-migration-delivery.md)。

另一台完整执行入口为[详细提示词](../../prompts/REPRODUCE_COMPACT_ON_ANACONDA.zh-CN.md)。[Conda官方环境文档](https://docs.conda.io/projects/conda/en/stable/user-guide/tasks/manage-environments.html)
