# 2026-12-11 原多功能数据看板原位优化

## 用户可见请求

用户先说「全部重做 是对原来的多功能的优化新做的全都没用全部重做」，随后明确「仔细查看原来**8767** 端口的服务本来就有很多功能我要对整个已经做好的优化不是重新做 要求用户clone仓库后能够下载数据查看各种指标数据 图片分析 原数据等等等」。这里保留了可见原话与执行摘要，未导出完整客户端历史。

## 原版定位和修改

开始时原分支 `codex/raw-dashboard-recovery` 位于 `7acdfd7`。在现有 8767 服务中的 `/research` 观察原首页、侧栏、图表与下载页，并逐个核对原始目录、资料、加工和评审路由。受控基线截图位于 `data/interim/legacy-dashboard-optimization-20261211/_before-*`。原版入口来自 `c9fbc9f`。基线可见问题是加工快照缺失时图表区不提供原件指标，下载和原文件入口分散，手机头部控件拥挤。

在同一仓库分支恢复原版产品文件，移出上一轮单独的答辩界面与对齐流程，提交历史和不可变会话对象照旧保存。保留 11 个原侧栏入口、原 `/research`、`/raw`、`/download`、`/defense` 及研究页面路由。只在原模块内增加落盘指标、图表、下载快捷样例和来源搜索、图片文件元数据与响应式修正。保留加工快照已有的全部图表构建逻辑与许可限制。接收任务刷新信号后原总览读取新库存，跨来源浏览仍打开同一原件目录。处理数据库、原件和未提交路径及状态不变。功能提交为 `cd246fbef94e3793a219a990804018f02b01343c`。

## 实测

- 从 `cd246fb` 干净 Git 克隆，确认没有原始库存。使用 Python 3.13.9 和 Chrome，通过原侧栏「数据下载」从 3 个真实源获取 3 个冻结样本，共 5,482 字节。核对库存三件均已核验，PMC 公开字段可预览。 [PMC 官方入口](https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/) · [CGSpace](https://cgspace.cgiar.org/server/api) · [GOV.UK 发布入口](https://www.gov.uk/environment/food-and-farming)
- 原「图表总览」在无加工快照时展示 4 张实物图表。Chrome 打开数据表并保存 CSV 与 PNG。测试原导航、14 条主要路由、手机 390、平板 768、笔记本 1280、投屏 1920 的常用页无整页横向溢出、Escape 关闭窄屏侧栏。临时自动化测试进程执行后退出。
- 原项目目录通过 `bash scripts/start_frontend_anaconda.sh --foreground --no-open` 运行在默认 8767。真实浏览器复查原首页、11 个侧栏入口和生效的原件图表。原服务读取 164,448 个纳入浏览口径的文件，5,200 项可预览，归类为图片的文件 45 个。抽查三个既有评测侧 PNG 的尺寸可读取，原图依现有许可保持不可预览。看板页面已在浏览器打开。
- 在真实 Git 克隆执行 `PYTHONPATH=src:/private/tmp/mwp-072 /opt/anaconda3/envs/raed-agritrust-migration/bin/python -S -m unittest discover -s tests -v`，1,134 项中 1,116 通过、18 跳过。尝试纯归档检出时，13 项 Git 忽略规则因缺仓库上下文失败，已在上述 Git 克隆复验通过。Shell 和 JavaScript 语法、提交差异检查通过。
- 本机证据位于 `data/interim/legacy-dashboard-optimization-20261211/`，最终干净克隆记录为 `_committed/_clean-browser.json`，原站实测为 `_original-live.json`，含截图及规模口径。操作者文档见 [快速上手](../guides/quickstart-data-download.zh-CN.md)。

干净检出的原始库存图表随真实下载结果出现。规范化、加工、评测与正式指标仍需权限相符的加工发布。历史原版库存全量恢复的覆盖和缺口沿用 [恢复记录](../data/raw-source-recovery-20261211.zh-CN.md)；本轮下载三个原件的成功不会推广到全部历史资产。
