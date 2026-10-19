# 小包迁移密钥位置与使用说明

2026-10-20（Asia/Shanghai）。仅整理本轮可见交互，非客户端完整历史导出，不保存隐式思维链或凭据内容。

## 用户请求

用户原话：「.key文件在哪里需要使用」。

## 核查与答复依据

- 本机新迁移包密钥位于 `outputs/migration-keys/compact-20261019-01.key`，Get-Item 确认存在，长度32字节；未读取或输出其内容。
- 对应外层ZIP位于 `outputs/migration/compact-20261019-01.zip`，确认存在，长度808,081,336字节。
- `prompts/REPRODUCE_COMPACT_ON_ANACONDA.zh-CN.md` 第3步设置 `$seedKey` 为新电脑上的密钥路径；第4步调用随包的 `restore_transfer.py restore`，通过 `--key-file "$seedKey"` 传入密钥。
- 密钥用于认证解密包内项目载荷；用户需将ZIP与这个独立密钥一并转移到新电脑，再提供新机的密钥文件路径。无需粘贴二进制密钥内容，也不将其当成模型API key填写。
- 本轮只解释既有迁移操作，没有重新打包、恢复、删除文件或读取 `.env`。小包重建仍遵循已确认的“重新下载和计算、接受无法保证完全一致”。

## 实际检查与变更

- 读取 CLAUDE.md、README.md、docs/requirements.md、docs/architecture.md、会话证据协议及最近交付记录；检查Git状态和根目录。
- 执行 Get-Item 检查上述ZIP和密钥的元数据；使用 rg 定位复原提示词中的变量及认证恢复命令。
- 保留原有4项用户脚本修改，不暂存、不覆盖。本轮仅新增本说明及其不可变会话快照；未新增根目录工作文件。
- 本轮不改执行代码，无需重复数据下载、恢复或代码测试。会话完整性由 record / verify-all 实际输出验证。
- 最终提交与推送状态以对应 Git 提交及执行结果为准；不在本文预写未来提交哈希。

## 复现入口

在项目根目录设置 `PYTHONPATH=src`，运行 `python -m raed_agritrust.cli record --root . --session 2026-10-20-compact-key-usage --file docs/ai-sessions/2026-10-20-compact-key-usage.md`，随后运行 `python -m raed_agritrust.cli verify-all --root .`。

新电脑实际恢复仍使用 `prompts/REPRODUCE_COMPACT_ON_ANACONDA.zh-CN.md`，本轮未在新机执行该流程。
