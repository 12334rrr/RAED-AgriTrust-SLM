# 2026年10月5日 项目启动与研发方案

时间基准：Asia/Shanghai。范围：本聊天中可见用户消息的原文，以及AI工作、来源和执行结果的整理；不是客户端完整消息/工具日志导出，不含隐藏推理、系统提示、凭据或其他聊天。用户尚未提供正式客户端导出。

## 可见用户请求

用户首次请求原文（仅将链接显示规范化）：

> RAED-AgriTrust-SLM  为本项目的名称  仔细阅读docs下面的课题研究  我负责基于检索增强证据蒸馏的农业可信咨询小模型关键技术研究  这个项目 给出一份完整的提示词 从数据玄机 整体的技术选型 针对数据的特征使用相应的方法  查询开源的代码仓库 互联网 公众号 技术博客上面对着这种RAG项目上的尝试用的优化办法 借鉴牧开源代码进行实现  同时要求整个项目要在github 仓库中存储（https://github.com/12334rrr/RAED-AgriTrust-SLM private权限 目前电脑可以ssh连接） 同时真个项目的项目结构符合商业科学的规范  证书使用符合法律  同时要求每次ai谈话的证据八六下来 一遍其他人可以vibe coding复现  同时创建claude.md将上述的要求总结出来规则 同时联系网上的ai 查看是否有skills能够辅助我们项目 进行开发

AI澄清问题：是否已有确定的目标作物、地区、可用数据和GPU配置？用户原文回答：

> 没有 数据目前没有限制

用户随后原文：

> 继续完成

## 解释与决定

将“数据玄机”理解为数据选取与处理机制，将“证据八六下来”理解为证据留存；许可证与TLS证书均纳入规则。用户未纠正该解释。未向第三方AI发送项目材料；“网上AI/skills”按公开技能调研执行，本轮未安装skill或调用收费模型。

初始docs目录为空，根目录有 `提取课题版(1).docx`。读取全部112个非空段落，定位一般课题3的P067–P082；将原文件移动至 `docs/source/research-topics.docx`，前后SHA-256均为 `f49cce993d10dbafd48b224e5875ef6897fd36c9c488b07960b6d7dc366c5f57`。其他课题不作为本项目要求。

明确100万片段、85% Hit@5、2万蒸馏、90%接地、500题/100农药题、≤14B/48GB、+5百分点、两年4万元。R7“幻觉检出率降低30%”保留原文并建立ADR待确认。数据无用户限制不代表任意来源已获授权。

项目规则采用标准大写 `CLAUDE.md`，另建 `AGENTS.md`，避免Windows大小写重复文件而在Linux失效。先选混合检索与证据SFT可控基线，把复杂RAG增强放入条件式消融。优先留下可复现计划与基础代码，不宣称已完成训练或百万数据。

## 资料与技能使用

本轮使用本机documents技能读取原始Word材料，skill-installer与OpenAI Docs技能核查技能生态；3个并行研究任务分别查RAG源码/方法、数据与合规、skills。只查询公开网页/代码/模型卡，没有将本地文件上传到公共AI。

详细来源、观察日期、版本与访问失败记录保存在：

- `docs/research/2026-10-05-rag-research.md`
- `docs/research/2026-10-05-upstream-snapshots.json`
- `docs/research/2026-10-05-data-compliance.md`
- `docs/research/2026-10-05-skills.md`

技能官方列表脚本遇到GitHub API 403，改以可访问的官方仓库/文档核验；未把列表失败当作没有技能。微信公众号访问和索引限制在报告中逐条说明。上游repo HEAD快照只证明所观察版本，不等于已采用或完成依赖锁定。

## 实际执行与验证

