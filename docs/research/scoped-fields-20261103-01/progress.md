# 字段范围重抽取与真实看板消费

2026-11-03；基线f374ab7，起点干净，总目标R1–R9保持active。当前主知识索引仍41批/1,011,583工程片段；本轮正式R1/R3/R4新增0，独立R2与模型效果未测。

## 实际数据结果

消费上一轮4,696条原文核验的语言侧表，仅在可定位且来源标签相容的范围抽取闭词表提及。4,291条有可处理范围，405条明确无支持范围，既有百万字段层未覆盖或改写。

| 提及类别 | 本次受影响范围命中片段 | 其中旧整体不支持者 |
|---|---:|---:|
| 作物 | 1,474 | 611 |
| 地区 | 1,354 | 117 |
| 生育期 | 622 | 355 |
| 条件 | 710 | 250 |

这些列不是正式合格数，不与旧字段层相加；同片段/不同字段可重叠。对旧不支持者恢复字段诊断是实际新信息，不代表这些片段已全部语言/质量验收。有效期未被填充，年份只作stated_year_not_validity。

新输出data/processed/scoped-fields/scoped-fields-20261103-01/fields.jsonl，保留规范词、逐字原始表面串、NFKC规范化范围、冻结片段和父文本原始字符范围、来源范围和方法。这里的“原始”是规范化之前的冻结chunk.text，而非XML文件字节；父范围指已解析父文本，原XML定位仍通过来源locator的资源ID/ordinal追溯。对ligature/组合字符采取逐前缀校验，仅唯一可回到字面原字符的跨度才记录；半个兼容字符扩展不能伪造原跨度。遇解析标记时先等长屏蔽，任何命中仍须回到未屏蔽的原字符一致，标记不能贡献作物/地区。实际拒绝匹配0。

## 实际消费入口

新增只读`/api/global-quality?id=<chunk_id>&run=<index_run>`。data/manifests/active-data-quality-review.json显式绑定现有活动知识SHA、语言清单和新字段清单。诊断侧表激活不改变索引成员、拆分、语料SHA或原文，也不放行train/distill。

看板的“当前统一语料→正文、来源与JSON”增加“语言与上下文字段审查→查看本条诊断与证据位置”。主界面展示原始提及表面串及中文状态说明；展开后能审查规范词、坐标、语言依据和待审原因。未出现在本专项问题清单者显示not_reviewed，不能显示质量通过。

读取先核对指针与当前主索引、语言/字段清单关系、冻结bytes/mtime/SHA，再核对当前selected成员、文本及doc_version。变化或隔离成员不展示；不会从任意路径加载用户数据。旧基础View和会话不改。本轮仅激活诊断指针，未宣称新的正式知识发布或生产索引CAS切换完成。

## 验证

6项原文坐标/归一化/混合标题/标记隔离定向测试、6项看板漂移/版本/成员/未复核/HTTP安全测试通过；完整763测试通过，JS node --check通过。初次定向测试出现未关闭JSONL读取器ResourceWarning，已改为with并在完整回归中通过，无跳过测试。

真实独立8773服务及浏览器实测：在主页面搜索“Fruška Gora terrestrial orchids”，打开返回片段f0469751352e6ce1347ccb2d2c2ec552498678967cf73297b5690eafd86149a9，点击新诊断。实际显示“原声明：英语 · 原脚本：西里尔文字 · 部分字段仍待审”，提取范围64–1623，仅在该英文范围展示原文“alkaline soil”；没有从西里尔标题推断条件。HTTP返回ready、formal_R1=0；错误ID400、外部Host403，见http-proof.json。

浏览器实际DOM与截图确认区域可读；中文状态替换了实现枚举，表面串替换规范词标签；所有来源文本通过textContent展示，未执行HTML。截图仅留本地data/interim/scoped-fields-20261103-01/_quality-ui.jpg，SHA见manifest，未进Git。仅使用本机浏览器/loopback，没有外发数据。

实际命令：

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/build_scoped_fields.py --run-id scoped-fields-20261103-01 --language-release data/processed/language-review/language-reconciliation-20261103-03
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -u -m raed_agritrust.dashboard --root . --run-id rebuild-20261020-01-full --port 8773
/opt/anaconda3/envs/raed-agritrust-migration/bin/python data/interim/scoped-fields-20261103-01/_http_probe.py
PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests -v
/Users/wangchunbo/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node --check src/raed_agritrust/dashboard/static/app.js
```

本轮build/API/负例/浏览器验证均完成，独立服务PID91251已SIGINT正常退出0，临时标签已关闭；不承诺当前8773仍在线，原有服务未重启。后续按上述dashboard命令可重现。构建另跑需新run ID，保持旧侧表不可覆盖。日志在data/interim/scoped-fields-20261103-01/_*。

## 未完成与接续

只是自动提及诊断，不是主体、推荐地区、条件适用、有效期、农药安全或专家事实判定。尚未对百万全部片段重建/校准，不包含JATS剩余10条、76个混合脚本字段的修订。训练正式契约语义三关、真实专家qrels/安全审核、有效登记标签与R5–R9证据仍未齐。下一步继续上述内容和正式训练/预算单次传输接入，不因已显示看板宣布数据完成。无新原件下载、无新依赖或API费用，原始登记清单不改。
