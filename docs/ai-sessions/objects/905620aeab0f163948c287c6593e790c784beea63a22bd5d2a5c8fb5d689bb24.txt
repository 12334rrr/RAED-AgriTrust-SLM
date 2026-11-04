# 数据优先接续：HSE来源证据与正式0说明

日期2026-11-04，归档前HEAD 38dd6057e72b356b2b7ed914c53fc5f28320d39f。本记录为可见请求和实际执行摘要，不是客户端完整对话导出，不记录隐式思维链。

用户原话（本轮明确可见）：“为什么 正式确认0”。此前可见指令要求完整执行COMPLETE_DATA_FROM_CURRENT_BASELINE.zh-CN.md，从当前快照和稳定审计接续，实际处理/实现/验证/交付，仅R1–R4全有合格证据才宣布数据完成；持续总目标。用户已明确“先处理数据问题”“目前没有”真实农业专家和48GB显卡。答复不再索取相同信息，不进行完整系统/训练验收。

助手已说明：正式0表示没有完成全部资格判定并放行的记录，不代表所有候选无用或不合格；R1存在资格判定、逐用途合格ID导出和完整验收器工程缺口，不能全归于缺专家，R1并不要求逐条专家手审。R2 Hit@5未测不写0%。本轮README和实际看板均增加此说明，不回写旧冻结报告。

适用规则：本轮已读取AGENTS.md、.claude/CLAUDE.md、requirements、ai-sessions协议、当前数据执行提示及稳定审计。继续私有SSH远端，原始资料/个人信息/审核roster不进Git。原件落地当轮登记原始看板；用途未知不放行，不改.env教师门禁，无付费API/GPU租赁。采用documents与pdf技能读取/渲染官方原件，已向用户说明；项目私有和临时目录规则优先，未执行公开上传。使用本轮开始时已核验的26.1026.10807技能渲染器，其后当前技能目录升级不切换既有冻结输入。

## 实际执行

本地库存195登记公告、435标准目录、3,523实体，均非完整标签；上一轮ADI已有654候选修复，16图片名称/638数字仍待核对。查阅官方HSE数据库、公开公告、版权页以及APVMA/EPA权限说明，仅向官方发通用公开查询，不上传项目资料。官方URL、边界及结果见本轮progress.md。HSE访问串行最小间隔2秒，无登录、绕过认证或封禁；secure-origin robots404只是观察，公开接口和公告访问说明另行核验。

已实现：HSE原始HTML字段/链接解析、缓存元数据恢复、复合公告键、逐用途未批准闸门、PDF/Word转录、内容页/线索去重、来源目标双人审核包、原文与公告独立审计、版本绑定查询/API、来源验收诊断及看板入口。源码在src/raed_agritrust/{hse_register,pesticide_notice,pesticide_sources}.py和对应scripts/tests，ADR-0023。

真实数据链（所有run不可覆盖）：

1. hse-authorisation-pilot-20261104-01：3登记页，完成。
2. hse-authorisation-products-20261104-01：50计划终态partial_ready，47完成，3既有缓存展示名冲突；原件未覆盖。修复前已创建2026-11-04-hse-registration-recovery不可变会话，保留旧代码和失败计划。
3. hse-authorisation-products-20261104-02：复用50原件及原不可变登记元数据，0网络请求，0转移，50全部核验完成；601,119字节。
4. hse-register-20261104-02：50页、46 MAPP、39同名版本族、960字段、84复合公告键。先前01导出在发现同document ID多notice number时发布前失败，保留失败日志。
5. hse-authorisation-notices-20261104-01：84对象全部完成，8已有pilot缓存+76新下载，原件验证14,079,983字节、转移12,825,340字节；74不同SHA。
6. hse-notices-20261104-01：84链接全部转录，475页出现、916,124字符、708字面线索出现；10 Word转PDF，74 PDF链接，原件64 PDF+10 Word。
7. hse-notice-canonical-20261104-01：428不同内容页、640不同字面线索，475关联全部保留。既有PDF/Word原件/数字签名不改写，未验证签名；派生Word分页明确标识。
8. hse-register-audit-20261104-01、hse-notice-audit-20261104-01：字段/跨度/表格行、公告复合关系、用途闸门、页和线索/原件绑定全量通过。PDF解码使用同一pypdf，不是独立字形或农业正确性验证。
9. pesticide-source-review-20261104-01：960字段+640线索=1,600来源转录审核目标，冻结item SHA、每项两名独立复核人；不是QA或R4题。
10. pesticide-source-reviewed-20261104-01：真实空roster/reviews导入1,600全部pending，expert_verified0。用户无真实专家，不虚构身份。

