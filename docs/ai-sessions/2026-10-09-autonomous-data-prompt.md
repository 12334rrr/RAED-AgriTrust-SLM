# Claude Code 全自动数据清洗与交付提示词记录

## 可见请求与本轮范围

用户原话：「给出一个详细的提示词 让vscode的Claude code的插件不需要人工接入 将现在的数据进行清洗 优化 不用人工接入 完全运行结束的时候数据直接使用」。

AI 摘要：用户明确选择不新增人工数据审核的处理路线，需要可交给 VS Code Claude Code 执行的完整任务提示词，目标是实际全量运行并交付可直接消费的数据。

本轮完成提示词、启动入口、文档链接、核验与存储；没有执行新自动流水线或放行数据。记录可见请求、简要决策和验证，不保存隐式思维链或声称完整历史导出。日期2026-10-09（Asia/Shanghai），基线 HEAD 为 `9a6f26b1503336bb10e4a1ac50c3c62c653d4a36`。

## 交付与工作方式

新增 `prompts/AUTONOMOUS_DATA_CLEANING_AND_RELEASE.zh-CN.md`：359行、24个编号章节、33,525字节。覆盖明确授权边界、Claude Code工具权限、已知数据起点、增量自动协议、许可/来源/质量/证据、去重拆分、农药保守处理、无模型基础QA与可选教师、三关/自动评测、真实非空导出、消费/索引/看板、全量恢复、阳性与阴性验证、配置和发布条件。

新增 `prompts/AUTONOMOUS_DATA_CLEANING_AND_RELEASE.START.zh-CN.txt`，可以直接粘贴到插件，要求读取主文件并执行到结束。README新增全自动入口，两个旧整改/资格提示词开头新增当前用户自动路线说明，避免后续执行者仍把专家待审路径当默认前置关卡。

关键决策：

1. 用户已经明确选择自动路线；未来执行者应创建新的自动资格/证据/消费版本，不再要求用户逐条审查、补专家名单、逐来源确认或批准普通处理。
2. 许可/事实/安全条件未证实的对象自动隔离，其他用途和材料继续。自动化不能变成来源授权推定、假签认、假专家状态或虚假达标。
3. 旧v1语义/快照不覆盖；自动/规则/公开金标/模型辅助/真实专家依据分别标识。新路径有真实低风险阳性出口，不能只测试全拒绝。
4. 当前stage_export只touch空文件的缺陷必须由执行者实际修复；准备记录不能当已生成QA；全量、非空、实际加载与查询是发布条件。
5. 教师/外发/费用/资源仍按已有授权和门禁，缺条件的支路自动skipped，本地规则/抽取基础路线继续。不把开发对话当批量教师外发通道。
6. ready表示声明用途下可消费；机器审核数据不冒称专家验证，自动测量与课题验收分开。现实中无符合条件对象时不得靠提示词伪造READY。

## 官方 Claude Code 查证

为核验 VS Code 插件权限与无人值守的边界，实际通过web工具查询并打开官方页面：

- https://claude.com/resources/articles/auto-mode
- https://code.claude.com/docs/en/permissions
- https://code.claude.com/docs/en/vs-code

采用官方说明：VS Code可在支持时使用Auto权限模式减少工具审批中断，工具仍受平台/管理员约束；提示词不能自行覆盖权限，反复被阻断的操作不能通过换壳绕过。搜索也返回了第三方文档镜像和论坛，未用它们作为技术依据。没有给出绕过权限的配置或改变本机插件设置。

网页请求只有通用产品问题与公开文档URL，没有上传项目材料、数据、会话或密钥。说明引用以中文概括为主，没有复制长篇官网内容。

## 实际核验

完整读取CLAUDE、AGENTS、课题要求与会话协议，咨询README、架构、最近会话、当前数据复核和现有资格代码。初始Git干净，无用户修改需要移动；没有临时文件写入根目录，没有读取.env内容。

实际执行 `python -m raed_agritrust.cli data-qualify --help`，确认当前v1只有已有阶段/参数，未把待实现的自动CLI写成现成命令。读取已完成manifest与最新审计元数据，确认5,337,025规范记录、1,487,662候选片段、214,734普通QA、800,461准备记录、500待处理问题、138来源、9,966空映射和240/229/359判定点；本轮没有重新扫描大正文或重新计量农业事实。

通过PowerShell here-string送入Anaconda Python执行文档静态检查，退出码0，结果保存 `docs/research/2026-10-09-autonomous-data-prompt-validation.json`：

- 24个连续编号执行章节和配对Markdown代码围栏。
- 1个待实现JSON配置示例可解析，人工审核关闭、未知隔离、空必需角色不能成功、禁止公开上传等字段正确。
- 46个相对文档链接与17个已有引用路径可解析。
- 基线manifest计数与最新审计关键字段一致，现有正式计数仍0。
- 启动文本引用准确绝对路径，主文件SHA-256为 `1276774a4ef46211ed4e2f20c7522b734ca46e134cd40658783ee910e616a624`。

实际 `git diff --check` 通过。没有为文档改动新增或重跑单元测试；没有声称新代码、自动协议、数据导出或模型训练已实现。请求在Codex右侧打开主提示词，open_in_codex返回queued，仅确认请求排队。

归档前实际执行（PowerShell，Python路径 `G:/Languages/Anaconda/Anaconda/python.exe`，PYTHONPATH=src）：

```powershell
python -m raed_agritrust.cli verify-all --root .
```

结果为 `Verified 29 session manifest(s), 179 archived artifact(s)`，退出码0。

归档前对18个明确文本文件执行 `_reviewable_bytes` 内容/凭证检查，实际通过。根目录项目工作文件符合白名单；既有.env经git check-ignore确认属于受忽略运行配置，按本地状态保留，没有读取值、移动或删除。检查本轮diff与路径，没有原始数据、密钥或模型产物进入提交范围。

## 结束前归档与交付

以新session ID `2026-10-09-autonomous-data-prompt`冻结本记录、主提示词、启动文本、入口改动、静态报告及必要复现依据。随后执行verify-all、根目录/明确路径/凭证/diff检查，提交并通过配置private SSH远端 `git@github.com:12334rrr/RAED-AgriTrust-SLM.git` 推送，不公开材料、不强推、不归档原始大数据或凭证。该段是随后要执行的动作，结果以工具输出和Git为准。

最终提交通过 `git log -- docs/ai-sessions/2026-10-09-autonomous-data-prompt/manifest.json`定位，不自包含提交哈希。交付的是明确无新增人工的执行规范与入口，用户可复制给插件实际执行；自动流程尚未运行，当前数据资格结论未改变。
