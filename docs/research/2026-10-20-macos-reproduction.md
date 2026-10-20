# macOS 新机复现结果

日期：2026-10-20（Asia/Shanghai）。已完成实际可得输入子集的认证恢复、清洗、资格映射、自动发布、索引、加载、检索、分页和看板验证。**未完整重建源机约 240 GB 数据，未完成课题验收，full_byte_identity=false。**

项目目录：`/Users/wangchunbo/Code/RAED-AgriTrust-SLM-restored`。原目录保留解压后的迁移材料、独立 key 和既有 documents；原 ZIP 按用户说明无需再提供，本轮不声明 ZIP CRC 或 ZIP 哈希已核验。

| 状态 | 实际结果 |
|---|---|
| seed_restored | true；12,941 文件，1,500,950,089 字节，认证与全部种子文件哈希通过 |
| raw_inputs_acquired | partial；AGRIS 87/1,242 文件、263,448,904 字节 |
| pipeline_rebuilt | true；新清洗、资格映射和自动发布均真实完成 |
| consumption_verified | true；加载、5 个检索命中引用、规范/原始/发布分页及本机看板通过 |
| full_byte_identity | false |

源快照 HEAD：`08069f3ad9de8c72fea7ff70bb4ecbc59e2fdb7d`。加密分卷 807,940,292 字节，SHA-256：`757ca406d21ce09833d1a1f04d80307b3d60a7e01216cf53230a744998ee8e6d`。原 `.env` 按字节恢复并保持不变，仅记录验证布尔值。

## 本轮实际数据量

清洗运行 `rebuild-20261020-01-full` 接收 1,106,393 条物理输入，生成 1,103,392 条规范记录、271,094 个正文精确不同的候选片段。50,086 条基准/评测来源记录保持与咨询索引和训练隔离。合成 fixtures 不计农业数据量。

资格映射：`rebuild-20261020-01-qualification`。自动发布：`rebuild-20261020-01-release`，状态 `ready`。

| v2 自动发布角色 | 实际数量 |
|---|---:|
| 知识语料 / 检索语料 / 索引文档 | 254,241 |
| 普通 QA 训练视图 | 179,078 |
| 证据 QA 训练视图 | 1,249 |
| messages 训练视图 | 180,327 |
| 自动评测 | 500 |
| 受控扰动 | 120 |
| 教师蒸馏 | 0，skipped |

以上均为 ADR-0006 自动协议产物，`human_review_performed=false`。普通 QA 事实性未校准，训练视图不表示已执行模型训练；证据 QA 不计作教师蒸馏 R3。冻结 v1 基线的正式 R1/R3/R4 数量仍为 0。

自动构造的 68 条 query/qrels 实测 Hit@5=0.0588，95% 区间 [0.0147, 0.1324]，中位检索延迟 0.419 秒。这是自引用自动池的管道测量，未证明 R2≥85% 或专家相关性效果。48 GB 单卡推理、学生训练、模型准确率、专家校准接地率与农业安全效果均未实测。

## 下载覆盖及缺项

87 个 AGRIS 文件全部与历史参考 SHA-256 相符。658 个唯一计划路径有尝试结果，其中 571 个失败；另 584 个没有完成结果。批量请求出现 URLError、连接中断和短响应，独立探测观察到 TLS 握手超时、异常 EOF 与 HTTP 403，因此停止批量请求，保留所有成功数据和续传断点。没有关闭证书验证或绕过访问限制。

