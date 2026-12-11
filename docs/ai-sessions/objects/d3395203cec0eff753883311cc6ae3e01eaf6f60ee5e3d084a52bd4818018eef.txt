# 2026-12-11 开题答辩看板实施与验收

## 用户可见需求

用户通过粘贴文件提交「开题答辩看板与数据下载执行提示词」，原要求已随基线存于 [执行提示词](../../prompts/DEFENSE_DASHBOARD_DOWNLOAD_AND_DEMO.zh-CN.md)。本轮需求摘要为在现有私有项目上交付可独立操作的答辩看板，从授权 SSH 克隆开始，经选择来源、数量、预估、下载与校验、任务记录，到原件浏览和保存。需要保留历史恢复与研究功能，使用隔离环境保护主工作区，执行真实 Chrome、至少三源及 5,000 条真实记录的验收，并交付手册和证据。此记录为显式摘要，没有客户端完整消息导出。

## 决策与实施

基线 `c9fbc9f0f446b00fb4eaa341e129b2f02f4a5dc8`。主工作区已有大量未提交清单变更，使用独立 `codex/defense-dashboard` 工作树并在受控目录另做私有 SSH 检出。基线 Anaconda 启动链路和旧五页先以 Chrome 实测。新用户主页采用「答辩总览／数据下载／数据浏览／研究资料」，顶部保留帮助。旧研究锚点、旧答辩和库存维护的路由按验收报告映射。

沿用现有受控采集、零费用计划、权限、版本、重定向、目标租约、续传及校验机制。浏览器提交已登记来源和数量，由服务端分配和预检。使用本机回执更新库存，合格文件同步追加到扩展清单。严格区分展示与保存权限以及正式研究数据口径。实现中观察到可变内容与历史散列冲突、重试覆盖旧任务的参考队列以及并发登记争用，分别用独立当前快照位置、冻结任务回执、可等待的操作系统文件锁解决并复测。主要提交依次为 `75c229c`、`151378e`、`467b2fc`、`9285018`。

来源依据、源站检查时间与权限条件见 [来源记录](../../configs/acquisition/dashboard-source-review.json) 和 [验收报告](../guides/defense-dashboard-acceptance.zh-CN.md)，含 PMC AWS 官方说明、CGSpace 逐项许可、GOV.UK 官方发布与使用条款、FAO 数据入口、Wikimedia、World Bank 文档 API 和 Figshare OAI。只在受控本机保留原件及调试内容。

## 命令与实际结果

- `git clone --depth 1 --single-branch --branch codex/defense-dashboard git@github.com:12334rrr/RAED-AgriTrust-SLM.git` 从配置的私有 SSH 远程完成。先检查原件、旧队列和 `.env` 均为空，再按增量实施提交快进。最终浏览器验证代码为 `92850181249f9c825e84ab8419ae68e523f05701`。验证前把前轮生成物移入受控试验目录，维持空库存。
- `bash scripts/start_frontend_anaconda.sh --foreground --no-open --port 8801` 在 macOS arm64 和已有 Anaconda Python 3.13.9 启动。使用 Chrome 158.0.8127.108，经 DevTools 测试。不依赖实时浏览器外部资源。另在阻断外网的浏览器和源站代理条件下检验首页、下载、浏览和帮助。
- 推荐样本真下载、文件校验与任务筛选完成，3 个来源、5,482 B，CGSpace 文本和 GOV.UK CSV 保存后 SHA-256 相符，PMC 导出公开字段。扩展试验总计 8 个来源、8 个校验文件、2 个归档、1,905,990 B，1 个 AGRIS 固定对象长度不符未入库。实际 9 次任务的回执重启前后相同。
- 在授权 PMC 既有真原件的隔离副本验证 5,200 个文件和元数据记录，24 条／页，217 页，末页 16 条，过滤、回退、查询和预览通过。手机 360、390，平板 768，笔记本 1280，投屏 1920，以及真正的 125% 和 150% Chrome 浏览器缩放检查无整页溢出。测试夹具的 404、错误散列、部分成功、取消、续传、重复提交和重启与源站验收单列。
- `PYTHONPATH=src:/private/tmp/mwp-072 /opt/anaconda3/envs/raed-agritrust-migration/bin/python -S -m unittest discover -s tests -v` 运行 1,139 项，跳过 18 项，其余通过。已核验独立 parser 为项目先前审核的 0.7.2。另跑 `bash -n scripts/start_frontend_anaconda.sh` 及 `git diff --check` 通过。会话归档前独立验证 186 份既有会话、2,174 个历史对象。
- 本机证据根为 `data/interim/defense-dashboard-20261211/`。Chrome 脚本、缩放矩阵、基线截图、最终截图、下载回执、源探测及测试日志均在该目录。主要文件指纹见 [验收报告](../guides/defense-dashboard-acceptance.zh-CN.md)。正式交付手册见 [快速上手](../guides/quickstart-data-download.zh-CN.md)。

## 限制与后续

当前 AGRIS 测试对象发生版本变化，World Bank 和 Europe PMC 本机未得到可执行响应，其他未完成逐件取回的来源只报告入口和已核验范围。历史物理全库恢复仍按旧冻结基线单独验收。可浏览 PMC 记录属于原件及公开元数据计数。正式课题验收、训练后的学生模型和实测性能并未由本轮证明。主工作区未提交修改及库存保持原样。交付通过已配置私有 SSH 分支发布，最终归档提交可按 manifest 路径定位。
