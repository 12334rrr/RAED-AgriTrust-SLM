# 2026-10-27 申请书浅色配图、文献与全文复核

## 可见请求与范围

用户原话摘录（已脱敏，省略本机身份路径）：“新增的图片将一些同一层级的矩形使用一些淡的颜色浅的颜色增加舒适度 整体模样不要动”“目前的参考文献格式有很大的问题进行优化”“对正文的每一个文字进行检查润色优化”。

AI摘要：用户已手工调整上一轮文档；继续以该实际文件为主稿，保持全部原图与新增图布局，仅优化配色；结合原课题、当前稳定数据审计和用户指定的本地前期项目材料逐段审读正文，修复参考文献。继承约束：预算留空、无附录、正文上标、遵循本地标准模板。此记录只覆盖本轮可见请求与执行摘要，不是客户端完整历史导出；未保存隐式推理或第三方私有材料原文。

## 基线与决策

- Git基线：c987874eabd50ac1b3534ce59d211bac6e9b5059；分支main；既有数据任务修改和未跟踪文件均保留。
- 规则：完整读取项目协作规则；核对requirements、architecture、README、会话协议、最新稳定审计和整改入口；本轮不启动数据获取或模型任务。使用documents文档技能和本地bundled运行时，不使用在线转换。
- 主稿为上轮交付目录里用户手工保存的DOCX，哈希2df3d9c52ef2e10fe56910f77fe6d3e52badf64763539f71697a3f12fb43c6ee，与上轮归档字节不同；不退回旧版。文本规范化比较无正文字符差异，保留用户文件内版式。
- 新建application-review-20261027-05，24项本地备份全部校验；原稿及旧版不覆盖。完整文件只在忽略目录outputs中交付。
- 54段正文与12条文献修改，保留有价值的未改段落。307非空段落全量审读；明确工程片段、合格知识、候选问答、蒸馏和独立评测的区别。
- 稳定审计仍为2026-10-27 11:44（Asia/Shanghai）的19批823616工程检索片段，未把运行中扩展当正式结果；未声称学生训练、48GB实测或课题验收完成。
- 前期项目仅提炼文档页码追溯、向量检索、接口与测试组织的可迁移经验；未移用其性能承诺、身份或成果权属。私有材料没有进入Git或公共检索请求。
- 9张原图字节一致，7张新增图62处矩形改淡色，6个甘特图标签改深色；图内文字内容、几何和箭头不变。
- 参考文献12条重排，正文13处原生上标；修复出版信息、卷页、版本日期、悬挂缩进及日期断行。
- 发现并修复甘特图浅底白字对比不足，以及末尾签章单元格跨页。签章原文和表格几何不变，仅增加禁止跨页和标题跟随。

## 执行命令与工具

以下为实际执行的主要命令；PY/NODE指Codex workspace dependencies返回的bundled python3/node，非系统全局运行时。所有一次性脚本位于data/interim/application-review-20261027-05，完整命令和本地抽取材料不进入共享快照。

```sh
git status --short
# 初始本地读取/抽取/备份与比较
"$PY" data/interim/application-review-20261027-05/_freeze.py
# 按保留对象方式编辑文档和SVG
"$PY" data/interim/application-review-20261027-05/_color_figures.py
"$NODE" data/interim/application-review-20261027-05/_render_figures.cjs
"$PY" data/interim/application-review-20261027-05/_edit.py
# 逐轮修复后重渲染；最终输出目录为_render-v3
FONTCONFIG_FILE=data/interim/application-review-20261027-04/_fonts.conf "$PY" <documents-skill>/render_docx.py outputs/application-review/application-review-20261027-05/deliverables/申请书_优化润色稿_浅色图文献规范版.docx --output_dir data/interim/application-review-20261027-05/_render-v3 --emit_pdf
"$PY" data/interim/application-review-20261027-05/_validate.py
"$PY" data/interim/application-review-20261027-05/_package.py
```

