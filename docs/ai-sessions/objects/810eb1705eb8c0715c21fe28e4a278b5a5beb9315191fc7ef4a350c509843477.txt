# 申请书全量检查与润色提示词

日期：2026-10-27，Asia/Shanghai。基线提交：`9b95658241050f299d59c1990ed5f23df0ef6aef`。

## 用户原话与本轮范围

> /Users/wangchunbo/Code/RAED-AgriTrust-SLM/docs 现在这个里面存在农业知识库的项目已经写好的申请书 现在请对已经写完的申请书保留一份备份然后进行全量的检查优化润色。给出完成上述任务的提示词

AI 摘要：用户请求用于执行申请书备份、全量检查、优化和润色的提示词。本轮交付提示词，不执行申请书的备份、转换、全文审查或修改。记录仅涵盖本轮可见请求、决定和实际工具结果，未取得客户端完整历史导出，不包含隐式思维链。

## 读取依据与主要决定

- 已完整读取 `.claude/CLAUDE.md`，并阅读需求台账、会话协议、README、技术架构、数据整改提示词及最近相关会话。确认课题仍为检索增强证据蒸馏与农业可信咨询小模型研究，不能降格为资料库建设。
- 本地目录发现 `docs/申请书.doc`、`docs/application/申请书.doc`、其他 DOC/DOCX 版本与 2026 申报指南。只做文件类型、目录和哈希核对，本轮没有完整读取或审查申请书正文，也没有核实哪个版本是用户最终稿。
- 根 docs 原稿为旧版 OLE Word DOC，11,471,872 字节，SHA-256 `9331460871d8835b0d9bc972c3d9f90ff33fd0b38b3a2779f10896a66397c7cb`；application 同名稿 10,678,784 字节，SHA-256 `56e690185c3d9fb13b419d8bf4332c1935ddf2ae1e7a1e588b186cedd7128420`。二者字节不同，提示词要求先核对版本，不将其当作重复文件。
- 2026-10-20 相关会话说明用户希望前期准备作正向陈述。提示词保留该语气，同时区分准备、计划和验收；本轮未将新工程计数替换进申请书。
- 最新已提交稳定检查点为 19 批、823,616 条工程片段；参考 `docs/research/global-document-extension-20261027-01/progress.md` 与 validation。该报告不证明正式百万知识、独立检索指标、学生模型或48GB验收；提示词不写死运行数量，要求执行时重新选取有证据的稳定版本。
- 指标按 `docs/requirements.md`，R7 歧义按 `docs/adr/0001-scope-and-metrics.md`；补齐论文、专利、管理要求。首次探查的 `0001-hallucination-metric.md` 不存在，经文件盘点找到并读取正确 ADR，未创建替代规则。
- 不调用外部搜索、生成服务、文档上传或转换；本轮仅编辑 Markdown，不需要文档排版技能，也未声称完成视觉核验。

## 交付及实际验证

交付：`prompts/APPLICATION_REVIEW_AND_POLISH.zh-CN.md`，共九个执行章节，覆盖主稿选择、逐字节备份和哈希、完整修改、事实依据、课题指标、研究论证、引用和语言、逐页核验、交付及会话留存。要求实际编辑的完整申请材料、备份和可能含个人信息的报告留本地受控 outputs，不进入 Git 会话对象。

提示词 12,367 字节，SHA-256 `2d5423382f9d77608ddf1924225ed7db1fafc9695cab56f22593f36a93346c33`。

本轮实际检查：

1. `git status --short`、`git diff --cached --name-only`、`git log -5 --oneline`、`git remote -v`、`git rev-parse HEAD`：检查现有修改、空暂存区、基线和配置的 SSH 远端。已有两项跟踪清单修改以及数据/申请材料等未跟踪内容，未触碰。
2. `cat`/`rg --files`/`rg -n`/`sed -n`：读取上述规范、参考会话和证据 CLI 接口，盘点材料；`file docs/申请书.doc` 识别格式。未将文件内部作者或个人信息复制到报告。
3. Python 标准库检查10个本地引用存在、九节流程及主要指标/交付要求覆盖；有限凭证模式未检出，人工确认提示词与本记录不包含申请书正文和个人资料。关键词检查仅证明提示词要求覆盖，不等于申请书质量验收。
4. 使用 SHA-256 在读取前后复核两个 DOC，原文件字节未改变。未创建申请书备份，未转换 DOC，未生成润色稿。
5. `PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m raed_agritrust.cli verify-all --root .`：归档前成功验证75个 session manifest、642个归档对象。
6. `git diff --check` 通过。根目录未新增文件；既有被忽略的 `.DS_Store` 和 `.env` 保留。没有代码更改，不运行训练、评测或无关代码回归。

## 归档与后续

本轮使用以下命令冻结提示词和脱敏记录；归档后的证据核验、暂存检查、提交与推送实际结果写入本地 `outputs/application-review-prompt-20261027-01/delivery-receipt.json`，该回执在命令执行后生成，未执行项不会记为成功：

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m raed_agritrust.cli record --root . --session 2026-10-27-application-review-prompt --file prompts/APPLICATION_REVIEW_AND_POLISH.zh-CN.md --file docs/ai-sessions/2026-10-27-application-review-prompt.md
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m raed_agritrust.cli verify-all --root .
```

仅将本轮提示词、脱敏记录与其不可变对象纳入私有 Git 留存；不暂存申请材料、数据队列文件或用户原有修改。下一步是由能够访问本仓库的助手实际执行提示词，完成版本确认、备份和全文优化。本轮不能据此声称申请书已审查完成或可直接申报。
