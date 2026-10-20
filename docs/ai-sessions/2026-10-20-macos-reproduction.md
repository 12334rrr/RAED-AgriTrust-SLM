# macOS 新机复现会话记录

日期：2026-10-20（Asia/Shanghai）。这是本轮可见请求、执行和结果的脱敏整理，非客户端完整历史导出，不含隐式思维链。

## 用户可见请求

- 原话：「进行复现实现」，附 2026-10-19 小于 1 GB 种子包复现说明。
- 补充原话：「原zip 已经不需要了我已经解压到当前目录下了 .key文件也已经放置好了也在根目录下」。
- 继续请求原话：「继续完成」。

用户选择重新下载与计算，接受字节不一致；授权独立环境、认证恢复、既定公开数据下载、清洗、检索、看板、必要兼容修复和记录。不包含付费生成、外部 Embedding、GPU 租用、公开发布。保持 private 及原 SSH 远端。

## 已执行的前置步骤

- 当前原目录是迁移包外壳。保留迁移材料与 documents，以同级尚不存在的 `RAED-AgriTrust-SLM-restored` 为新项目目录；恢复脚本禁止将目标放在包目录内部。
- 使用已有 `/opt/anaconda3`，按原 minimal YAML 建立 `raed-agritrust-migration`。Python 3.13.9 与 7 个固定依赖版本匹配；Parquet、Zstandard、AES-GCM、YAML、HTML 五项合成依赖检查通过。minimal 环境不冒称源机完整环境。
- 在独立 key 到位后调用 `restore_transfer.py restore --bundle <原目录> --key-file <独立文件路径> --target <新目录>`。不输出 key 或 `.env` 内容。认证恢复 12,941 文件、1,500,950,089 字节；env_verified/all_file_hashes_verified 均为 true；源 HEAD 为 `08069f3ad9de8c72fea7ff70bb4ecbc59e2fdb7d`。
- 原 ZIP 按用户说明无需再提供；没有原 ZIP，就不将 ZIP CRC 或 ZIP hash 标为本轮核验。加密分卷实际 807,940,292 字节，SHA-256 `757ca406d21ce09833d1a1f04d80307b3d60a7e01216cf53230a744998ee8e6d`。
- 完整读取 AGENTS、CLAUDE、README、requirements、architecture、会话协议、ADR-0006、最近迁移记录和稳定审计。保留原未提交爬取脚本、原始视图清单与三个未跟踪脚本。
- 初始 `verify-all`：36 个会话 manifest、220 个归档对象通过。

## 修复和检查

1. 首次 426 项测试出现 5 个错误，均由 macOS `ru_maxrss` 单位换算错误引起。Darwin 按字节换算 MiB，其它支持的 POSIX 路径保留 KiB 换算。资源阈值没有放宽，新增双平台单位回归。
2. 修复下载扩展与新冻结基线的重叠：同一 primary 原始路径只统计一次，并保留冻结基线来源元数据；独立扩展继续显示。新增合成回归。
3. 看板移除写死的历史输入/规范记录/候选片段/蒸馏准备数、旧教师试点数、旧自动指标及 R1/R4 达标提示。统计从当前快照、当前所选发布运行读取，未测效果保持未测。
4. 最终 Python 全量回归 431 项通过；前端 Node 语法检查、41 图/820 次 SVG 渲染通过。项目测试不是农业事实正确性或模型验收证明。
5. `.env` 与四个原脚本均与认证恢复的原文件哈希相符，只保存比较布尔值；不记录 `.env` 哈希或内容。
6. 真实检索消费发现旧基线的 source_id 为空，而 v2 资格侧表已有确切映射；消费层只读关联同一 run 的 record_id/sid，且仅补齐 index 已放行的映射，新增正反回归。完成快照不改写。
7. 浏览器检查发现来源族图把结构化计数对象当成数值；修复图表适配并校验 numeric counts。发布分页将扫描字节误标成行数，现分别输出 scanned_rows/scanned_bytes，并验证连续游标。

官方依据：

- Darwin 内存计量：https://github.com/apple/darwin-xnu/blob/main/bsd/man/man2/getrusage.2 （ru_maxrss 为 bytes）。
- AGRIS 当前入口：https://www.fao.org/agris/agris-ods ，其目录链接 https://data.apps.fao.org/catalog/dcat/agris 本轮 web 工具返回 403；旧入口也不可访问。不绕过认证或关闭 TLS。

## 数据获取与运行绑定

采用保留 TLS 验证的 `scripts/rebuild_compact_project.py fetch`，先试 3 个再尝试 AGRIS 全组。试下载 2 个成功、1 个 IncompleteRead。全组大量 TLS 握手超时、异常 EOF、连接中断，独立探测还发现 403；因此中止批量访问，保留成功文件、日志与续传断点。

冻结前实际取得 87/1,242 个 AGRIS 文件，共 263,448,904 字节；87 个均与历史参考 hash 相符。658 个唯一计划路径已有尝试结果，571 个失败，584 个没有完成结果。详细路径/原始日志仅留受控 outputs/interim，不进入 Git。Wikipedia 是可选扩展，本轮未下载；缺失的农知完整材料等保持缺失。

