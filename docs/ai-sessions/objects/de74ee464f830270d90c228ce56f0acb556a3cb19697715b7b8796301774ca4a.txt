# 申请书恢复原图 空白经费及补充图重绘

日期：2026-10-27，Asia/Shanghai。运行编号：`application-review-20261027-03`。基线：`c39c6f74b18e117a39ca70192ab992267d62e613`。

## 可见需求与澄清

用户原话：

> 我原来的图片请不要删除只修改文字部分 经费部分也不要填写 新增的图片全部删除按照我使用的风格重新画

AI提出的范围澄清：是保留全部原图，将上一版新增或替换的图按原风格重画为补充，还是只保留原图、不再增加图片。

用户确认原话：

> 保留全部原图，重画上轮新增或替换的图作为补充

AI摘要：保留正文全部原图及其图内文字；经费申请表保持空白；撤下上一版7幅替换图，依据原图风格重新绘制7幅补充图，独立置于附录；正文继续文字优化。未取得客户端完整历史正式导出，本记录仅包含本轮可见请求、澄清、决定及实际验证，不含隐式思维链、申请书原文、个人信息或完整差异。

## 依据与保留范围

- 读取AGENTS、共享政策、需求台账、会话留存协议、上一轮执行记录及本地documents技能，重新定位工作区捆绑依赖。既有主题和指标边界不变，R7歧义不擅改，不将工程候选或索引写成正式验收结果。
- 检查Git状态，保留原有数据清单修改、未跟踪申请材料和正在变化的数据任务，不启动新采集、训练、付费生成或对外申报。
- 在编辑前冻结19个输入文件，共42542082字节，包含原始依赖、上一版6个交付和交付清单；源文件及新备份逐字节和SHA-256校验一致。原件、上一版备份和上一版交付均保持不变。
- 从前轮冻结的原始DOC转换基线提取9幅原PNG，逐一视觉读取其统计图、分栏、图标、虚线框、流程箭头和甘特图样式。原图仍为本地受控材料，不上传至第三方服务。

## 实际修改与设计决定

1. 逐字节恢复原稿9幅图片部件，每幅在正文实际引用一次，图内文字与像素不改。只调整文档内显示比例及分页，完整显示原图，不重新压缩PNG。
2. 清除上一版经费表的分项金额及测算说明，26个相关单元格全部空白。原稿基本信息本来已有4万元总额，与指南一致，保留既有值；不提供分项预算建议。
3. 本版DOCX不含上一版7幅替换图；旧文件作为前版证据保留。按用户确认独立绘制7幅补充图A1—A7，对应原图1、3、4、5、6、7、9，置于附录，避免覆盖正文原图。
4. 补充图沿用原图的深蓝标题、浅色渐变分栏、蓝绿橙青配色、线条图标、虚线框、黑线安全核验分栏、六色甘特条及蓝色三层链路。使用原生SVG及本地sharp绘制，交付PNG和可编辑SVG。
5. 继续保留前轮文字优化，修正图题及对应引用，在正文说明原图可选公式、具体用药示例、原计划阶段和工程材料的适用范围。原图内部分统计和登记断言保留原样，不能因图片保留而宣布事实核验已通过。
6. 工作条件文字精简，保留已有工具的正向支撑及拟落实资源的事实边界；风险表移除强制分页，跨页重复表头，行完整显示。保留4处分节、横向成员页、正式表格和签章区域。

## 实际命令及验证

工作目录：`data/interim/application-review-20261027-03/`。本地交付及备份：`outputs/application-review/application-review-20261027-03/`。未将临时脚本或原始材料写到根目录。

实际运行的主要入口：

```bash
/Users/wangchunbo/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node data/interim/application-review-20261027-03/_draw_supplement.cjs
/Users/wangchunbo/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 data/interim/application-review-20261027-03/_revise.py
FONTCONFIG_FILE=/Users/wangchunbo/Code/RAED-AgriTrust-SLM/data/interim/application-review-20261027-03/_fonts.conf /Users/wangchunbo/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 /Users/wangchunbo/.codex/plugins/cache/openai-primary-runtime/documents/26.1025.11240/skills/documents/render_docx.py outputs/application-review/application-review-20261027-03/deliverables/申请书_优化润色稿_保留原图版.docx --output_dir data/interim/application-review-20261027-03/_render-v4 --emit_pdf
/Users/wangchunbo/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 data/interim/application-review-20261027-03/_validate.py
/Users/wangchunbo/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 data/interim/application-review-20261027-03/_deliver.py
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m raed_agritrust.cli verify-all --root .
```

- 最终渲染为36页，9幅原图加7幅补充图，6张表、4处分节、12条参考文献。
- 原始9个PNG与转换基线的SHA-256完全一致，每幅被引用一次；旧版替换图在本版包内为0；7幅补充PNG与交付资源一致。经费金额和说明26格为空，未开展预算合计或审批核验。
- DOCX ZIP/XML及属性顺序通过；263段不少于5字符的正文和表格文字在PDF回读中遗漏0，页面之外字符0；16幅图与图题全部同页。
- 36页逐页视觉检查完成；最终未变化页通过PNG哈希复用已逐页打开的结果，其余全部打开检查。最终以 `_render-v4` 为准；未发现裁切、重叠、乱码或孤立图题。未在Microsoft Word/WPS重新排版测试。
- 7幅图打包为7个SVG、7个PNG及使用说明，ZIP 15个条目完整性检查通过。完整稿、差异、备份、图片及源码均仅保存在本地。
- 19份源文件和备份完成后哈希仍一致，上一版交付未变。归档前证据核验实际通过77个session manifest、646个归档对象。
- `git diff --check`通过，暂存区开始为空；提交前仅选择本轮脱敏记录、路径/哈希清单及其不可变对象。既有被忽略工具状态按项目例外保留。无项目代码变化，不运行无关回归、采集或模型任务。

本轮没有新增联网检索。公开资料及12条引用沿用前轮已经核对的来源，精确URL和核对范围在 `docs/ai-sessions/2026-10-27-application-review-execution.md` 及本地审查说明中；没有上传私有文稿进行图像生成、转换或排版。

## 交付与待确认

交付7个文件：保留原图版DOCX、对应PDF、7幅补充图PNG/SVG压缩包，以及审查说明、逐段修改对照、待确认事项和核验记录。精确路径、字节数和哈希见 `docs/research/application-review-20261027-03/delivery-manifest.json`。其中完整文件仅在该清单指向的本地outputs保存，不进入Git对象。

身份、成员、资源支持、正式指南、R7解释和签章仍需申请人确认。原图历史比较、示例登记断言、可选公式与个人贡献范围按本地待确认表处理，本轮不擅改原图；经费表保持空白，申请人后续自行核定填写。本版不宣称已具备全部正式提交条件。

本记录冻结后执行以下新manifest归档与核验；后续暂存检查、提交及SSH推送的真实结果在本地 `outputs/application-review/application-review-20261027-03/delivery-receipt.json` 记录，未完成项目不记为成功：

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m raed_agritrust.cli record --root . --session 2026-10-27-application-original-figures --file docs/ai-sessions/2026-10-27-application-original-figures.md --file docs/research/application-review-20261027-03/delivery-manifest.json
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m raed_agritrust.cli verify-all --root .
```
