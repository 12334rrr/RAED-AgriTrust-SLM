# 全球农业目录续页与历史统计分区

2026-10-27，Asia/Shanghai；基线`f848b29`。用户可见原话为“继续完成”，持续目标要求继续获取、规范化、审核、索引与可观察登记；本轮为该目标接续，没有新增人工授权前置。目标保持active，数据阶段没有完成。

检查点UTC 2026-10-27T03:13:47+00:00：当前统一索引仍为 **808,265条工程片段、18个冻结批次**，本轮没有新增已激活知识片段。USDA目录标识 **11,680**，历史库完成 **100/1,704个指标＋版本分区**；后两项分别是目录与统计处理进度，不能算合格知识或互相相加。

## 已执行的续页修复

Ag Data Commons公开OAI ListRecords旧运行取得1,000页/10,000个标识后，仍有下一页令牌，实际状态为`page_budget_partial_not_complete`，PID86544已退出，父/page OS租约释放。先用CLI冻结v2代码、配置和终止状态（会话`2026-10-27-figshare-v2-page-budget`），再修改程序。没有杀健康采集进程或因状态陈旧而重新下载。

v3保留旧配置的总页预算含义；显式`max_new_pages`单独允许本次新页，最多1,000。新运行从旧计划和同一verb/set/until游标序列重放，复核原件、队列绑定与身份；已验证重放不作HTTP，也不耗费每页网络等待，避免无谓占用令牌寿命。原page队列的拒绝访问、退避与尝试预算继续有效。总重放有100,000页本地上限、运行有6小时观察上限；触限仍是partial，非全目录完成。不同run的相同标识不叠加。

真实新运行`global-usda-agdata-oai-records-20261027-03`（PID43437）已越过第1,000页，检查点元数据标识11,680。配置冻结于`usda-agdata-oai-continuation-v3-20261027.json`，仍选实际OAI集合`portal_1059`、原until时间。只读数量观察器PID43582已登记看板，目录标识可能包含删除标记；**没有把目录当数据附件已取得**。附件/逐文件许可与用途筛选仍须继续。

## 历史库实际协议与完整分区

