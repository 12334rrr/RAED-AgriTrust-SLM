# 2026-12-10 开题答辩看板与原始数据恢复

本记录为可分享的用户输入和执行摘要，未导出客户端完整对话。用户通过附件提供《执行提示词｜开题答辩看板与原始数据完整恢复》，要求“有私有仓库访问权限的同事克隆项目，按 README 一条启动命令打开本机看板”，并在隔离环境进行浏览器获取和全量验收。用户要求保留唯一原件，发现授权、源站或资源阻塞时优先完成真实演示，记录具体待补。已提交的任务原文参见 `prompts/RAW_DATA_DASHBOARD_RESTORE.zh-CN.md`。

- 起点 `8b2d0ee`。检查仓库政策、课题要求、两份主提示、稳定审计、12 月 7 日数据交接及 12 月 10 日旧版 183 件 replay 报告。主工作树已有 1,168 个跟踪删除、71 个未跟踪报告，保留这些用户改动。根目录白名单检查中保留预先存在并忽略的本机工具文件。没有删除主库存或唯一原件。
- `python scripts/freeze_raw_inventory.py --output data/interim/raw-recovery-20261210/_physical.jsonl` 盘点 164,458 个完整文件，98,428,037,574 B。另有 564 个分片。逐件清单 SHA-256 为 `fcaf3fa8e999af21e71025c8c973348631acc9185ba4ee4df6ef8e48cf1c4f7a`。从 Git 读历史登记，工作区的删除项原样保留。覆盖表中 2,553 个具有已配置的 SHA-256 候选，161,905 个仍待补。十二个候选源站返回 404 或字节哈希漂移，单列并从全量入口排除。既有 183 件报告仍按其历史子集解释。
- 实现来源注册表、共享采集脚本、固定大小与预算独立校验、本机续传与目标锁、过期队列复核、恢复登记、浏览器任务控制、数据图表和 R1–R7 答辩页。改后续看板时，保留原始路径和旧登记事实。主仓库 Git 分支 `codex/raw-dashboard-recovery`，代码 `e60eee8`、`f8f77b4` 已推送私有 SSH 远端。
- 使用远端浅层稀疏独立检出启动 `e60eee8`，再用本机 Git 对象引用加速私有 SSH 完整工作树浅克隆 `f8f77b4`。均无原件、队列、加工库或 `.env`。运行 `bash scripts/start_frontend_anaconda.sh --download --port 8788 --foreground`，Anaconda Python 3.13.9，真实 Chrome Headless 点击三个来源族样例，核对 SHA-256、路径、格式、自动更新及预览。结果和任务 ID 见 `docs/data/raw-recovery-20261210.samples.json`。
- 隔离根将三件样例整体移到保留位置，代码与队列状态保留。重新打开看板观测归零，再点击恢复三件，逐件相同。两个独立对比路径各匹配 3、缺失 164,455、多出 0、变化 0。全量入口实测展示候选与缺口，点击启动再取消，重复点击复用任务。跨进程对同一目标和真实 Range 中断仅有局部夹具或处理逻辑，尚无端到端压力验收。早期中断全量尝试留下 13 个同哈希文件，另列证据，不计入两条演示样例比对。
- 定向 `PYTHONPATH=src python -m unittest tests.test_raw_only tests.test_pipeline_download tests.test_global_acquisition -v` 38 项通过。shell 与 JavaScript 语法检查通过。干净完整工作树全量 1,127 项，1 失败、7 错误、14 跳过。相同环境在 `8b2d0ee` 复跑得到相同失败项和错误项。旧环境缺 `mwparserfromhell`，组合回归已加载 NumPy，分别触发既有错误与断言。归档前 `verify-all` 验证 180 个会话清单和 2,161 个存档对象；新会话落盘后再验证。
- 公开来源核对：PMC 的 AWS HTTPS 入口与更新时间说明、FAO AGRIS ODS 门户与撤回条件、Wikimedia 导出限流说明、HSE Crown 材料与版权例外。URL 和分来源原因见 `docs/data/raw-recovery-20261210.zh-CN.md`。原件、完整逐件索引、浏览器截图、缓存及日志留在 `data/interim/raw-recovery-20261210/`；未使用付费接口、教师服务或公开上传。受控存储尚未批准分享完整逐件清单，完整恢复仍待验收。
