# 前期数据准备情况配图

用户要求仿照第一张图片生成一张准确、生动描述目前数据情况的图片。结合本轮申请书上下文，从本地原 DOC 的只读转换件中定位首个嵌入图片，其图注为“图1 2025年新疆农业生产规模及喀什林果产业基础”。参考其白底、蓝绿金配色、宋体和三联统计图布局，绘制新的前期准备数据图。原参考图只留本地，不提交 Git。

依据上一轮核实的处理快照，左图展示输入记录 1,106,393 与规范记录 1,103,392，零基线线性坐标；中图展示候选片段 271,094，其中本地试验索引 254,241，其余 16,853，比例 93.8%；右图分别展示普通问答 179,078、附原文证据位置的规则抽取问答 1,249、候选评测题 500、数值扰动诊断样例 120。不同单位不相加，索引比例不称检索命中率或质量合格率。保持前期准备用途，没有生成验收成绩。

这是带精确数字的研究统计配图，使用本地确定性 Pillow 绘图与系统字体，未调用生成式图片服务或外部 API。捆绑运行时缺少 matplotlib，使用已捆绑 Pillow，不安装依赖。读取 imagegen 技能后，按其代码可绘制图表的排除范围判断无需应用该技能。参考图提取件位于 `data/interim/data-status-image-20261020-01/_reference-first-figure.png`。

交付图片 `outputs/data-status-image-20261020-01/课题前期数据准备情况.png`，4500×1950 像素、300 DPI。绘图脚本 `scripts/plot_application_data_preparation.py`，事实快照 `docs/research/2026-10-20-data-preparation-figure.json`。使用捆绑 Python 运行脚本成功，并检查最终图片的全部文字、数值、比例与版式；调整坐标单位使柱顶精确值与轴单位一致，统一三个分图标题基线。未修改申请书。

复现命令：`/Users/wangchunbo/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 scripts/plot_application_data_preparation.py --facts docs/research/2026-10-20-data-preparation-figure.json --output outputs/data-status-image-20261020-01/课题前期数据准备情况.png`。字体支持通过命令行参数替换。此为低风险图像输出，不添加镜像实现的单元测试；实际绘图及视觉核验作为验证。

本轮只归档可分享的脚本、计数快照与会话记录，不包含原始申请书和参考图片。使用项目 CLI record 冻结记录及绘图依据，随后 verify-all 并正常提交、SSH 推送。记录为本轮可见请求及执行摘要，不是客户端完整历史导出。
