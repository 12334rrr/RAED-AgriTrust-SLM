# 完整私有项目迁移包实测交付

2026-10-15。raed-transfer-20261014-01已实际生成并通过完整流式验证，原.env按原始字节包含在加密包中；未展示、提交或公开上传实际API key。

| 项目 | 实测 |
|---|---:|
| 原项目文件数 | 29,238 |
| 原项目逻辑字节 | 240,274,652,589（约240.27GB） |
| 加密分卷数 | 31 |
| 加密分卷总字节 | 65,014,533,786（约65.01GB） |
| 原.env字节数 | 871 |
| 全原文件hash/分卷认证 | 通过 |
| 回归/迁移专项测试 | 416/9通过 |
| 环境版本记录 | 479个Python包 |

源快照Git HEAD：2c28397685133c04a29b564cc164827ee2b6c776。包含.git完整历史及用户未提交的crawl_nongzhi_search.py、download_zhwiki.py、filter_zhwiki_agri.py、query_knowledge.py；本轮未暂存这些用户工作。最终交付记录在快照之后生成，不冒称属于这个HEAD。

## 交付位置

- 包目录：outputs/migration/raed-transfer-20261014-01/，复制整个目录和全部31个project.part-*.raedenc。
- 独立传输密钥：outputs/migration-keys/raed-transfer-20261014-01.key；32字节二进制文件，单独保存/复制，不打印内容。
- 复现提示词：[REPRODUCE_ON_ANACONDA.zh-CN.md](../../prompts/REPRODUCE_ON_ANACONDA.zh-CN.md)，同名副本已随包提供。
- 随包restore_transfer.py、最小/完整Conda YAML、Win64 explicit、runtime-packages.json及启动说明共9个工具文件；transfer.json签入这些文件hash和VERIFIED.json凭据hash。
- 独立恢复工具SHA-256：53f92ab2f49778c88f3c100f3a0cde604b17b0223d1ad65769f651dff1e0e1eb。

完整范围包括原始、处理中、处理完成、隔离数据、索引、缓存、看板资源、配置、源码、文档、实验和项目内本地状态。仅排除本工具的outputs/migration、outputs/migration-keys、data/interim/migration，避免循环和将解密key装入包。Anaconda二进制、主机SSH私钥及其它应用全局账号不在项目范围；用规格重建独立环境。

## 验证与复现边界

流式Zstandard后按2GiB载荷独立AES-GCM认证，HKDF分离加密/HMAC密钥。实际verify解密/decompress全部内容，检查卷摘要/认证及全部29,238原文件hash，env_verified/all_file_hashes_verified均true。源码.env无修改。源机未再落地完整240GB副本；新电脑仍须真实执行恢复，不能把本机流校验写成另一台已复现。

源环境Python3.13.9、Conda25.11.1、cryptography46.0.3、zstandard0.24.0；本轮未安装新依赖。目标恢复目录必须不存在，磁盘支持大于4GB文件；预留至少300GB项目空间，同盘放65.01GB包另计。恢复以逐文件hash全部通过后原子发布，保留纳秒mtime；旧PID和绝对路径按提示词核对。

付费API调用0；公共上传0。项目自动数据角色、隔离状态和研究验收口径原样保留。未新增教师蒸馏、学生训练、专家金标或48GB推理结果。官方API与Conda来源见[迁移实现说明](../data/project-migration.zh-CN.md)。精确统计见[交付JSON](2026-10-15-project-migration-completed.json)。