| 操作 | 结果 |
|---|---|
| `git status` 初查 | 本地不是Git仓库，仅原始资料与空docs |
| `git ls-remote git@github.com:12334rrr/RAED-AgriTrust-SLM.git` | SSH成功；原远端main为 `5b460ce94f95bf705b006b69c83389e5294279e0` |
| `git init -b main`、添加指定SSH origin、`git fetch origin`、检出远端main | 成功保留远端初始README及历史；没有覆盖用户代码 |
| 未登录访问GitHub网页 | 返回404，与用户所述private相符；没有仓库管理API权限，未独立读取visibility字段，也未改变可见性 |
| Word正文XML抽取及后续 `python scripts/extract_topic.py` | 112个非空段落，原文件hash匹配 |
| `python --version` | 本机Python 3.13.9 |
| `$env:PYTHONPATH='src'` 后 `python -m unittest discover -s tests -v` | 7项通过；验证快照保留、篡改检测、重复session、路径穿越、明显私钥标记拦截和ID校验 |
| 所有配置/实验/上游快照JSON解析 | 通过；null模型revision是待选状态，非已锁定 |
| `git ls-remote` 核验CI actions标签 | checkout v4.2.2=`11bd71901bbe5b1630ceea73d27597364c9af683`；setup-python v5.6.0=`a26af69be951a213d495a4c3e4e4022e16d87065` |
| `git diff --check` | 当次检查通过；Git提醒README换行规范化为LF |

新增第8项Git换行回归测试时首次失败：系统C盘临时目录空间不足，`git init`报告 `No space left on device`。测试fixture改用项目内被Git忽略的 `.cache/test-tmp`，并检查解析路径留在仓库内；未删除或移动任何用户的外部文件。修改后重新运行全部8项测试，均通过；其中Git暂存测试显式启用core.autocrlf=true，验证快照字节不被转换。

补充检查：4个Python模块编译检查通过，已扫描的文本文件中常见GitHub/API/AWS凭证模式命中为0；该检查只是有限模式扫描，不代表完整密钥扫描器或隐私审查。原始数据、模型权重和.env的Git忽略规则有效；快照路径text属性为unset。

三份研究报告集成后，README的本地链接全部存在，4份配置/实验/上游快照JSON均可解析。RAG报告附12个官方仓库HEAD、28个有效源码路径及5个失败路径；skills报告附已读入口哈希。数据报告明确列出未知许可及未取得授权的部分。代码通过Git版本保留，选定的规则、总提示词、方案、调研及本记录额外做内容快照。

Git提交使用命令级自动化身份 `RAED Project Automation <raed-automation@users.noreply.github.com>`，不修改用户全局Git身份，也不冒充课题人员署名。远程CI配置已编写，当前没有GitHub管理API会话可读取Actions运行结果；不得将本地检查写成远程CI已成功。

本记录随后与总提示词、规则、源码及调研结果一起进行最终检查、内容快照归档和Git提交。包含manifest的提交是该阶段的版本锚点，可用 `git log -- docs/ai-sessions/2026-10-05-bootstrap/manifest.json` 查询；最终push状态在交付时与远端HEAD核对，不在文件内自引用尚未产生的提交哈希。

## 交付内容与限制

交付完整中文总提示词、教师/学生模板、需求映射、架构和预算草案、三份公开调研、上游版本快照、私有项目规则、许可与安全边界、Python src结构、CI、8项测试及显式会话快照CLI。初始7项验证后增加了Git换行转换下快照字节不变的回归测试。CLI是新写基础工具，未复制第三方RAG代码。

没有真实农业数据、已训练权重、已达成指标、付费API调用、已安装skills或生产部署；没有声称完整自动截取聊天历史。未核实设备GPU能力。合规方案不等于权利人授权或法律审查完成。优先后续工作：R7口径与对照确认、数据授权台账、解析试点和检索golden-set基线。

## 复现入口

从具备权限的SSH账户克隆指定仓库，读取README与总提示词。在根目录设置 `PYTHONPATH=src`，运行unittest与 `python -m raed_agritrust.cli verify-all --root .`。源材料抽取由 `python scripts/extract_topic.py` 复现；公网研究来源可按报告URL重新核验。实际模型与数据复现必须等后续批准的清单和产物落地，不能仅凭提示词产生同样实验结果。
