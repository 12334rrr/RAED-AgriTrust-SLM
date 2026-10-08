# 农业数据看板、原始 JSON 分页与达标说明

## 可见用户请求

- 用户原话：「目前整体的数据量太大了 直接子在vscode中打开存在问题能否做一个前端界面 使用图表的 各种形式 全面的展示数据的情况要求所有的图都要尽可能使用 使用尽可能丰富的图进行展示 适合展示数据的形式都要使用」。
- 用户对初版显示的回复：「能正常显示」。仅指初版显示确认，不代表后续改动已实屏验收。
- 用户后续原话：「首先存在大量的图标信息的确实 其次看不到示例的数据 数据应该能够分页展示原始的json数据吧 目前是否可以生成项目的数据已经满足项目要求了 去一些官网 科研网页学习以下其他的网页的情况 尤其是有大量数据需要展示详情的情况」。
- 用户原话：「继续完成」。

本文是上述可见请求、答复及执行结果的整理，不是客户端自动导出的完整历史，不保存隐式思维链。跨 2026-10-08 / 09 的中断工作合并交付；基线为 `72aee538d10d05767e7438497a1cfdb9438d3fc6`。

## 决策与实际交付

使用 Python 标准库的本机只读 HTTP 服务与本地固定版本 ECharts，而不是把数十 GB 数据载入前端。完成快照 `full-20261008-v3` 未覆盖。将 5,337,025 条规范记录的六列标量元数据复制到独立可重建浏览索引；不解压或复制正文，不改变源 SQLite、JSONL、分片或审核状态。

初版提供 41 张图、29 种表现形式，涵盖输入流向、来源、质量、语言、年份、领域、授权、去重、拆分、文件与资源等。根据后续反馈，将“图标信息”按图表标签 / 统计信息缺失理解，补默认展开的统计摘要与完整数据表入口、提高说明可读性，调整为较宽的图卡；当前分区内保留已初始化图实例，切换分区才释放，导航可滚动。

首页增加从真实数据库取得的固定首条示例，不使用伪造示例或宣称统计抽样。增加独立原始 JSON 分页：原始文件清单可筛选，默认自动展示真实第一页，支持页长、前后页、跳页、复制和本页导出。JSON / JSONL 保留原始字段；Parquet / XML / HTML 分别说明转换视图，HTML 只显示文本。规范记录默认 JSON 分页，可切换表格，详情能跳到对应原始文件和零基行号。字段截断及预览限制明示。

单独增加 R1–R7 达标页面。当前 1,487,662 个候选片段，正式 R1 为 0；800,461 条蒸馏原文准备不等于生成问答，正式 R3 为 0；500 个待审问题不等于专家题，正式 R4 为 0。来源授权、独立证据、专家校准、四维 / 农药安全标签以及训练和同协议评测尚待完成。没有新增教师调用、训练、GPU、数据外发、授权放行或验收成果。

## 官方来源与失败记录

公开调研来源和采用方式完整记录在 `docs/research/2026-10-09-data-dashboard-research.md`：

- https://huggingface.co/docs/dataset-viewer/en/rows
- https://huggingface.co/docs/dataset-viewer/en/filter
- https://techdocs.gbif.org/en/openapi/v1/occurrence
- https://www.ncbi.nlm.nih.gov/datasets/docs/v2/getting_started/
- https://help.zenodo.org/docs/deposit/about-records/

首次网页检索连接失败，重试成功。GBIF 新闻页正文失败、动态 API 文档提取有限，不声称完成这些站点的实屏操作。

ECharts 6.1.0 官方 release / LICENSE 已核对；初次 Python HTTPS 和 raw GitHub 大文件下载失败，后从固定 npm 包取得，核对注册元数据 SHA-512，保留 Apache LICENSE、NOTICE 和 d3 BSD 声明。版本、上游提交及本地文件 SHA-256 见 vendor/provenance.json。没有运行时 CDN、统计上报或用户数据上传。

