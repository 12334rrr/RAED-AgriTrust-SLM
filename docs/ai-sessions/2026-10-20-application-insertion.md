# 申请书工作基础补充

## 可见请求与决定

用户本轮选定原始 DOC 申请书，要求将现有资料和数据作为课题前期准备写入申请书。沿用上一轮已经整理的准备情况正文，填入“三、研究基础与工作条件／（一）工作基础”原空白段落。记录范围为本轮可见选择、执行与核验，不是客户端完整历史导出。

内容按农业资料与数据积累、语料整理与检索准备、问答与安全评测样例、处理工具与实验管理四方面组织，说明已有工作的支撑作用。采用已有运行记录中的约数，保留“候选”“试验”“规则抽取样例”等准确类别；没有新增训练完成、专家确认、验收达标或个人成果的声明。内容依据和正文见上一轮 `docs/research/2026-10-20-application-research-foundation.md`。

## 实现与文件

- 原文件 `docs/application/申请书.doc` 保留，SHA-256 为 `56e690185c3d9fb13b419d8bf4332c1935ddf2ae1e7a1e588b186cedd7128420`。
- 使用 documents 技能及桌面捆绑 LibreOffice，将旧 DOC 转为可编辑 DOCX；转换件保存在 `data/interim/application-insert-20261020-01/`。
- 只替换目标栏的一处空白段落，插入十段正文。随后对相邻“（二）工作条件”标题设置与下段同页，防止标题孤立在页底。
- 更新版：`outputs/application-insert-20261020-01/申请书_已补充前期研究基础.docx`。SHA-256 为 `a26a756815f374b5046370995b0d1ccb6f836187d8a218d4259d4118d9c9bfea`。
- 原始申请材料、转换件、完整更新版、渲染图和 PDF 均留本地，本轮 Git 只提交本记录及其不可变归档对象。

## 验证

1. ZIP 包级比较：相对转换基线仅 `word/document.xml` 改变；其余包部件逐字节一致，八个媒体文件、四处分节及表格均保留。
2. 正文节点比较：除目标插入位置及相邻标题的分页属性，所有原正文节点规范化 XML 一致；插入的十段正文各出现一次。原 DOC 哈希未变。
3. 使用捆绑 Python 调用 documents 的 `render_docx.py --emit_pdf`，任务字体配置使用系统中文字体。基线渲染 33 页，更新版 35 页，前 29 页图像哈希一致。完整 35 页均完成视觉检查；最终第一至十八页通过图像哈希确认与此前已逐页检查的版本一致，其余页检查最终渲染。新增内容中文、段落与分页正常。原模板末尾签章表格的跨页结构保留。
4. 本地验证回执为 `outputs/application-insert-20261020-01/final-checks.json` 和 `DELIVERED.json`。一次结构核对脚本因只复制单侧节点而产生命名空间比较差异；修正为双侧规范化后通过，不涉及文档修改。
5. 文档专用变更，无代码修改，不重复运行模型或代码测试。归档命令使用项目环境 `PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m raed_agritrust.cli record --root . --session 2026-10-20-application-insertion --file docs/ai-sessions/2026-10-20-application-insertion.md`；随后执行 `verify-all --root .`，审查暂存路径并正常提交、SSH 推送。实际归档与推送结果记录在本地产物回执中。

本轮未修改申请者履历、资源条件、签章等原有待填栏目，后续可由申请人按真实情况补齐。