实际生产命令通过scripts/build_hse_acquisition_plan.py、run_public_acquisition.py、build_hse_evidence.py、build_hse_notice_plan.py、extract_hse_notices.py、canonicalize_hse_notice_pages.py、audit_hse_register.py、audit_pesticide_notice_bundle.py、build_pesticide_source_review.py、import_expert_reviews.py执行。参数/输入SHA/脚本SHA/输出均在3个configs/acquisition/hse-*.json及7个processed manifest冻结。本轮未重跑已成功的不可变run。输入绑定及本地审计入口见release_manifest.json，原始运行日志均在data/interim/pesticide-evidence-20261104-01/_*。

引擎：项目Python /opt/anaconda3/envs/raed-agritrust-migration/bin/python；文档运行时 /Users/wangchunbo/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3（pypdf6.10.0），bundled LibreOfficeDev26.8.0.0.alpha0 commit2c87e51eeaa2b413ff4ae097b2705eea1995d8e5，渲染器documents/26.1026.10807/skills/documents/render_docx.py，Poppler26.05.0。依赖许可官方核验新增CSV行，无依赖安装或源码/二进制再分发。pdftotext不在bundle，探测失败后未安装替代软件。7页AI视觉抽查范围见progress，不能写全页专家核验。

## 验证与状态

实际执行PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src，用上述项目Python运行-m unittest discover -s tests -v，866项全通过，6.582秒，日志_full-tests.log；既有mwparserfromhell0.7.2未跳过。10个新CLI --help均0。Node --check src/raed_agritrust/dashboard/static/app.js通过，最后新增纯说明文字后再次语法检查通过。

scripts/verify_pesticide_source_release.py --root . --manifest docs/research/pesticide-evidence-20261104-01/release_manifest.json实际默认2，--integrity-only为0，SHA篡改负例为1；最后一次全量核210文件及145新增登记。旧scripts/verify_annotation_release.py诊断仍未完成、显式完整性通过94文件。两者不是尚待实现的完整正式R1–R4资格验收器。

真实HTTP当前摘要/登记30590/公告57161-20252801第4页均200；明细缺失/过期view哈希400。第一次raw参数错用source得到0，改q=data/raw/external/hse/后145，原HTML查看200。新说明第一次探测/static/app.js 404，核对真实路由/app.js后200且新说明文本存在，记录_status-wording-http.json。这些路径探测失败没有被隐去。Mac锁屏且browser.user不可用，本轮无网页GUI截图/视觉通过声明。

同步原始扩展清单101,448→101,593，新增145：11入口/规则证据+50登记HTML+84公告对象；旧条目不变，新增bytes/mtime/SHA全量一致。全注册表约52MB，超单对象2MB会话归档上限，不传record；冻结145增量元数据raw-registry-delta.json及其父清单历史绑定，Git已存在的大清单仅追加，提交前再次与HEAD逐项比较。原件/样本/转录/PII/临时日志不提交，只归档审查后元数据、结论、代码和本地证据绑定。

R1工程1,011,524，当前原文候选802,956，最终资格放行0（未评定总体，不是全部已判不合格）。R2 24dev+48test构造候选、1,080待标，真实专家qrels0，Hit@5及CI未测。R3真实正式0，接地率及CI未测。R4当前460/4维/农药0，真实专家正式0；旧570拆分不符，765族保留。R1–R4均未通过。本轮来源仅候选转录，没有新正式知识、蒸馏或题目；调用/新增成本0。

当前数据使用入口：data/manifests/active-pesticide-evidence.json，本轮release_manifest.json；scripts/query_pesticide_sources.py --root .可查看摘要，--product-id 30590或--notice-key 57161-20252801 --page 4可回原文。当前R1/R2/R4指针未变。看板127.0.0.1:8767，最后PID7791；本轮下载/转换终态，无新增运行队列。静态说明通过HTTP核验，不需重启。

下一步需补R1可执行质量资格、逐用途合格ID、正式全量索引核对和完整验收器；来源表格/脚注/现行版本和ADI继续受控核对。真实专家qrels/R4农药gold/接地校准仍为真实外部依赖；来源外发/预算/教师门禁未满足时不调用。完整数据和总课题未完成，不能因本轮交付而更新为complete。

提交前后执行根白名单/凭据/diff/暂存范围核查、新唯一session record、verify-all、私有SSH commit/push及同步检查；实际结果由命令输出和包含本会话manifest的提交锚定，不在本文自包含最终提交哈希。