当前 [FAO AGRIS 官方入口](https://www.fao.org/agris/agris-ods) 指向的目录本轮也返回 403。未取得的 1,155 个计划文件保持缺失。Wikipedia 是可选扩展，本轮未下载；未携带的完整农知材料等保持缺失，没有以小样本冒充完整数据。完整内部路径清单、原始日志与原文仅保存在本机受控 outputs/interim/data，不进 Git。

## 环境、修复和验证

主机为 macOS arm64，Conda 26.5.3；独立环境 `raed-agritrust-migration` 使用 Python 3.13.9，与源机 Python 相同。minimal YAML 的 7 个固定依赖版本全部匹配。源环境记录 474 个 Python 包，本机 minimal 环境有 23 个；未复刻源 Windows 完整环境或 GPU 栈。详细差异在本机 `outputs/compact-reproduction/rebuild-20261020-01/environment-diff.json`。

必要修复：Darwin 内存字节单位换算；下载登记与冻结基线去重；清除旧运行硬编码数量和达标提示；消费层从同一发布运行的实际资格侧表补齐缺失来源引用；来源族图读取结构化计数；发布分页分别报告扫描行数与字节数。资源阈值、来源用途权限和专家/教师门禁均未放宽。旧配置、已完成快照、原 `.env` 和四个迁移脚本不变。

- 431 项单元测试通过，包含 macOS/Linux 单位、重复登记、来源引用与分页单位回归。
- 清洗 `--verify-only`：26 个输出文件（含原文 SQLite）字节数及 SHA-256 通过。
- 独立只读数据库对账：1,103,392 records、1,106,393 links、271,094 chunks、272,419 chunk_links、1,078,281 exact_groups。
- 看板 24 项真实 API 请求通过，含 JSON/JSONL/Parquet/XML/HTML 原始分页、规范记录页不重叠、原始行号与 ID 对齐、深页读取及冻结库 size/mtime 不变。
- 发布普通 QA 连续两页各 3 条、样本 ID 无交集；扫描 3 行与 2,382 字节分别验证。
- 41 张图、29 种表现形式、820 次双宽度 SVG 渲染通过；来源族图使用真实数值。
- 浏览器已检查首页图表、新运行 ID、真实数量、规范记录和新发布运行选择；看板已作为本轮交付页面保留。

查询「水稻稻瘟病的症状」返回 5 个有正文、doc_id、chunk_id 与来源关联的结果。示例 chunk_id：`11afe1aef864c801c8e4fc6b0a919ca0526988485237dd09651391b3a97cb27f`，来源 `disc-mxode-chinese-qa-afaf`。部分源快照片段的 source_id 原为空，消费层只读使用同一运行 `data/interim/auto-release/<run>/elig-v2.sqlite` 的 index 放行映射补齐；不猜来源，不修改发布文件。搬移此项目时须保留该侧表。

清洗用时约 1,275 秒（含最终发布快照），原生进程峰值 1,492.06 MiB，清洗目录逻辑体积约 22.104 GiB。资格映射约 180.726 秒，发布约 736.321 秒；发布峰值没有独立采样。最终 data 逻辑量约 30.897 GiB、outputs 约 0.299 GiB；这些不是 APFS 实际分配峰值。完整下载尝试耗时另计，不将网络等待算成清洗性能。

## 最短使用入口

看板：[http://127.0.0.1:8765](http://127.0.0.1:8765)。当前服务已启动，仅监听 loopback。关闭后可执行：

```sh
cd /Users/wangchunbo/Code/RAED-AgriTrust-SLM-restored
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m raed_agritrust.dashboard --root . --run-id rebuild-20261020-01-full --port 8765
```

```sh
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m raed_agritrust.cli auto-release-status --root . --run-id rebuild-20261020-01-release
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m raed_agritrust.cli auto-release-load --root . --run-id rebuild-20261020-01-release --role ordinary_qa --limit 3
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m raed_agritrust.cli auto-release-query --root . --run-id rebuild-20261020-01-release --query '水稻稻瘟病的症状' --top-k 5
```

新配置与 RUNS 在 `outputs/compact-reproduction/rebuild-20261020-01/configs/`；本轮会话 manifest 同时归档其精确内容。全部执行日志与验证结果在该运行的 outputs 目录。未来补充下载后应使用新 run_id 重建，不能覆盖或续写本轮已完成快照。

Git SSH 远端保持 `git@github.com:12334rrr/RAED-AgriTrust-SLM.git`。复现修复与脱敏报告归档到独立分支 `codex/rebuild-20261020-01`，不覆盖远端现有分支。提交与推送的实际结果见本轮会话 manifest 对应 Git 日志及最终交付记录。
