# 申请书附录融合 标准模板与上标引用

日期：2026-10-27，Asia/Shanghai。运行：`application-review-20261027-04`。基线提交：`b09350df88b44acfa1bd3de2abcb731e0d35c82b`。

## 用户可见请求及范围

用户原话：

> 将附录的所有的都删除掉融合进入正文 此外要求所有的格式都和下载的标准模版一致。此外所有的参考引用放到右上角肩膀头 一定要保证所有的格式和官方的格式一致

用户后续原话：

> 继续完成

继续遵守此前用户确认原话：

> 保留全部原图，重画上轮新增或替换的图作为补充

AI摘要：取消附录章节，将七组图文移入对应正文、改连续图号并更新引用；以下载空白标准模板作为格式依据；正文数字文献引用改上标。九幅原稿图片逐字节保留，经费表26个金额及说明格继续空白。原件、上一版和备份不覆盖。本记录只保留可见请求、决定和实际验证摘要；未取得客户端完整历史正式导出，不包含隐式思维链、申请正文、个人信息或私有图片。

## 依据与工作边界

读取并遵守AGENTS、共享政策、需求和会话留存协议及前轮记录；此前项目主题、数据事实边界、ADR和公开文献核验结论继续有效。使用documents技能，读取模板蒸馏及复用流程。未启动数据获取、训练、外部教师调用、付费服务或对外申报。工作区依赖由load_workspace_dependencies解析，使用捆绑Python/Node、lxml、sharp和LibreOffice。

Git状态检查发现既有数据清单修改、未跟踪材料及其他数据任务，均保留。临时文件仅放 `data/interim/application-review-20261027-04/` 的下划线前缀文件/子目录；完整文件、备份和含私有内容报告均在忽略目录本地保存。

编辑前冻结12份输入，共30965031字节，包含原稿、下载空白模板、指南、需求及前轮交付依赖。逐项源件与备份SHA-256一致；完成后再次通过全部12项比对。清单位于 `outputs/application-review/application-review-20261027-04/backups/backup-manifest.json`。

## 实际修改和依据

1. 比较空白模板与填过的同名副本，以真正空白的下载DOC可靠转换件为排版源。原模板转换件含301个XML段落、4张正式表、4处分节、0图。先保留模板包、提取段落/文字/表格/节属性及包部件清单，并渲染全部9页核对。
2. 以模板完整包为工作副本，回填前轮优化文字；不是从空文档重新建表。保留模板styles、numbering、theme和既有关系，四处分节的纸张、边距、网格及页码起始定义逐项XML一致；四张正式表的表格几何、网格和行高一致。
3. 七组附录图文分别移入应用背景、总体架构、条件检索、证据蒸馏、安全评测、两年计划和工程方法迁移。删除附录栏目、A编号和编辑过程说明，16图连续编号；所有九幅原PNG字节不变，各在正文引用一次。七幅原生SVG只清除附录专用题名字样，风格延续此前用户确认的重绘方案，PNG与交付图包相同。
4. 正文13处数字文献引用使用Word原生superscript，文后12条普通编号不改变；加入防断行连接以避免肩注孤立在行首。不改论文和公开资料内容。
5. 经费表整张XML与空白模板完全相同，26个金额及测算说明格空白；原有基本信息4万元总额及指南约束保留，不代拟分配。科研目标仍为拟验收目标，不将候选/索引/计划写成达标事实，R7歧义保留待确认。
6. 字体使用模板宋体、黑体和仿宋_GB2312原名称，字号及行距数值继承对应角色；本机Word安装目录找到实际SimSun/SimHei/FangSong用于渲染，GB2312字体族映射FangSong。模板采用Normal加直接格式，风格审计的Heading提示属原模板实现，不套用另一套标题样式。
7. 对填入长正文后的排版作明确修复：清理未用占位空段，长课题名按词义悬挂续行；报告正文关闭网格吸附叠加并启用孤行控制，保留行距数值及节网格定义；标题/图片/图题关联；两个科学内容表复用模板边框。原生页码框仅4.55磅，无法完整显示两位数字，三个含PAGE的页脚框扩宽至24磅并保持居中/原字体/原字段；设置updateFields=true，不用LibreOffice另存回写DOCX。
8. 以上模板转换和内容流动修复详列于本地审查说明。格式依据是用户下载的本地空白模板，不等于取得发布方最终版本认证；未声称所有Word/WPS或字体组合下分页完全一致。

## 实际命令与核验

主要入口实际执行如下，所有脚本和取证中间结果均仅本地保存：

