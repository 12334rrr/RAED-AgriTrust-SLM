# 2026-11-04 全量逐条资格加工与安全资料交付

## 可见请求与范围

用户原话：“将数据彻底加工满足项目的要求”。延续本线程已授权的数据处理、代码实现、真实运行和交付；此前用户明确“先处理数据问题”“目前没有”真实专家，先不开展完整系统工作。用户曾要求总目标完成前持续推进；本轮不宣布总目标或数据要求完成，不重复索要专家/48GB设备，也不伪造授权或审核。

这是可见交互及执行摘要，不是客户端正式全历史导出，不含隐式思维链。工作前读取共享政策、要求、架构、会话协议、执行提示词和最新稳定数据报告；Git基线659e2e1、初始干净；活动快照 `global-selected-41-wiki-sections-20261103-index`。没有修改用户已有工作。

## 实际执行与决定

- 实现 `knowledge_quality.py` 和CLI，逐条处理802,956原文候选、解析41批有效台账，保存逐用途来源决定、真实资格状态、隔离理由及分层待审样本。普通低风险R1不要求每条农业专家审核；支持真实获授权质量审核与真实独立金标校准。AI诊断不自动升级正式。
- 阅读54条中文正文并保存AI诊断原文坐标、逐项未测/失败依据，真实人工审核0。全量冻结诊断样本1,783条，未估总体质量或虚构CI。
- 修复繁体农药和临床/化学风险漏项；安全阅读版本隔离14条，并重新构建正文/ID/上下文/真实索引。剩12,262条/364篇，中文47、英文12,215。字面风险召回、事实正确率未测。
- 增加全量资格浏览器 `/quality-data`、本机API及CLI，按来源用途和资格先过滤成员再评分，上下文不读回隔离段落。优化重复来源权限JSON解码；此视图仍有初始化延迟，真实读者可用更小的 `/library`。
- 第一次运行后发现文件关闭告警和校准凭据范围校验不足，先将旧生产源码/manifest/报告冻结到 `2026-11-04-quality-run-01-prerepair`，再修复并使用新run 02完整复算；没有覆盖旧产物。旧源码可从会话内容寻址对象恢复，不用新源码硬配旧运行清单。
- 实现统一当前就绪入口，实际回放R1子集资格、资料库和当前R2/R4候选审计。默认退出2表示尚未完成；完整正式R2–R4放行适配器仍是工程欠项，不能用此入口宣布全部数据完成。

## 命令与结果

本机Python：`/opt/anaconda3/envs/raed-agritrust-migration/bin/python`。以下均已实际运行，完整日志留 `data/interim/r1-qualified-20261104-01/_*`。

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/qualify_knowledge.py build --root . --protocol configs/data/r1-quality-evidence-20261104-01.json --reviews data/processed/quality-review/r1-zh-screen-20261104-01/reviews-ai-screen.jsonl --roster data/processed/quality-review/r1-zh-screen-20261104-01/roster.json --run-id r1-quality-evidence-20261104-02
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/curate_reference_safety.py --root . --run-id local-reference-safety-20261104-02 --activate
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/verify_data_readiness.py --root . --run-id data-readiness-20261104-01
PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests -v
```

R1构建和真实子集核验退出2：合格0、已扫描802,956、ID/正文/索引集合核对通过，未达百万。安全资料构建和核验退出0：12,262条真实记录。统一就绪创建与回放退出2：R1–R4未全部完成。安全02从冻结基础04重新执行；不把已经筛过的安全01重复处理后宣称新增14条。

最终894项测试通过（6.864秒），使用已有mwparserfromhell0.7.2兼容路径，无新增依赖、无跳过。新增18项含非零正式fixture子集、来源/父文档/跨度回放、实际索引改变、编辑计数与丢失ID、真实标签校准正负例、资格/用途先于BM25、父上下文隔离及伪造就绪报告拒绝。fixture不是项目正式数据。页面脚本Node语法检查及4个CLI帮助通过。

真实HTTP：摘要、分页正文、单条来源/上下文、小麦检索、空正式子集、训练用途筛选200；旧view/隔离ID400。下载12,262行、86,192,662字节，SHA-256 `d7387bc37c16b5784e2654508c617282fcfb5a064aa5b0143af8fef1dbd0cbf8`；本机副本 `/Users/wangchunbo/Downloads/local-reference-safety-20261104-02.jsonl`，与冻结产物一致。最终服务PID29504，只监听127.0.0.1:8767。工程查询不是独立Hit@5。资格请求首个20.706秒、其他约7.7–13.7秒，资料库摘要0.128秒，保留性能限制。

浏览器控制接口多次返回 `browser.user is unavailable`；桌面Codex应用不允许此工具控制，因此本轮GUI未验证、不伪称截图通过。第一次HTTP探针误用资料库view字段，改为实际 `view_sha256` 后重跑；服务优化重启后一次探针早于监听完成，连接拒绝后重跑成功。失败记录保留，不隐瞒、不计为产品测试成功。

## 实际数据状态和未完成项

701,367条机器筛查候选待语义验证，101,589条隔离，正式R1=0。原因可重叠：风险18,003、语言4,684、生产/保留评测族81,335、信息不足24。来源层train/distill/egress等许可18,698条，其中机器筛查待验证16,713、隔离1,985；不能作为已验收训练数据。AI54条审查未校准，真实质量复核/校准依然缺失。

R2：24dev/48test构造候选、1,080关系，真实专家qrels 0，Hit@5及CI未测；目标≥85%。R3：正式0，接地率/CI未测，目标≥20,000/≥90%，教师门禁未开，未新增生成。R4：当前460候选/4维/农药0，真实专家正式0，目标≥500/≥4维/农药≥100。不累加历史版本，不改写旧题拆分或测试保留族。

后续既有工程工作也有真实外部依赖：完成质量金标与校准、语义重复召回、足量农业原文资格；实现合格评测来源/正式qrels指标适配器、真实蒸馏语义三关及训练放行、R4正式源质量/专家裁决/农药场景放行。专家审核与可外发来源权限、获批教师执行配置确实缺失，但不能把未实现工程都归因于专家。没有R1–R4全合格证据，不宣布数据完成。R5–R9目标未验收。

## 文件、隐私和归档

结论/机器统计/冻结引用在 `docs/research/quality-qualification-20261104-01/`，使用指南 `docs/data/knowledge-quality.zh-CN.md`，决策ADR0025。资格SQLite、正文/审核/样本JSONL、原件、下载副本及探针日志留受控本地，不入Git。没有原始下载，dashboard原件追加清单无需变化。没有付费/API教师/GPU开销，没有新外部数据源或第三方库。

根目录核查无新增越界文件；`.cache`、`.workbuddy`为原有被忽略工具状态，保留不动。可分享文件凭证形状检查通过。`gh`命令不存在，未声称重新核验远程visibility；既有private约束和SSH remote未改变，不创建公开仓库或外传数据。最终以 `git diff --check`、会话verify-all、暂存审查和实际SSH push结果交付，提交锚点通过本会话manifest的Git历史查得。