自动浏览器预览两次因管理员策略校验不可用而被拒绝，没有使用其他浏览器工具或间接方式绕过。因此新界面实屏 / 移动端交互验证尚未完成；用户的初版显示确认与离线图形测试分别记录。

初版后台启动健康检查曾因汇总 JSON 大小写同名键的 PowerShell 转换而超时，改为独立 `/api/info`，实际启动、复用、停止均已执行成功。一次 API 测试错误地要求原始 prompt 等于规范 question，随后核对原始 ID、原始行号及 NFKC 规范化后一致，修正测试口径；不是静默改写原始数据。多次补丁上下文匹配失败没有写入部分文件，校正上下文后应用。

## 实际命令与验证结果

环境为 Windows、Anaconda Python 3.13.9、已有 pyarrow 21.0.0、Node 24.19.0。源码没有修改冻结清洗处理文件；校验脚本逐一比对 frozen processing_files SHA-256 通过。本轮未重算全部 47 GB 数据库 / 大出口哈希，原库体积与修改时间保持一致。

```powershell
$env:PYTHONPATH='src'
$env:PYTHONIOENCODING='utf-8'
python -m unittest discover -s tests -v
node --check src/raed_agritrust/dashboard/static/app.js
.\scripts\start_data_dashboard.ps1 -PythonPath 'G:/Languages/Anaconda/Anaconda/python.exe'
python scripts/audit_data_dashboard.py --out outputs/data-dashboard/api-validation.json
node scripts/check_data_dashboard_charts.mjs outputs/data-dashboard/validation-snapshot.json outputs/data-dashboard/chart-validation.json
```

实际执行退出码均为 0。全部 370 项 Python 测试通过（5.179 秒），包含 9 项新工程夹具测试：原库只读、分页不重叠、联合筛选计数、原始位置、空正式出口、缓存复用、压缩大小限制、JSON 错误与路径 / Host / Origin 防护。新夹具是合成工程数据，未计作农业成果。

真实 loopback 接口审计 24 次通过，覆盖 JSON、JSONL、Parquet、XML、HTML，规范和原始分页不重叠，Mxode 原始 id / prompt / response 字段、来源行定位、Parquet 最后页、基准和风险实际计数、12,226 份原始文件以及空正式出口。记录里只保存路由、来源、体积、耗时和断言，不存原文问答或用户记录。

41 张图在全量加 9 个来源范围、360 / 760 宽度下完成 820 次离线 SVG 渲染，无 NaN / Infinity 坐标；规范状态与来源流向守恒，全量专属统计不随来源筛选改变，仪表盘使用正式合格数量。SVG 检查不等于浏览器布局或交互验收。

本地浏览缓存实际 1,555,562,496 字节，覆盖 5,337,025 条。首次构建曾实测 183.92 秒；本轮启动复用缓存。最新 API 审计单次最大 0.2565 秒（含汇总）；均不是并发压测或性能保证。精确逐请求结果见 `docs/research/2026-10-09-data-dashboard-validation.json`。

## 交付、归档与后续

服务运行在 `http://127.0.0.1:8765`；首页、原始 JSON 和达标页面分别为 `/#overview`、`/#raw`、`/#readiness`，已有页面需刷新加载新代码。命令、页长、字段上限及只读边界见 `docs/data/dashboard.zh-CN.md`。

原有三个未跟踪历史校准报告路径保留，不暂存或删除。新代码、许可、公开调研、审阅过的统计报告与此可见记录将以独立 session ID `2026-10-09-data-dashboard-explorer` 冻结，执行 verify-all 后仅暂存本轮明确文件，通过配置的私有 SSH 远端提交和推送。此句描述归档后的待执行动作；实际结果以工具输出和 Git 为准。包含 manifest 的提交可由 `git log -- docs/ai-sessions/2026-10-09-data-dashboard-explorer/manifest.json` 查询，避免自包含提交哈希。

仍需实际用户屏幕复核新分页和图表布局；课题数据验收工作依完整整改提示词补授权、证据和专家，不以候选数量、图表丰富或工程测试成功代替验收。
