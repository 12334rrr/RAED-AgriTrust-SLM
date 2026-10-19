# 项目全量私有迁移包

2026-10-14用户授权将全部项目资料连同.env API key迁移到另一台电脑。迁移包只在本地生成，不上传GitHub或公开服务；.env原字节保存在加密数据中，传输密钥单独保存，不在日志/聊天/报告打印密钥。

## 包含范围

以项目目录启动快照为边界，包含源码、Git目录/历史、已修改和未跟踪脚本、配置、文档/提示词、实验、全部本地raw/interim/processed/quarantine、索引、缓存、outputs和原始.env。约240GB、2.9万文件，最终精确数量以transfer.json和验证结果为准。

只排除本工具自己产生的outputs/migration/、outputs/migration-keys/、data/interim/migration/，避免循环包含或把解密密钥装进包。其它原始记录即使尚未验收也原样保留，不把隔离材料改为合格材料。

主机全局SSH私钥、Codex/其它产品账户及整个Anaconda安装目录不纳入快照。随包提供479个已安装Python包的版本记录、完整Conda YAML、Win64精确规格和最小运行环境。Windows explicit不用于其它系统。[Conda环境文档](https://docs.conda.io/projects/conda/en/stable/user-guide/tasks/manage-environments.html)

## 加密、分卷与验证

scripts/transfer_project.py把tar流以Zstandard压缩后写入AES-256-GCM独立认证分卷。每卷默认2GiB载荷，限制不超过8GiB，独立随机nonce；传输key用HKDF派生加密和manifest HMAC密钥。卷身份/顺序/长度/摘要受认证保护。

没有落地一份完整未加密tar，也没有先复制全部240GB。代码/文档/Git/.env先小范围冻结，大数据只读流式处理并核对源文件大小与mtime变化。明文临时.env限定本地所有者，完成后删除本工具创建的静态克隆；原.env不变。

还原先认证全部卷，再在唯一新staging目录提取普通文件/目录；拒绝路径穿越、符号链接、缺卷、损坏、错误key和已有目标，逐文件hash验证后原子发布。纳秒mtime恢复兼容原冻结检查。接口与不应在GCM认证前使用明文的要求见[cryptography文档](https://cryptography.io/en/46.0.3/hazmat/primitives/symmetric-encryption/)，流压缩见[python-zstandard文档](https://python-zstandard.readthedocs.io/en/latest/compressor.html)。

传输密钥是32字节二进制.key，不是.env中的API key。包和.key分别保存/传输；丢失时不能从包恢复密钥，不要向聊天粘贴其内容。

## 本机生成与复查

当前Anaconda已安装cryptography46.0.3、zstandard0.24.0、PyYAML6.0.3；工具不为此安装新包。使用唯一输出和密钥路径，拒绝覆盖：

~~~powershell
& 'G:/Languages/Anaconda/Anaconda/python.exe' scripts/capture_transfer_environment.py --out data/interim/migration/NEW_RUN/_environment
& 'G:/Languages/Anaconda/Anaconda/python.exe' scripts/transfer_project.py pack --root . --out outputs/migration/NEW_RUN --key-file outputs/migration-keys/NEW_RUN.key --metadata-dir data/interim/migration/NEW_RUN/_environment
& 'G:/Languages/Anaconda/Anaconda/python.exe' scripts/transfer_project.py verify --bundle outputs/migration/NEW_RUN --key-file outputs/migration-keys/NEW_RUN.key
~~~

NEW_RUN需替换为未使用名字。本次实际运行ID为raed-transfer-20261014-01；是否完成以VERIFIED.json/最终报告为准，本文不是预先宣布成功。

2026-10-15实际交付：29,238个文件、240,274,652,589原始字节，31个加密分卷共65,014,533,786字节；完整分卷认证/原文件hash及原.env验证均通过。完整位置、测试和复现边界见[迁移完成报告](../research/2026-10-15-project-migration-completed.md)。

2026-10-19用户改选[小于1GB种子包+重新下载/计算](compact-reproduction.zh-CN.md)，接受无法保证全量字节一致；新ZIP808,081,336字节并已验证真实恢复。旧65GB包删除两次被工具策略拦截，当前仍保留，具体状态及手动清理入口见[本次交付报告](../research/2026-10-19-compact-migration-delivery.md)。旧完整迁移文档作为历史保留，不把新种子包当完整数据备份。

源数据持续写入、Git事务/链接范围不明或空间不足时失败，不输出虚假完成。中断包留INCOMPLETE，不能迁移；不要手工删目录后假装续传。

## 另一台电脑

复制整份包目录、单独.key，按 [Anaconda复现提示词](../../prompts/REPRODUCE_ON_ANACONDA.zh-CN.md) 执行。外部小工具restore_transfer.py与环境规格随包提供，先建独立最小环境再恢复到不存在的目录。

目标盘至少需项目体积加环境/索引余量；同盘放包另计包大小。恢复47GB SQLite要求支持大文件的文件系统，FAT32不能作为还原盘。分卷可分别搬运，不需要先合并为巨型密文文件。

源码API key和开关原样恢复，但没有自动付费调用；IP/额度/过期/渠道等服务端条件仍以真实状态为准。本任务只承诺快照完整和本地复现，不替代数据授权、模型训练或课题验收。
