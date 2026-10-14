# 全量私有迁移包准备记录

工作跨2026-10-14/15（Asia/Shanghai）。迁移ID沿用开始时的raed-transfer-20261014-01。源码基线2b7ea263a5dc0dbaa7b208229d882b82139ccde2。

## 可见请求

用户原话：「将所有的项目信息都打包起来 包括.env的所有api_key信息 同时给出一份提示词用于在另一个电脑的codex使用anaconda进行复现」。

之前一次请求被用户中断；本次此前没有启动旧打包进程。本文记录可见需求、简要决策与实际检查，不是客户端全历史导出，不保存隐式思维链。

## 现场与决定

完整读取AGENTS、CLAUDE、课题要求、会话协议和README，查看架构及最近迁移/数据实现。源目录有用户未提交修改scripts/crawl_nongzhi_search.py及未跟踪download_zhwiki.py、filter_zhwiki_agri.py、query_knowledge.py；保留原样，迁移包含但本轮Git不暂存它们。

初始只读盘点28,823文件、240,271,094,043逻辑字节，主体数据233,673,887,057字节，Git737,883,461字节，原.env871字节。未读取.env正文到工具输出；仅检查存在/大小，后续将原字节放入加密包。

G盘初始剩223,206,776,832字节，小于原始总量，C盘剩681,271,296字节。采用流式Zstandard压缩+AES-GCM独立认证分卷，不先复制全量240GB、不生成完整明文tar，不在C盘暂存大文件。每卷默认2GiB，独立nonce、HKDF派生加密和HMAC密钥；传输.key单独保存且不进包/Git。

边界是项目目录全部资料，包含.git、.env、ignored数据、用户未提交脚本与项目内状态；只排除本次工具的migration输出/传输key/临时工作区以防循环。没有搜集主机级SSH私钥、Codex其它账户或全局秘密变量。源码/元数据小范围冻结，大数据只读流式处理；源发生变化时不伪造完成。

## 实现与文档

新增scripts/transfer_project.py：pack/verify/restore，认证全部卷后才能向新staging写入，逐原文件hash核对、纳秒mtime恢复、拒绝缺卷/错误key/目标覆盖/路径穿越，现有.env原样保留。新静态克隆、key、恢复stage及目标项目限制本机所有者访问，原源目录ACL不变。

新增scripts/capture_transfer_environment.py，导出独立最小/完整Conda YAML、Win64 explicit、全Python包版本。移除源prefix/全局秘密变量和URL鉴权，不把全局token当项目资料复制。新增9项迁移专项测试、项目迁移说明、另一台Codex/Anaconda复现提示词及README入口。

已有Anaconda Python3.13.9，cryptography46.0.3，zstandard0.24.0，PyYAML6.0.3；本轮没有安装包。完整规格记录479个Python包，Conda25.11.1。源Anaconda二进制不直接复制，另一台重建独立环境，不覆盖base。

官方API/环境文档已通过web工具查证，仅发送公开URL：

- https://cryptography.io/en/46.0.3/hazmat/primitives/symmetric-encryption/
- https://python-zstandard.readthedocs.io/en/latest/compressor.html
- https://docs.conda.io/projects/conda/en/stable/user-guide/tasks/manage-environments.html

dependency CSV登记两个实际已安装的可选迁移库及许可证。没有公开项目/数据或发送消息给第三方。

## 实际检查与修复

初版迁移测试7项通过（15.509s）。增加认证后恶意tar路径与环境URL鉴权清理测试，最后专项9项通过（24.519s），涵盖完整.env合成夹具、中文/二进制/未提交/空目录/mtime往返、篡改/缺卷/错key/防覆盖/路径与卷大小限制。测试使用无真实凭据的工程夹具，不当农业数据。

首次全量回归416项，两项数据管线资源检查因C盘空间不足失败。仅将本次TEMP/TMP/SQLITE_TMPDIR改到项目G盘outputs/migration-tests/tmp后，完整416项通过（22.826s），退出码0；没有降低资源阈值或删断言。

首次环境捕获中Conda info --json失败，原输出可能含主机状态而被抑制；前两份规格已产出。改从已安装conda模块读取版本，在新的_environment-v2目录捕获4份文件成功。旧半成品保留在受控interim，不当完整环境。一个Markdown补丁调用因JS模板的反引号语法失败，没有写入文件；改用安全文本格式后成功。

实际命令包括Anaconda执行unittest discover、capture_transfer_environment.py、静态帮助/文件盘点；完整日志保存在outputs/migration-tests，环境元数据在data/interim/migration/raed-transfer-20261014-01/_environment-v2。没有把实际.env/key或内部完整清单交给证据归档工具。

准备归档前，8个明确文本文件通过evidence._reviewable_bytes内容/凭证检查，README/迁移文档链接、7列dependency CSV和10章复现结构检查通过。现有verify-all实际通过33份manifest、200个归档条目。根目录新增工作文件均放scripts/docs/prompts/tests，既有受忽略.env、.cache、logs及其它本地状态原样保留，未移动用户数据。

## 后续实际执行入口

当前只完成准备和测试，完整包尚未生成。先以本准备session冻结工具/文档和依据、verify-all并显式提交私有SSH远端；然后在相应代码快照运行：

~~~powershell
python -u scripts/transfer_project.py pack --root . --out outputs/migration/raed-transfer-20261014-01 --key-file outputs/migration-keys/raed-transfer-20261014-01.key --metadata-dir data/interim/migration/raed-transfer-20261014-01/_environment-v2 --threads 2 --level 3 --volume-gib 2
python -u scripts/transfer_project.py verify --bundle outputs/migration/raed-transfer-20261014-01 --key-file outputs/migration-keys/raed-transfer-20261014-01.key
~~~

以上两条是随后待执行，不预先声明完成。只有完整加密包生成、全原文件hash及认证校验通过才交付。最终完成记录另建不可变session，不修改本准备对象。包含本manifest的提交由git log按manifest路径定位，避免自包含提交SHA。