按官方[Advanced Data API Queries](https://datahelpdesk.worldbank.org/knowledgebase/articles/1886686-advanced-data-api-queries)核对四维URL，实际试取：`https://api.worldbank.org/v2/sources/57/Country/all/Series/AG.AGR.TRAC.NO/Time/all/Version/202607/data?format=json&per_page=100&page=1`。HTTP200、27,867字节，返回19564行、196页及Country/Version/Series/Time变量。它是带source对象的JSON，与标准指标接口的两元素数组不同；没有把标准接口错误响应当数据，也未绕过访问拒绝。

新增独立`worldbank_archive.py`及CLI，冻结原农业目录12个source57指标×原版本目录142个ID，明确声明全部1,704分区。按版本ID降序、每分区全部分页顺序获取。版本身份纳入统计唯一键，原Country/Time代码和标签、精确JSON数值词元/null、原JSON位置与SHA分别保留；不补单位或ISO、不将历史重复数值当独立知识。

获取复用已登记的系统curl8.7.1及原二进制/模块SHA；无新增依赖安装或外部生成服务。每页受35秒、16MiB、2次尝试、间隔1.1秒、100GiB剩余空间门槛约束，父运行最多5,000页/24小时。429/503等待同页共享冷却；访问拒绝停止后续同主机请求；错误/未完成分区不进入完成导出。处理输出同样在每新页前检查空间余量。运行PID44731，检查点完成100分区/1,704，仍未完成全部历史库。

此前37/49标准序列的635,196行（392,299非空）是另一个已完成统计导出，不被新快照替代，也不与历史值宣称语义唯一。

## 首个完整版本的独立原文复核：全部为空值

使用SQLite在线backup取得独立本地快照，避免长只读事务阻塞活跃生产者。只选已标记complete的202607版本全部12指标，再由不调用生产解析/投影函数的审核器逐行重建。24份原JSON、全部234,768行，均校验四维身份、精确数值/null、原始变量、来源/版本目录指针、唯一键、分页完整性、原件SHA/字节以及实际成功HTTP attempt时间。报告`archive-reference-audit.json`、本地完成前缀manifest `global-worldbank-archive-202607-snapshot-20261027-01`。

**234,768行全部为null，新增非空值0。** 其中按当前提供方地理目录归类汇总地区37,788行、国家/经济体174,468、未分类22,512；这些维度有交集关系，不能再相加。202607是冻结目录返回的版本ID，不能从标签推断实际下载时间或所有指标更新日期。结果说明本次这些版本查询的缺值情况，不证明历史版本均为空，也不证明接口返回的统计内容客观为真。

这是活跃父运行的一个完成前缀，不是1,704分区全部完成。将来父导出会包含这些行，**前缀快照与父导出不得相加**。原件、SQLite、观测和receipt明细留本地隔离区，Git只存审核结论/hash/实现快照。全部下游index/train/distill/redistribute/external_teacher仍unknown；统计、空值、目录均不计R1。

## 看板实际故障与修复

真实`/api/raw-files`在本轮检查返回400：“汇总文件超过允许大小，请检查运行清单。”原因是追加登记清单达到约21MB，超过原16MiB通用summary限制；`/api/acquisition`仍200。修复为仅原件registry使用独立128MiB有界读取，其他汇总仍16MiB，单记录限制保持原规则。读取同时检查stat及实际最多预算+1字节；冻结路径、adapter、字节/mtime检查继续执行。

回归明确验证：超过16MiB的registry能刷新、普通summary仍拒绝；原件变化仍因`frozen_check_failed`移出；超过registry专属预算仍拒绝。预先成功构造Snapshot后，只重载已确认的8767只读服务（旧PID77395→新PID49295），同一`global-wave01-20261024-02-full`根快照。采集/规范化进程和8766端口未重启。实际`/api/raw-files`与`/api/acquisition`均恢复200，三张新来源卡可见，见`dashboard-check.json`。

`raw-registration-audit.json`在单次原子registry字节快照上核对全部41,186个已登记文件字节/mtime，以及相对基线登记前缀不变；未声称将全部原件SHA重读。后台继续追加可能使工作目录在提交后仍变化，这不代表丢失已提交检查点。

## 验证、边界与继续入口

完整回归575项通过，日志`data/interim/global-archive-assets-20261027-01/_all-tests-dashboard.log`。包括1,000页种子能实际接续、已验证重放无网络、活跃租约禁止恢复、版本键不覆盖、错误版本/字符串值/重复键不得发布、访问拒绝停止剩余版本，以及大registry与冻结校验。测试是合成工程夹具，不是R1/R2事实验收。

首次测试日志写入因目标目录尚未存在而未执行，创建规定的interim目录后实际运行并通过；首次checkpoint因真实raw页400未发布，修复后重新执行成功。CLI并无`dashboard`子命令，实际服务入口是`python -m raed_agritrust.dashboard`，该错误的help调用没有启动服务。wiki监督状态本身不含PID，已改从`_child.json`取真实40699，再用ps核对，不能把缺字段/错误锁路径当成后台已死。其CPU仍约100%，保留健康任务。

复现入口（这些ID已运行，不可再次启动）：

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/harvest_figshare_oai.py --config configs/acquisition/global-expansion-20261024/usda-agdata-oai-continuation-v3-20261027.json --run-id global-usda-agdata-oai-records-20261027-03
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/harvest_worldbank_archive.py --config configs/acquisition/global-expansion-20261024/worldbank-agriculture-archive-20261027.json --run-id global-worldbank-agriculture-archive-20261027-01
```

实际启动、观察、独立审核及服务重载命令保存在本轮interim脚本并纳入不可变会话源码快照。新工作需新ID；恢复先核对正确OS租约与PID，不重启这些实际活跃进程。原被拒绝门户、CGSpace拒绝窗口与其他来源的许可未知继续保留，不通过代理/认证绕过。

继续事项：USDA到终止令牌后逐篇公开详情/文件许可与附件；全部历史版本观测并完成非空/空值全量复核；PMC第5及后续全文、英国正文、英文维基的实际完成消费；语义近重复、农技条件/相关性/安全与独立数据审核。正式百万合格、独立Hit@5、R3/R4及学生/48GB仍未证明。费用0、教师调用0、没有公开上传或新增定时任务；目标不完成、不暂停。