同时使用rg、zipfile/lxml、pypdf/pdfplumber和本地view_image；通过公开题名/DOI/官方URL进行文献核对。NeurIPS BibTeX和农业农村部公报由curl下载至本轮临时目录。所有最终页均覆盖视觉核验：v2的30页全部查看；v3仅24、29、30页像素变化并重查，其余27页PNG哈希相同。

## 验证结果

- DOCX ZIP完整，460段，307非空；250段规范化长度≥5的文本全部在PDF双抽取器之一中回读，短标签及图内文字人工核验。仅pdfplumber时35个表格段落因列间穿插误报，加入pypdf交叉核对后无缺失，未删文解决。
- 4节、6表、16图及图片定位尺寸保留；除最后签章表增加cantSplit外，表格几何/单元格属性不变。预算整表XML相同，26格留空。
- 9原图媒体哈希完全一致；7新增图仅色彩属性变化；16图题与图同页。
- 12条参考文献、13处正文上标、首次引用顺序1–12；文后编号为普通基线文字。
- 最终30页，无正文丢失或页面越界字符，前两页无页码，随后1–28连续。
- 文档主稿SHA和24项备份源/副本一致。7项交付文件及SHA见delivery-manifest。
- 无代码功能改动，未执行不相关ML训练、数据整改或应用运行测试；执行的是文档结构、哈希、文本、视觉和证据归档检查。

## 公开来源

书目核验采用政策原始公开页面、官方统计、NeurIPS、arXiv和Frontiers出版页。URL仅为公开来源，不含私有内容：
- https://www.miit.gov.cn/xwfb/szyw/art/2026/art_0a88f403f18248909759917cef069a7b.html
- https://www.mee.gov.cn/zcwj/gwywj/202508/t20250827_1126207.shtml
- https://app.www.gov.cn/govdata/gov/202410/27/521072/article.html
- https://www.xinjiang.gov.cn/xinjiang/tjgb/202607/2bb53ad182344d03a31714993ecd71af.shtml
- https://www.stats.gov.cn/sj/zxfb/202512/t20251226_1962156.html
- https://lcj.xinjiang.gov.cn/lcj/lcdt/202606/09f38da8206244e48c265cf5967b4fbf.shtml
- https://arxiv.org/abs/2404.16130v2
- https://arxiv.org/abs/2403.10131v2
- https://fgs.moa.gov.cn/flfg/202508/t20250801_6476248.htm
- https://proceedings.neurips.cc/paper_files/paper/2020/file/6b493230205f780e1bc26945df7481e5-Bibtex.bib
- https://proceedings.neurips.cc/paper_files/paper/2023/file/1feb87871436031bdc0f2beaa62a049b-Bibtex-Conference.bib
- https://www.frontiersin.org/journals/plant-science/articles/10.3389/fpls.2025.1696872/full
- https://www.moa.gov.cn/nybgb/2025/202508/202508/P020250818362926551613.pdf

政策网页发布日期与签发日期区分；Crop GraphRAG出版页为2026年而DOI含2025，按出版页著录；农药规章页面读取超时两次后，以官方公报复核，不声称网页全文已打开。学术核对范围是书目信息及相关方法表述，不等于所有论文全文逐页审读。

## 交付、边界及续接

本地目录：outputs/application-review/application-review-20261027-05/。含原件备份、清单、完整DOCX/PDF、4份审查/对照/核验/待确认报告及7图SVG/PNG包。公开可分享结论仅本记录与docs/research/application-review-20261027-05/delivery-manifest.json；申请全文、原图、私有前期项目材料及个人信息不进Git。

正文和版式优化完成，但不标为可直接提交：R7口径、原图特定事实、申请人身份贡献和授权仍待本人核定；预算和签章按要求留空。本地模板未获发布方最终认证；未进行Word/WPS原生重新排版，不能保证所有接收端分页一致。

本记录冻结前创建新不可变session manifest并执行verify-all；提交仅限本轮两份脱敏文件及其自动生成的manifest/对象，使用配置的私有SSH远端，不触碰其他工作。最终提交、推送和verify-all结果由执行回执及最终回复报告；提交前状态在本文件中不冒充已成功推送。
