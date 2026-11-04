# 农药官方来源处理与资格状态说明

日期2026-11-04；基线提交38dd605。本轮沿用当前41批工程索引与最新拆分审计，只处理数据。原件、逐行内容、联系人信息及审核人员清单留在受控本地；本目录仅保存代码/结论/绑定元数据。

“正式确认0”是**完成全部资格判定并放行的记录数为0**，不是“所有候选都被判不合格”。R1尚缺可执行的完整质量资格判定、逐用途合格ID导出、正式全量索引对账及完整正式验收器；这些是工程缺口，不能全归于没有专家。R1不要求每条专家手审，须按风险分层协议和可复核证据放行。R2没有真实相关性金标和冻结测量时应写“未测”，不能写0%。本轮未通过改口径增加正式数。

| 项目 | 当前候选/准备 | 已放行或实测 | 目标与状态 |
|---|---|---|---|
| R1 | 工程1,011,524；排除普通QA及当前质量遮罩后原文候选802,956 | 最终资格放行0；候选总体尚未完成资格判定 | ≥1,000,000合格；in_progress |
| R2 | 构造候选24 dev、48 test；1,080关系待标，非农户实录 | 真实专家qrels 0；Hit@5及区间未测 | ≥85%；not_measured |
| R3 | 原文准备不计生成样本 | 真实正式0；接地率及区间未测；教师门禁关闭 | ≥20,000，接地率≥90%；blocked_by_rights |
| R4 | 当前修正版460题、4维、农药0；不与旧版相加 | 真实专家正式0 | ≥500题、≥4维、农药≥100；pending_expert_review |

旧R4的590题中570题原文拆分不符，已保留逐条隔离建议；20条仅拆分一致，仍未完成资格。765个历次评测来源族持续排除蒸馏。不能把“拆分隔离”“待评定”“已判事实错误”混成同一统计。上述旧版明细见[拆分报告](../retrieval-split-remediation-20261104-01/progress.md)，本轮没有改写冻结历史。

## 本轮实际新增和处理

先复核本地195条登记公告、435条标准目录和3,523条未资格化实体，均不能代替完整标签。ADI已在上一轮修复为654条候选，16个图片名称仍待解决、638个数字仍待视觉/领域核对；没有把ADI当作田间剂量或安全间隔期。

