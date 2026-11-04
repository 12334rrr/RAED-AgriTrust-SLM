# 使用当前129,548段农业正文训练数据

打开[可训练农业正文](http://127.0.0.1:8767/text-training)：**129,548个完整段落、5,461篇论文**，可浏览、搜索、看原始位置/用途/上下文，下载训练JSONL或知识定位JSONL。两种导出是同一批段落的两个视图，不相加。

本轮从已有886篇许可隔离源恢复20,181段，原109,367段逐条保留。新增885篇实际有训练段落，1篇全部段落未通过范围规则；886份来源用途决定不等于886篇都贡献训练记录。全部5,461篇有不同PMC来源URL，5,454个非空不同DOI，7篇缺DOI保持null。

| 准确许可证版本 | 当前训练段落 |
|---|---:|
| CC BY 4.0（保留原批） | 109,367 |
| CC BY 3.0 | 10,589 |
| CC BY 2.0 | 7,275 |
| CC BY 2.5 | 297 |
| CC0 1.0 | 2,020 |

## 文件与实际使用

活动入口`data/manifests/active-paragraph-cpt.json`，当前目录`data/processed/paragraph-cpt/pmc-paragraph-license-recovery-20261105-01/`：

- `cpt-train.jsonl`：129,548条text训练记录，339,274,119字节，SHA256 `fc563b4dc35bcffd8e602468762baf712b8eb6ff8bfadb6a61336a40a2443c3e`。
- `records.jsonl`：相同129,548段的原始定位/源哈希/署名和用途，585,688,321字节，SHA256 `907635db3a6098b8392e160c502e3aeca913c5e6ee56ac6ca68ecf9b9797059a`。
- `corpus.sqlite`、`eligibility.jsonl`、`rights.jsonl`：实际成员、来源/段落终态及逐篇用途证明。
- `recovery-decisions.jsonl`：886个恢复目标的实际决定、排除、原XML数学范围证据。
- `index/`：实际16分片BM25；`manifest.json`、`report.json`、`source-verification.json`：冻结闭包及源审计引用。

在仓库根目录运行，以下默认消费当前活动版本，已完整执行4,049批、末批12条：

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/consume_paragraph_cpt.py --batch-size 32
```

显式消费/核验本版：

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/consume_paragraph_cpt.py --manifest data/processed/paragraph-cpt/pmc-paragraph-license-recovery-20261105-01/manifest.json --batch-size 32
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/recover_paragraph_licenses.py verify --manifest data/processed/paragraph-cpt/pmc-paragraph-license-recovery-20261105-01/manifest.json
```

重建使用`recover_paragraph_licenses.py build --config configs/data/pmc-license-recovery-20261105-01.json --run-id 新的唯一运行编号`，不可覆盖已有目录。先构建及完整verify，再切换指针；`verify --activate`提供验证后原子激活。原06版仍可按其显式manifest加载，见[原批历史复现](paragraph-cpt.zh-CN.md)。

## 加工和用途范围

准确CC BY 2.0/2.5/3.0与CC0条款逐版本缓存，并结合官方训练署名指导；每篇仍重新核对原主许可、官方元数据/校验和、身份、例外与出处，未改原来源台账。当前仅放行本机download/index/train；distill、external_teacher、redistribute保持unknown。未知用途是本发布尚未放行，不能解释为所有CC许可证都禁止这些用途。

原有train来源族与765个评测保留族排除、完整body段落覆盖、长度/格式、源风险、媒体/二手范围、主题/声明及93条既有dev/test定义词面排除保持。原XML数学标记逐篇回放；主标题风险传播至全篇，其余节点按重叠隔离。新增候选520段数学风险隔离，4段精确重复关联；不猜改数字/单位，不将未发布重复代表重新加入训练。行政前缀复查的1个命中实际是研究局限陈述，保留其方法与限制，未过度删除。

实际保留全部旧记录、逐篇回放所有新增目标、完整导出/物理索引、当前CPU加载、API/浏览器下载和回滚均已核验。950项软件测试通过；不是事实正确率、数学语义召回、独立Hit@5或训练效果。模型tokenizer/packing尚未锁定，字符上限不能说成token上限，没有执行模型训练。

数据类型为源文继续预训练text。新增20,181段不能算20,181条教师蒸馏，正式R3仍0；也不能与旧窗口相加计百万R1。55组定义问答和11,408条阅读资料有独立入口及用途。正式R1–R4、领域金标、数学/农业事实及语义去重召回仍未完成。

原件、数据、索引、许可HTML和截图保存在受控本地；只克隆Git不能恢复全部材料。完整大manifest/50MB原始登记清单按`external-artifacts.json`的bytes/mtime/SHA与受控迁移方法恢复，不拆分或改写归档。报告见[本轮交付](../research/source-recovery-20261105-01/progress.md)。
