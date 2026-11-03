# ADI表损坏修复与安全隔离

2026-11-03，基线1f963da，起点工作区干净；总目标R1–R9继续active。当前活动知识仍1,011,583工程片段；本轮新增正式R1/R3/R4均0，无新R2或模型指标。

## 实际发现与处理

原件data/raw/standards/aqsc/NYT2874-2025_pesticide_ADI.pdf，17页，SHA d12a72c7fef92bf1088f00a480ffe80fda8639d5666acef8d6425e2aadba2077。表在PDF第4–17页，源序号连续1–654。

旧640行JSONL不是仅有字符乱码：丢失序号与名称中的全角数字，连字符被编码为Ｇ，另有汉字以37×39位图嵌入而非文本。造成中文名称与英文名称错配。更严重的旧行47/420/455把序号当作ADI数值，并误把下一行中文名称拼进当前行：

| 原序号 | 旧ADI字段 | 新候选原格值 | 新原格中文名称 | PDF页 |
|---|---|---|---|---|
| 47 | 47 | 0.005 | 苯醚菌酯 | 5 |
| 420 | 420 | 0.058 | 哌虫啶 | 12 |
| 455 | 455 | 0.00011 | 噻森铜 | 13 |

上述三处已通过本轮渲染逐格视觉核对（AI视觉检查，不冒称领域专家）。这不是农田施用剂量；单位是mg/kg bw，仅反映该原件ADI表内容，不据此宣称标准当前有效或给出健康建议。

新增adi_repair.py按PDF绘图网格的五列与逐字位置恢复，保留每格pdf_page、PDF点坐标、原始glyph/font、图像SHA和解码表版本。数字全角折叠，已观察的特定连字符/小数点编码按渲染映射；不泛化为任意PDF修复。字体下降部如g/p的垂直偏移不改变字母顺序；意外网格、多行格、数值异常、未审图片数值和缺序号均失败，不猜测。

新版本实际654行，638行待逐项数值视觉复核，16行中文含位图而name_cn=null（另存文本部分与图像坐标），待罕用汉字Unicode判定。保留英文紧凑串，未凭词典补英文单词空格。输出在data/processed/adi-repair/adi-repair-20261103-01/adi_candidates.jsonl，所有formal_R1/field_dose_eligible为false。原PDF和旧JSONL未覆盖，原始登记的bytes/mtime/hash不变。

独立线性文本算法逐项核对654个数值，差异0；同序号新旧数值差异3（上表）。两算法共享pypdf文本引擎和ToUnicode，不能当成独立视觉/专家审核。另实际渲染审查PDF页4、5、12、13、17及嵌入字图像；未完成剩余各页逐格全量视觉审核，不宣称654条金标完成。

16个位图行：79、142、162–170、259、277、301、618、619。图像解码内容SHA为bfd84a8c754df3006fc05a76ea1d67bffdfea2add9495a9f02aae19bb44b84f2，精确码位未由AI猜定；保留原件像素即可继续复核。

## 消费与验证

旧query_knowledge.py会将损坏表作为知识演示直接加载，本轮已移除此通道；加入回归测试证明原始坏表即使存在也不会被默认检索。新query_adi_candidates.py只提供显式候选复核，输出待审状态、单位和原件坐标，核验文件及行hash；不会注入主活动知识索引。

实际命令：

```bash
# 此抽取命令使用已审查的pypdf 6.10.0隔离运行时
/Users/wangchunbo/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 scripts/repair_adi_table.py --pdf data/raw/standards/aqsc/NYT2874-2025_pesticide_ADI.pdf --output data/processed/adi-repair/adi-repair-20261103-02 --sha256 d12a72c7fef92bf1088f00a480ffe80fda8639d5666acef8d6425e2aadba2077
# 本轮先直接调用recover输出01，再运行上述CLI输出02；两版候选字节SHA一致，重跑另取新ID。
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/query_adi_candidates.py --release data/processed/adi-repair/adi-repair-20261103-01 --seq 1
/Users/wangchunbo/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 data/interim/adi-repair-20261103-01/_independent_numeric.py
PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests -v
```

两新增命令--help已运行；query真实返回序号1原格为1-甲基环丙烯/0.0009的候选，带原格坐标。6项定向测试通过；完整743测试通过。底层使用本项目此前审查的pypdf6.10.0和Poppler26.05.0，无安装或引入新库。使用pdf skill仅进行原件读取/渲染，未新建或编辑PDF，未执行其PDF写作标记。临时文件遵循本项目政策放data/interim/adi-repair-20261103-01/_*，不使用技能建议的根tmp/output目录。

探针曾误用fallback目录（该二进制实际在override），纠正后渲染成功；首次独立数字解析误把正文节号当表行，改为仅在表头后解析，再逐项通过。失败保留日志/探针，不包装成首次即成功。

## 未完成与接续

ADI是长期膳食暴露参考，不能补农药田间剂量、登记有效性、PHI。仍需全部数值逐项视觉核验、16行字形判定、逐用途权利证据与标准版本核实；有效登记/标签补全另行推进。当前不是654条合格R1或新增可答农药题。无新原件下载，原始看板清单不修改；新版候选可通过上述CLI复核，尚未接入看板候选解析详情。预算0、教师请求0；旧证据不删除。下一步将隔离原因及原件查看接入数据质量视图，并继续语言整改与正式训练管线。
