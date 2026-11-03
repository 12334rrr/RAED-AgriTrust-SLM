# 全量语言问题：按原文字段与解析标记复核

2026-11-03，基线357b293，起点工作区干净；总目标R1–R9保持active。本轮不增加正式R1/R3/R4，也不报告R2或模型效果。活动片段仍1,011,583。

## 实际处理范围与新证据

复核上一轮全部4,696条语言冲突（包括2,064条原词表不支持项）。逐条检查冻结成员、正文哈希、父记录载荷与doc_version、原文子跨度；涉及3,564条不同父记录。AGRIS部分共2,072片段，50个原始XML包、2,067父记录绑定：重算包SHA，以资源ID+原始ordinal定位，逐项核对title/description正文及xml:lang与父元数据完全一致。已有物理索引依赖通过View复核，末尾复核所有冻结输入稳定。

结果见report.json/source-breakdown.json，逐条侧表在受控本地data/processed/language-review/language-reconciliation-20261103-03/field-language-review.jsonl。原文和旧标签未改，所有新判定为带依据的侧表，不静默重写活动快照。

| 处理类别 | 数量 | 解释 |
|---|---:|---|
| AGRIS字段语言范围可记录 | 1,536 | 标题和摘要可有不同原标签，不能强制赋给整块一种语言 |
| AGRIS部分字段仍待审 | 536 | 语言标签缺失或字段内部脚本冲突等 |
| 维基解析标记诊断已重算 | 2,598 | 屏蔽解析器插入标记后，剩余正文脚本与已绑定来源语言相容 |
| 维基正文语言仍待审 | 16 | 不用来源站点标签替代正文语言核验 |
| JATS映射待继续 | 10 | 尚未按JATS XPath拆开引用/正文/标题 |

以上五类合计4,696。源类型为AGRIS2,072、维基2,614、JATS10。

原“整体脚本不支持”的2,064条中，1,680条具有可独立定位且来源标签相容的可读片段。新侧表只开放其字段级诊断范围，不将整个片段或父文档视为英文/中文可用；全体有可读范围者4,291。混合字段脚本1,872，是重叠统计，不能与上述类别相加。

## 为什么不能简单改语言标签

- 多份AGRIS标题使用西里尔/阿拉伯文字，摘要另有eng标签。旧detect_script只要前段出现8个对应字母就把整块当作不支持；原XML证明这种多字段结构实际存在，不是推断。
- 维基解析器在英文正文内插入中文“未展开模板/结构”“参考N”标记，粗脚本检测被这些标记触发。2,602条含此类标记、共16,325处；新版仅在站点、快照路径和原父语言一致的受控维基记录上，用等长空格屏蔽标记做诊断，保留所有原始坐标和标记跨度。并非把中文全部删除；真实外文仍参与检测。无片段在标记屏蔽后变成空文本。
- 76个英文声明字段含其他脚本、743个重叠字段缺原语言标签、6个字段过短或与脚本不相容；这些是segment计数，可能重叠或同块多字段。部分源文本可能存在上游编码损坏，本轮只记录信号，不做不可逆乱码转码。
- resolved_language=en的2,601条表示来源范围相容的标签，不是自动语言识别金标；其他2,095条整块语言保持null。混合标题+摘要即便字段有明确语言，也可以不赋单一整块语言。

## 实现与验证

新增language_reconciliation.py和reconcile_language_fields.py；严格按规范化字段顺序重建父文本，若字段拼接不一致即失败，禁止用substring搜索猜字段位置。字段跨度在原始Unicode坐标系，NFKC不会被悄悄用于原文偏移。输出保留raw标签、范围、text SHA、脚本分布、解析标记、方法和待审原因。脚本输入绑定包含本轮代码SHA。

新增query_language_review.py已实际查询一个英文维基片段，输出原CJK判定、屏蔽标记跨度及来源相容en诊断，未改原文。该查询校验输出文件SHA；不是生产语言自动切换入口。尚未对新语言范围重新构建完整字段词表层，也未接看板，不能称全部语言整改交付完成。

8项定向测试全部通过：多语标题/英文摘要、单字段语言声明、正文混合脚本、缺标签不能猜俄语、原文/NFKC坐标隔离、版本漂移、维基拉丁引文不直接改成英文、解析器标记等长屏蔽。完整751测试通过；新增命令--help通过；diff --check通过。无新库安装或外发、无费用、无新原件下载、原始登记清单不变。

实际命令：

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/reconcile_language_fields.py --run-id language-reconciliation-20261103-03
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/query_language_review.py --release data/processed/language-review/language-reconciliation-20261103-03 --chunk-id 5939afe5379e477f9b671f6faafb99d2307101be4db890a9bbc8ca6a2793e91f
PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests -v
```

运行01为初始AGRIS字段版，保留；02发现测试中的全角冒号被旧规范化折成ASCII导致标记规则漏匹配，主动中止，未覆盖复用；修复兼容两种冒号后03成功。失败测试未跳过。运行/测试/查询日志在data/interim/language-reconciliation-20261103-0{1,2,3}/_*。本轮构建已结束，无待接续PID。

## 尚未证明与下一执行入口

无真实专家语言混淆矩阵或区间；没有把闭词表命中当主体/适用性。维基本轮未重解压全量原始dump，JATS未新做XPath语言核对；来源范围诊断与语言金标分开。下一步对支持的字段范围重新抽取并记录坐标，处理10条JATS引用/正文边界，将76个混合脚本字段做原始编码审查；再构建通过用途/质量和拆分闸门的新知识版本。训练、专家qrels、农药标签、计费集成和模型侧验收继续推进，总目标不缩减。
