# 原 8767 看板侧栏与原始数据预览

## 用户可见需求

- 原话「左侧功能页过多需要进行合并以及修改 现在又数据为什么看不到原始数据是什么样子以前都能看到数据的情况进行适配以及修改以前有很多图标现在都没有」。用户两次补充「继续完成」。
- 摘要：继续迭代原 8767 多功能看板，压缩左侧入口，恢复原件内容查看、图标及图表，让克隆者能沿相同入口下载和核验样例。

## 实现与范围

- 基线 `3f76cfd`，实现 `748f1ed`。侧栏首页显示数据总览和三个可展开的功能组。原功能入口提供 11 个有效链接，原路由和旧哈希仍可跳转，侧栏与图表使用仓库原有图标风格。
- 文件页顶部直接打开已落盘样例，同时保留文件类型、来源和关键字筛选。PMC 使用既有字段许可。CGSpace 与 GOV.UK 沿用 `151378e` 的两件公开原件审核证据，要求冻结路径、来源、字节、mtime 与 SHA-256；预览时重新验内容。GOV.UK 文件是空白表单，表格视图展示 19 个字段，无数据行，CSV 源文本额外保留标题和空行。未开放内容的文件显示登记信息，支持的图片仍可查看像素尺寸和宽高比。 [PMC 官方入口](https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/) · [CGSpace 原样例入口](https://cgspace.cgiar.org/server/api/core/bitstreams/cdbb572c-3d4a-4705-b8e2-47bb857c7dc9/content) · [GOV.UK 表单](https://assets.publishing.service.gov.uk/media/5a7f3c9fe5274a2e87db4a12/Transparency_Initiative.csv)
- 本机库存图表按真实文件计算。新增图片格式、预览覆盖、按来源统计预览和各类型容量，支持放大、统计表、PNG、CSV。加工图表沿用现有快照接口，现场 `/api/summary` 返回 503，需要挂载通过核验的加工快照。全量原件恢复缺口仍按现有冻结库存记录闭环。

## 验证

- 使用 `bash scripts/start_frontend_anaconda.sh --foreground --no-open` 启动同一项目的 8767 服务。Chrome 确认桌面 1280 和窄屏 390 导航、三个样例、图片像素元数据、图表统计及 PNG/CSV 导出。本机实测 164,448 件、98,331,568,582 字节、5,202 件可预览、45 张图片（39 PNG、6 JPG）、8 张库存图。
- 从干净 Git 克隆的零库存，在浏览器点击三个下载样例，实际取得并核验三件，共 5,482 字节，JSON 字段、原始文本和 CSV 表格均可打开。三类实物库存产生 7 张图表，CSV/PNG 导出通过。该验证使用的临时服务已停止。
- 在 Git 克隆执行 `PYTHONPATH=src:<本轮隔离依赖目录> /opt/anaconda3/envs/raed-agritrust-migration/bin/python -S -m unittest discover -s tests -v`，1,135 项中 1,117 通过、18 跳过。Shell、JavaScript 语法及 `git diff --cached --check` 通过。实现提交前后对比 `git status --porcelain=v1 -z`，用户既有改动列表逐字节一致。
- 浏览器截图、只含计数的验证 JSON、日志和临时脚本均位于 `data/interim/dashboard-browse-20261211/`，留在本机。使用入口见 [快速上手](../guides/quickstart-data-download.zh-CN.md)。本记录仅包含此轮可见请求和执行证据。