定向读取HSE公开登记与公告。只获取归档的professional wheat查询第一页50个登记页，作为来源处理试点，**没有把课题限制为小麦/英国，也没有声称覆盖全登记库**。公共接口及来源条款已查看，无登录、绕过或付费调用。HSE版权说明涉及Crown内容及例外；具体文件范围、个人信息、现行性和逐用途资格仍待核实，不能由站点总体条款直接推导训练或外发批准。官方入口：[登记数据库](https://www.hse.gov.uk/pesticides/databases/index.htm)、[公开公告](https://secure.pesticides.gov.uk/approvaldocs/)、[版权说明](https://www.hse.gov.uk/help/copyright.htm)。APVMA及EPA的托管/访问不自动提供第三方资料完整用途权利，本轮未批量获取其正文。

实际结果：

- 50个登记原页，46个不同MAPP编号、39个保守同名版本族，960个字段及原HTML跨度。地区34个GB+NI、10个GB、6个NI；3个2099日期标为占位疑点。成分含量不转换成田间用量，剂量/PHI未确认，完整合格标签0。
- 84个公告链接对应74份不同原件：按链接74个PDF、10个Word；按原件64个PDF、10个Word。保留document ID + notice number复合键，不能只按document ID覆盖。
- 原始转录475个页出现、916,124字符、708个字面线索出现；精确内容去重后428页、640个字面线索，保留475个公告—页关联。页数、线索数均不是知识条数或独立题数。
- 960字段加640线索形成1,600个**来源转录复核目标**，不含QA/gold。接入真实审核导入器，每个农药来源目标需两名独立复核人；实际空审核导入全部pending，expert_verified 0。即使此包审完，仍须下游资格与安全题审查。
- 新登记145个原件/访问/许可证据文件：11个入口证据、50个登记页、84个公告对象。原始清单101,448→101,593，旧条目完全保留；新增bytes/mtime/SHA全量核对。目录增量元数据见raw-registry-delta.json，原件未进Git。

本轮新增正式R1/R3/R4均0；没有对新来源作领域事实不合格判定，未放行原因是转录/表格脚注/版本现行性/用途权利等资格仍未确认。新来源下载/转录隔离0不代表领域质量全合格。既有候选没有因本轮来源处理被删除或改写。

## 验证、失败和限制

登记独立审计逐项核对960对原文字段/跨度、84公告关系和300个未放行用途闸门。公告审计全量核对原件/PDF/页文本/精确引文/内容与链接关系，均通过。PDF文本审计仍使用同一pypdf引擎，不能证明独立字形解码正确，也不是表格语义或农业专家验收。

10个Word使用既有bundled LibreOfficeDev 26.8.0.0.alpha0（2c87e51eeaa2b413ff4ae097b2705eea1995d8e5）派生PDF，原Word/PDF未改写；pypdf 6.10.0。转换器固定为documents/26.1026.10807的render_docx.py，精确路径/哈希见转录manifest，不随当前技能目录升级切换。派生PDF页码不冒充原Word分页，文字矩阵不称表格bbox。只对7页作AI视觉抽查（57161原PDF 1–4页、60274原PDF第1页、25800 Word派生PDF 1–2页）；不是全428页视觉通过，没有数字签名验证。

真实失败均保留：首次表单传All而非空选项导致空结果，已按原表单纠正；首50页队列47完成、3个已有pilot缓存因不可变展示名冲突拒绝登记，先做独立会话冻结再修复；新02队列复用50个原件，0网络请求/0转移字节、全量校验完成。第一次字段导出发现document ID存在多个notice number，在发布前失败；改复合键后新02导出成功。公告84对象最终全部完成，76次新下载加8缓存，转移12,825,340字节，验证14,079,983字节。未覆盖旧run。

866项回归通过；新增10个CLI的--help通过；Node语法检查通过。来源验证命令默认退出2（未完成），--integrity-only退出0（仅来源完整性），篡改SHA负例退出1。旧评测候选验证仍完整性通过、默认未完成。两个工具都不是未来完整正式R1–R4资格验收器。

实际HTTP验证：当前来源摘要及登记30590、公告57161-20252801第4页均200，明细缺失/过期视图哈希400，原始文件路径查询145个文件且HTML浏览200。首次误用dataset筛选参数得到0，已改为路径查询并实测145，不据初次0判断无原件。Mac锁屏且browser.user不可用，没有本轮网页截图或GUI视觉通过声明。

## 使用与接续

当前来源入口data/manifests/active-pesticide-evidence.json绑定7个候选/审计/复核清单，不改变R1索引或R2/R4候选指针。命令在项目根目录执行；构建器拒绝覆盖run，重跑须新run并保留旧结果。

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/query_pesticide_sources.py --root .
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/query_pesticide_sources.py --root . --product-id 30590
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/query_pesticide_sources.py --root . --notice-key 57161-20252801 --page 4
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/verify_pesticide_source_release.py --root . --manifest docs/research/pesticide-evidence-20261104-01/release_manifest.json
```

末条正常退出2；加--integrity-only才是完整性检查0，不表示数据验收通过。实际回归使用PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src，以既有mwparserfromhell 0.7.2运行unittest discover，未跳过测试。详细运行链与受控本地路径见本目录report.json/release_manifest.json和本轮会话记录。

看板http://127.0.0.1:8767，达标页提供来源计数和HSE原始文件按钮；API /api/pesticide-evidence，明细须携带当前view_sha256。最后验证进程PID7791（进程号仅为本轮检查点）。本轮所有下载/转换进程均已终结，没有仍在执行的队列或新增付费任务。

最小接续：优先补现有R1候选的可执行质量资格与逐用途ID导出，再做全量正式索引核对和验收器；标签表格/脚注/版本关联及ADI待审项可继续受控整理，不能用来源字段数凑题数。真实专家到位后才能填R2相关性、R4安全gold与接地校准；教师门禁、来源外发及预算证据仍须满足才能真实生成。用户已明确暂无专家/48GB设备，不重复询问，也不把该依赖当作全部工程停工理由。数据部分未完成。
