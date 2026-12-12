# 8767 商业级前端优化 · 实施会话

## 用户可见要求

用户原话摘录 “只改呈现层，绝不改动正式 R1–R4 计数、候选数据、训练数据和评测结论”，以及“/api/status 与 /api/summary 的 503 必须保留为真实降级状态并配可操作的引导”。

本轮按 `prompts/DASHBOARD_COMMERCIAL_OPTIMIZATION.zh-CN.md` 在本机 8767 实施。要求统一 AppShell、导航、字体、色彩、圆角、间距与 67 个 SVG 图标，整改总览、图表、原始文件、语料、维基、研究工作台、来源、质量、存储、验收、下载、获取及各旧工具直达路由。恢复 45 条真实影像记录、8 个实时图表与 31 个历史图表、图表 CSV/PNG 与表格，并修复库存容量空白、datalist 赋值异常、资格页裸样式与 390 px 溢出。保留权限和诚实的不可用状态，提交验收矩阵和不可变会话清单。

归档范围为用户可见请求及事实摘要、决策、命令和结果。未取得客户端正式聊天导出。

## 基线、决定与产出

- 基线 `e521097`，分支 `codex/raw-dashboard-recovery`。原有大量 `data/` 删除和其他未跟踪内容、`src/raed_agritrust/raw_recovery.py` 修改保持在原工作树。只暂存本轮代码、文档和指定测试。
- 阅读仓库政策、专项优化提示词、需求、架构、会话协议、12-12 基线审计及数据整改入口。12-07 严格审计仍记录 `formal_data_completion=false`，R2 独立命中率与 R3 接地率未实测。界面未升格候选或历史数据。
- 采用共用导航、设计 token 和自绘 SVG，答辩页保留独立演示布局。已有 Python 服务、原生静态模块和 ECharts 6.1.0 继续使用。工具检查实际本机发布状态后开放控件。
- `/download` 与 `/#download` 使用同一页面和队列代码。历史批量恢复使用既有 `/raw#download`。资格入口迁入共享导航，原内联脚本改为 CSP 允许的本地模块。
- 图表由既有数据描述器构建。实时和历史 URL 范围独立，卡片按可见且尺寸可用时初始化，切换时释放，支持空态和表格导出。历史冻结值使用旧接口。
- 影像使用逐对象内容许可。只有 The_Crop 的两张 PNG 当前允许内容预览，其余 43 张保留元数据。JPEG 支持以显式许可、扩展名、文件签名、尺寸、冻结长度、mtime 和 SHA-256 校验为前提。各对象的现有许可及用途字段未改。图片未复制进静态目录或 Git。
- `/api/capabilities` 仅归并库存、历史、快照、发布、检索及模型验证状态；`/api/raw/media` 提供当前库存的逐件呈现字段。新增的库存字段为扫描时间。数据准备任务、模型训练和正式评测均未执行。
- 实现提交 `0757f2a` 已通过配置的 SSH origin 推送至同名私有分支。仓库采用前端代码提交与归档提交分别锚定的做法。
- [设计系统](../design/dashboard-design-system.zh-CN.md)、[图表清单](../design/dashboard-chart-inventory.zh-CN.md)、[影像清单](../data/dashboard-media-manifest.zh-CN.md)、[验收矩阵](../design/dashboard-acceptance-20261212.zh-CN.md) 已写入仓库。

## 验证与留存

检查使用本机 Python 3.13.9、Node 24.22.3、Chrome Headless。原端口无活动下载且项目清洗任务为 done。执行 `bash scripts/start_frontend_anaconda.sh --no-open` 后在 8767 验证。浏览器证据禁用外网请求，截图留在本机。

- 使用本机 curl 对账 `/api/info`、`/api/status`、`/api/summary`、`/api/raw/overview`、`/api/historical-charts`、`/api/capabilities`、`/api/raw/media` 和 `/acquisition`。状态和汇总均为 503。库存仍为 164,460 文件、98,334,912,659 字节、28 来源组、5,228 已核验、106,179 可预览及 45 影像。仓库媒体台账生成时用只读方式复核了资产摘要和实际 SHA-256。
- `node --check src/raed_agritrust/dashboard/static/<文件>` 检查所有非 vendor JS 和 MJS，均通过。
- `node scripts/check_data_dashboard_charts.mjs data/interim/dashboard-commercial-20261212/_before-historical-charts.json data/interim/dashboard-commercial-20261212/_offline-chart-check.json` 通过。10 种来源范围，360 与 760 px，620 次离线 SVG 绘制；历史 R1/R3/R4 仪表读取正式值且仍为 0。
- `PYTHONPATH=src python -m unittest discover -s tests -p 'test_dashboard*.py' -q` 34 项通过。 `PYTHONPATH=src python -m unittest tests.test_pipeline_download tests.test_raw_only -q` 21 项通过。覆盖 JPEG 登记、MIME、未许可拒绝和路由。
- `PYTHONPATH=src python -m unittest discover -s tests -v` 跑了 1,143 项，7 个失败、27 个错误、6 项跳过。源代码基线使用 `git archive HEAD src` 在证据目录另存并以其作为 PYTHONPATH，1,142 项、7 失败、31 错误、6 跳过；本轮最终失败/错误测试名称均在该基线中复现。涉及未落盘夹具和发布数据、第三方依赖和已加载的 NumPy 等。详细日志保存在本机。
- 浏览器检查由 `node data/interim/dashboard-commercial-20261212/_browser.mjs`、`--smoke`、`--interact` 执行。31 个路由、62 套截图，页面均未发现整页横向溢出或未捕获异常。25 项主要交互检查通过，39 图逐张检查 Canvas 像素、数据表与 PNG/CSV 输出。42 组额外视口检查没有横向溢出。关键截图和打印件一并留存。A4 输出 2 页，含 R9 与演示正文，已隐藏推广按钮与导航。
- 基准文字对比样本为深文字对底色 12.76:1、次级文字对次级面 5.54:1、白字对品牌按钮 6.35:1、警告对卡面 6.60:1。完整无障碍审计仍未进行。

取证目录 `.workbuddy/screenshots/dashboard-commercial-20261212/`，原审计 `.workbuddy/screenshots/audit-20261212/`。原始命令输出和临时脚本位置 `data/interim/dashboard-commercial-20261212/`。项目根目录没有新增文件，原有忽略配置和工具状态保留。归档前执行 `PYTHONPATH=src python -m raed_agritrust.cli verify-all --root .`，验证 200 个会话 manifest 和 2,191 个对象。

## 可以继续复核的范围

未挂载加工快照，当前索引、维基、训练出口及专家包只可验证真实降级。任务提交、取消、重试、历史批量恢复未对当前真实库存执行。验收证据覆盖各路由及其主要交互，逐元素无障碍检查、完整有数据版工具页、多浏览器和冷启动性能需要补测。最终研究验收以实际冻结审计为准。
