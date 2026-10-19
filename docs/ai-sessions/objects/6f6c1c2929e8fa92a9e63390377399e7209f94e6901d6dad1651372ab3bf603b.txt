# 小于1GB重建迁移准备记录

2026-10-19（Asia/Shanghai），源HEAD：5a62b321bdc39ab70640c10fd7429bd70852e159。记录可见输入、决策和实际操作，不是客户端完整导出，不含隐式思维链。

## 用户请求与明确选择

用户原话：「将旧的200多GB的压缩包进行删除 生成一个新的1gb以内的压缩包和一份详细的提示词用于在另一台新的电脑上面复原成现在的情况要求完全一致」。

说明压缩包大小与逐字节还原的限制后，用户实际选择：「只带小包、重新下载和计算，接受无法保证完全一致」。据此制作加密种子ZIP+原数据重取/重算流程，不假称1GB离线包含240GB；继续此前明确授权将原.env/API key放在加密项目包中，key值不进对话或Git。

## 盘点与保留

完整读取CLAUDE、课题要求、会话协议、README、架构和最近迁移完成记录。当前用户仍有crawl_nongzhi_search.py修改及download_zhwiki.py、filter_zhwiki_agri.py、query_knowledge.py未跟踪；不覆盖/暂存这些工作。

初始盘点29,260文件、240,274,708,395逻辑字节。旧outputs/migration/raed-transfer-20261014-01实际65,014,709,422字节，含31个认证分卷；不是200GB。G盘约196.95GB可用。当前data资料233,673,887,057字节，原.env871字节。数据/项目与旧迁移包分清，删除只限确认的旧包，保留工作数据和历史审计。

Git有效可达对象约697.9MB；本机git bundle create --all（pack.threads=2、windowMemory=64m）生成583,976,018字节离线历史，位于data/interim/migration/compact-20261019-01/_history.bundle。原Git有一个零字节临时垃圾对象提示，本轮未对源repo做gc/prune；新种子用有效历史重建.git，不复制垃圾布局。

## 新实现

scripts/build_compact_transfer.py：选择代码/配置/文档/Git有效历史/.env/基准/Mxode/网页快照/权利研究等种子；冻结源stat，生成遗漏文件和AGRIS/Wikipedia下载计划（可带之前完整认证快照的参考hash，不冒称本轮重新hash240GB）；ZIP_STORED包裹已压缩加密payload，严格低于1,000,000,000字节，拒绝key入ZIP、链接、覆盖目标和他人.partial，校验ZIP CRC。

scripts/rebuild_compact_project.py：只接受计划里的公开HTTPS FAO/Wikimedia端点，不发模型API；TLS校验、路径/端口/凭证限制、文件/磁盘预算、HTTP长度、ETag+If-Range续传、防混版、hash/失败记录和AGRIS原始视图同步登记。configs入口统一新full/qualification/release依赖关系，不伪造旧数据库或完成标记。源旧AGRIS下载脚本关闭TLS，故提示词明确改用新入口。

前端app.js原有两处写死auto-release-20261010-01及多处固定旧数量/达标提示，在新run重建时会错读；改用实际发布run及按run缓存，并改为动态统计/中性说明。历史数据没有改写，未新增任何农业资格或模型验收结果。

新增详细新电脑Codex+Anaconda提示词、迁移说明和README入口。原完整迁移提示词保留为历史，当前以compact提示词为入口。可公开说明与真实api_key分离。

## 实际验证与错误

新专项测试初次8项，2项因测试读取UTF-8文件未显式指定编码而在Windows默认GBK失败；修正测试encoding并增加防混版/他人下载partial保护，10项通过（最后0.100s）。覆盖ZIP上限/CRC/密钥边界、选材、HTTPS/路径、网络门禁、短响应、If-Range、raw视图可见及新配置关系。

完整unittest回归426项通过（35.630s），退出0；TEMP/TMP/SQLITE_TMPDIR仅本次进程放在G盘outputs/migration-tests/tmp。Node --check通过；实际releaseReq函数在Node VM中验证新运行选择、同run缓存、切run失效及不再固定旧run，4项通过。最后小补丁继续专项10项通过。前端是API逻辑/语法验证，未冒称本轮完整浏览器视觉验收。

Anaconda实际导出4份环境规格，479个Python包版本，Python3.13.9/Conda25.11.1，无新依赖安装。Git bundle官方文档已浏览：https://git-scm.com/docs/git-bundle 。查看Mxode官方数据卡：https://huggingface.co/datasets/Mxode/Chinese-QA-Agriculture_Forestry_Animal_Husbandry_Fishery 。Conda环境官方文档作为复现参考；本次重新访问/搜索遇网络错误，不声称已重新验证所有下载端点。Wikipedia历史目录工具读取失败，提示词据实保留不可达可能。

本地命令含unittest、Node检查、capture_transfer_environment.py和只读目录盘点；日志在outputs/migration-tests/compact-full-regression-20261019.log；一次性工作均在data/interim/migration/compact-20261019-01且以_前缀命名。未读取.env正文到输出，未下载全量新数据，未使用教师API或公开上传。

## 随后待执行

本准备记录归档/私有SSH提交后，实际准备种子、加密、verify、封装并验证小于1GB的ZIP，再真实解密到独立新目录核对.env/文件、测试重建配置和dry-run。全部通过后按已授权精确路径删除旧65GB包，保留240GB工作数据，再新建完成记录和immutable manifest。以上尚未执行的结果不提前标完成；最终以完成报告为准。