运行 ID：`rebuild-20261020-01-full`、`rebuild-20261020-01-qualification`、`rebuild-20261020-01-release`。配置由工具新建在 `outputs/compact-reproduction/rebuild-20261020-01/configs/`，关联一致；执行前将 client_date 设为本轮日期，将新发布配置的旧教师试点授权设为 false，原配置与 `.env` 不变。

本轮进程的 TEMP/TMP/SQLITE_TMPDIR 指向项目 outputs。输入冻结后不再下载。实际执行入口包括：

```sh
PYTHONPATH=src python -m unittest discover -s tests -v
PYTHONPATH=src python -m raed_agritrust.cli verify-all --root .
python scripts/rebuild_compact_project.py --root . fetch --plan outputs/compact-reproduction/compact-20261019-01/download-plan.json --group agris --limit 3 --allow-network
python scripts/rebuild_compact_project.py --root . fetch --plan outputs/compact-reproduction/compact-20261019-01/download-plan.json --group agris --allow-network
python scripts/rebuild_compact_project.py --root . configs --run-id rebuild-20261020-01
PYTHONPATH=src python -m raed_agritrust.cli data-unify --root . --config outputs/compact-reproduction/rebuild-20261020-01/configs/full.json --run-id rebuild-20261020-01-full --dry-run
PYTHONPATH=src python -m raed_agritrust.cli data-unify --root . --config outputs/compact-reproduction/rebuild-20261020-01/configs/full.json --run-id rebuild-20261020-01-full
```

上面的 python 实际为 `/opt/anaconda3/envs/raed-agritrust-migration/bin/python`。运行日志留在 `outputs/compact-reproduction/rebuild-20261020-01/logs/`。后续顺序由本地一次性 `_continue_pipeline.py` 控制：只有清洗真实完成，才执行 verify-only、v1 资格映射、v2 自动发布和状态读取；失败即停止，不写假完成标记。脚本位于 `data/interim/rebuild-20261020-01/`，不入 Git。

## 实际后续结果

清洗完成并独立 `--verify-only` 通过 26 个文件（包含原文 SQLite）。补充只读对账通过：输入 1,106,393，规范记录 1,103,392，候选片段 271,094。来源族拆分、清洗逻辑体积和进程峰值均由本轮数据库/原生计量取得。补充审计最初读取了源机旧日志路径而失败；改读本轮真实 verify-only 输出后通过，原错误日志保留，不修改数据或通过标记。

v1 资格映射耗时 180.726 秒，v2 发布耗时 736.321 秒，均退出 0。发布 ready：254,241 知识/检索/索引文档、179,078 普通 QA、1,249 证据 QA、180,327 messages、500 自动评测、120 扰动；教师蒸馏 skipped、R3=0。自动构造 68 题池的 Hit@5=0.0588，置信区间 [0.0147,0.1324]，不是专家相关性金标或 R2 验收。

加载 ordinary_qa/evidence_qa、稻瘟病示例查询与 5 个引用均通过。初次消费检查因空来源字段停止，随后按真实侧表关联修复；本地发布分页探针初次误用 items 字段，按实际 API 的 rows 契约修正后两页各 3 条且 ID 无交集。保留失败探针日志，不把失败隐去。

看板已在 `http://127.0.0.1:8765` 启动，24 项 API 检查全部通过，覆盖规范记录、原始 JSON/JSONL/Parquet/XML/HTML、深页、出处 ID、冻结数据 size/mtime。41 图、29 种表现、820 次 SVG 渲染通过。浏览器实际核对新 full/release 运行、真实统计与新发布选择；补齐审计元数据后，首页显示 22.10 GiB、来源族 51,058 dev / 97,166 test / 928,480 train，没有沿用旧统计。只重启本轮已核对 PID 的服务，未停止其它项目服务。

真实状态：seed_restored=true；raw_inputs_acquired=partial；pipeline_rebuilt=true；consumption_verified=true；full_byte_identity=false。未执行教师调用、外部 Embedding、GPU、学生训练或公开发布。自动结果保持 human_review_performed=false，v1 专家与正式验收状态不伪造。

结果报告：`docs/research/2026-10-20-macos-reproduction.md` 及同名 JSON；独立清洗对账：`docs/research/2026-10-20-full-unification-completion-audit.json`。精确新配置与 RUNS 同本轮会话归档，不含密钥。一次性脚本均留在 `data/interim/rebuild-20261020-01/_*.py`；原始咨询内容、完整内部路径清单和下载日志均不提交。

最终根目录仅有标准项目布局与迁移前已有的被忽略 `.cache`、`.env` 等状态。本轮工作文件均在 docs/data/interim/outputs 的对应运行目录。SSH 只读访问成功；远端 HEAD 已不同于源种子 HEAD，因此使用新分支 `codex/rebuild-20261020-01` 归档本轮代码/文档，保留远端现有分支和所有用户修改，不 reset/clean、不全量暂存、不强推。最终提交和推送结果由本 session manifest 对应的 Git 日志及实际远端检查确定。
