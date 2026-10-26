# 国际来源、失败恢复与数量核对

2026-10-27，Asia/Shanghai。上一轮 `511f672` 属于 **progress**：完成统一索引、真实消费及PDF修复。本轮也有真实新增索引、全文处理、原件恢复和新的国际来源下载，不是仅重复状态。

## 当前数量与验收

| 层次 | 实际证据 | 是否可计百万正式合格量 |
|---|---|---|
| 已激活统一工程索引 | `global-consolidated-20261026-01-index`：702,895种精确去重文本，11个冻结批次 | 否：包含待核QA，语义近重复、事实质量及独立检索质量未验收 |
| 新增PMC第11批新版 | 14,045片段；全部原文span/hash及实际索引ID核对通过，566篇贡献原文 | 仍为自动索引材料；正式R1不变 |
| 新统一索引 | `global-consolidated-20261027-01-index`正构建；12批输入，含第11批新版，待独立全量核验后切换 | 部分输出不计数，不提前加到已激活量 |
| AGRIS全量规范候选 | 1,045,022候选；已有357,543通过早期元数据索引规则 | 候选不等于合格；不能与重叠批次相加 |
| 维基原件 | 22/22分片，51,399,999,254字节 | 压缩原件/未展开wikitext不是知识片段；英文规范化继续 |
| 英国GOV.UK新主题 | 8个API目录页，7,187个唯一内容路径；首窗100页规范化，其中90页有正文、139,585字符 | 全部隔离；目录、新闻、表单、统计等不等于合格农技知识 |
| CGSpace新增2窗 | 406个已校验资产；212份TEXT，关联193份成功PDF；PDF共7,934页 | 多格式不是独立知识；第三方例外/用途/版面等未审 |
| 正式R1/R3/R4 | 本轮均未新增验收确认量；R3合格教师蒸馏仍0，正式R4未证明 | 均未达标；R2独立Hit@5≥85%也未证明 |

以上层次不可混加，不以702,895/1,000,000推算正式验收完成率。R5真实48GB推理、R6模型提升及R7比较等也未完成；全球农业来源范围尚不能证明穷尽。

## 本轮完成

- PMC第11批：以当前冻结基线复核确切版本的CC BY2/2.5/3/4、CC0等逐篇范围。原版10,775中保留5,482、移出5,293，新纳入8,563，净增3,270，形成新版14,045；这是**替换**，不把两个版本相加。未放行训练、蒸馏、外部教师等用途。见 `pmc11-reference-audit.json`。
- 新统一索引生产进程及独立审核后激活进程已启动；保留旧索引服务。只有审计全量核对文本集合、关键来源字段、拆分、实际BM25及lookup ID后才会改指针。观察超时不会重启生产者，也不会激活部分结果。
- 维基原恢复队列唯一失败是DNS解析错误，原下载PID已不存在、OS租约可取得；新队列保留失败历史，重核21份压缩原件SHA/字节并复用以前完整XML验证，只恢复最后一个自有部分下载。最后分片已完整SHA/XML验证；本次仅传输367,078,573字节、1次HTTP，不宣称新下载22份。英文消费者实际启动PID40699；规范化未完成不计知识量。旧队列不改写。
- CGSpace两窗的212份TEXT与193份PDF页证据建立关联：203份TEXT有成功PDF，2,550个空白归并后的整页包含关系仅是诊断。第1窗PDF有1份120秒解析超时，95成功；第2窗98成功、0失败。该失败保留，不用“预期PDF数”冒充成功数。不修改正在执行的新文档/PDF波次实现。
- 原始扩展登记旧前缀19,345项完全保留；审计时19,796项全部字节/mtime匹配。后台后续只追加，时点见 `raw-registration-audit.json`。

## 国际新来源的真实尝试

- 英国：采用官方Content API及Search API，不抓登录内容。`/environment/food-and-farming`确切taxon为`52ff5c99-a17b-42c4-a9d7-2cc92cccca39`。8个目录响应总量均7,187，返回路径也恰好7,187种，全部进入声明范围内的正文队列；这是实时分页的观测完整性，不证明服务器事务快照或英国/全球农业穷尽。逐100页获取，下载即登记原始视图，正文按JSON pointer和HTML/text SHA规范化到隔离区。附件、图片、外站及其他主题未获取；第三方权利例外、英国各地区/生效日期、表格/版面、全局近重复及事实质量未审。
- 首窗100份JSON全部核对原件SHA、canonical/content ID、正文JSON pointer与HTML SHA、投影text SHA和隔离用途；90页有正文、10页仅发现元数据。该核对不等于HTML渲染/表格正确、农技事实质量、法令现行或授权验收。
- 澳大利亚Agriculture Victoria主站及VRO：普通HTTPS读取各自robots.txt均403，已停止该来源访问，不绕过。官方搜索摘要可发现主站限制性条款、VRO CC BY4及图片例外；未以摘要放行任何下游用途。
- 新西兰MPI：官方版权搜索结果可发现CC BY4及第三方例外；web工具打开版权页及农业入口403，记录为工具访问失败，未冒称完成本机原页/逐篇授权核验。继续其他可执行分支。
- 当前看板来源族台账为29项；“列入台账”不等于已下载，也不等于所有国家/语种/分区已尝试。各国其他来源和不可访问范围继续保留未完成状态。

官方依据：

- [GOV.UK API入口](https://www.api.gov.uk/gds/gov-uk-content/)、[Content API参考](https://content-api.publishing.service.gov.uk/reference.html)、[Search API](https://docs.publishing.service.gov.uk/repos/search-api/using-the-search-api.html)、[主题树过滤](https://docs.publishing.service.gov.uk/manual/taxonomy.html)。
- [GOV.UK复用](https://www.gov.uk/help/reuse-govuk-content)、[网站条款](https://www.gov.uk/help/terms-conditions)、[OGL v3](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/)。通用许可与逐篇例外分开；本批仅download=yes，其余unknown。
- [Agriculture Victoria版权](https://agriculture.vic.gov.au/copyright)、[VRO版权说明所在页](https://vro.agriculture.vic.gov.au/dpi/vro/vrosite.nsf/pages/feedback)、[MPI版权](https://www.mpi.govt.nz/about-this-site/mpi-copyright)。访问/摘要证据范围如上，未将其当逐篇原件授权。

原始探针、HTML缓存和临时审核程序位于 `data/interim/international-extension-20261026-01/`，不进Git。政策原件SHA和获取方式见 `data/manifests/global-govuk-policy-evidence-20261027-01/evidence.json`；原文留本机。未新增依赖、付费API、教师调用、权重上传或公开服务。

## 验证及后续接续

- `PYTHONPATH=src python -m unittest discover -s tests -v`：**528通过**（含4个新增GOV.UK身份、路径、正文指针及隔离边界测试）。
- 第一份英国目录探针使用过时browse路径返回404，改用官方现行taxon路径后200；未改写失败证据。首次政策登记命令漏设PYTHONPATH而在导入时退出，未写入资产，按标准环境重跑成功。
- 实际进程检查、配置及原文/索引审核报告保存在相邻JSON；只查询已知项目PID的`pid,comm,etime,pcpu`，不导出全机进程参数。AGRIS补充审核、PMC后续波次、CGSpace、PDF、维基英文及英国正文继续。当前运行源码/配置保持不变，不因旧状态或观察超时重启。
- 保留完整百万合格目标。下一步先核验/激活新统一索引及已完成补充批次，再处理新正文的逐篇权利、质量、全局近重复/拆分、索引消费和独立质量证据；不把本轮目录闭环视为整个项目或数据阶段完成。