```bash
/Users/wangchunbo/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 data/interim/application-review-20261027-04/_build.py
/Users/wangchunbo/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node data/interim/application-review-20261027-04/_render_figures.cjs
/Users/wangchunbo/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 data/interim/application-review-20261027-04/_pagination.py
/Users/wangchunbo/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 data/interim/application-review-20261027-04/_final_patch.py
FONTCONFIG_FILE=/Users/wangchunbo/Code/RAED-AgriTrust-SLM/data/interim/application-review-20261027-04/_fonts.conf /Users/wangchunbo/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 /Users/wangchunbo/.codex/plugins/cache/openai-primary-runtime/documents/26.1025.11240/skills/documents/render_docx.py outputs/application-review/application-review-20261027-04/deliverables/申请书_优化润色稿_标准模板正文融合版.docx --output_dir data/interim/application-review-20261027-04/_render-v4 --emit_pdf
FONTCONFIG_FILE=/Users/wangchunbo/Code/RAED-AgriTrust-SLM/data/interim/application-review-20261027-04/_fonts.conf /Users/wangchunbo/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 /Users/wangchunbo/.codex/plugins/cache/openai-primary-runtime/documents/26.1025.11240/skills/documents/scripts/render_and_diff.py data/interim/application-review-20261027-04/_official-template.docx outputs/application-review/application-review-20261027-04/deliverables/申请书_优化润色稿_标准模板正文融合版.docx --outdir data/interim/application-review-20261027-04/_fidelity-v4
/Users/wangchunbo/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 data/interim/application-review-20261027-04/_validate.py
/Users/wangchunbo/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 /Users/wangchunbo/.codex/plugins/cache/openai-primary-runtime/documents/26.1025.11240/skills/documents/scripts/style_lint.py outputs/application-review/application-review-20261027-04/deliverables/申请书_优化润色稿_标准模板正文融合版.docx --json data/interim/application-review-20261027-04/_final-style-evidence.json
/Users/wangchunbo/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 data/interim/application-review-20261027-04/_deliver.py
PYTHONPATH=src /Users/wangchunbo/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m raed_agritrust.cli verify-all --root .
```

- 最终30页、6表、4处分节、16图、12条文献，附录/A图号/补充图标签残留0，13处正文引用全部上标。
- 250段不少于5字符的正文/表格文字在PDF回读遗漏0，页外字符0，16幅图与图题同页。pypdf对减号的字符顺序与几何顺序不同，用pdfplumber按位置回读并逐页视觉确认，不把解析器排序差异误认为文稿缺字。
- 所有30页PNG逐一打开检查通过；独立模板对照的b_render与最终PNG逐页字节相同。检查封面分行、长表续表、上标引用、九幅原图和七幅正文融合图、页脚1—28、参考文献及承诺签章。未发现乱码、裁切、重叠、孤立标题或图题。
- 经费表XML完全一致，26个相关格空白；9幅原图字节及引用次数通过；12个源输入及备份完成后哈希仍一致。ZIP图包15条目完整性通过。
- render_and_diff对空白9页模板和已填写30页显示预期内容差异；结构审计保留节几何和原生正式表结构。页脚框宽度、正文吸附和占位段清理为已记录的必要修复。
- 最初fontTools导入不可用，改用本机fc-scan/fc-match检查字体；没有安装新依赖。初版网格和两位页码缺陷经渲染发现并修复后重新渲染。未在Word/WPS实际重新分页，不能将本地渲染结论扩展为跨软件保证。
- 归档前证据检查实际通过78个session manifest、648个归档对象。Git diff检查通过，开始时暂存区为空；保持现有用户和数据任务修改，无代码变化，不运行无关工程回归。

## 本地交付及待确认

交付7份完整文件：DOCX、对应PDF、7幅正文融合图PNG/SVG包、审查与修改说明、逐段修改对照、待确认事项和核验记录。精确路径/字节数/哈希见 `docs/research/application-review-20261027-04/delivery-manifest.json`。完整正文、备份、图包和报告只保存在该清单指向的本地受控outputs，不进入Git对象。本轮无新增联网检索、线上转换或私有材料外传。

身份/履历、资源落实、R7解释、原图部分事实与工程贡献、正式受理版本及签章仍需申请人核定；经费表后续由本人或财务填写。本版是已完成的修改稿，不标为所有事实和审批均满足的最终提交稿。

本记录冻结后创建新的不可变session manifest并再次核验；仅将本轮脱敏记录、路径/哈希清单及其不可变对象提交推送到配置的私有SSH远端。提交和推送真实结果写入本地 `outputs/application-review/application-review-20261027-04/delivery-receipt.json`，不把未执行动作记为成功：

```bash
PYTHONPATH=src /Users/wangchunbo/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m raed_agritrust.cli record --root . --session 2026-10-27-application-template-integration --file docs/ai-sessions/2026-10-27-application-template-integration.md --file docs/research/application-review-20261027-04/delivery-manifest.json
PYTHONPATH=src /Users/wangchunbo/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m raed_agritrust.cli verify-all --root .
```
