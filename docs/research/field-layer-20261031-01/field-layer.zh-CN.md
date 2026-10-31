# R1 上下文字段层审计（自动生成）

运行标识：`field-layer-20261031-01`　模式：`full`　状态：`complete`
词表版本：`field-lexicon-v1`　层版本：`r1-context-field-layer-v1`

## 一 做了什么

对活动索引中的每一个片段（不去重、不改写、不重排）补齐五类上下文口径：作物、地区、生育期、时效、适用条件。原语料中这五个字段对全部片段都是字面 `null`，“没有提到”与“无法判断”混在一起；本层把两者分开，并给每个已填值留下原文证据片段与字符位置。

覆盖片段总数：**1,011,583**。语言字段沿用片段自带声明值，本层只做脚本一致性核对，不重新判定语种。

## 二 覆盖率

| 字段 | 已填 | 覆盖率 | 显式空值原因 |
|---|---:|---:|---|
| `applicable_conditions` | 161,701 | 16.0% | `no_lexicon_match`=847,818、`unsupported_language`=2,064 |
| `crop` | 356,639 | 35.3% | `no_lexicon_match`=652,880、`unsupported_language`=2,064 |
| `growth_stage` | 149,856 | 14.8% | `no_lexicon_match`=859,663、`unsupported_language`=2,064 |
| `region` | 233,341 | 23.1% | `no_lexicon_match`=776,178、`unsupported_language`=2,064 |
| `validity` | 268,539 | 26.5% | `no_temporal_anchor`=740,980、`unsupported_language`=2,064 |

同时具作物与地区：**82,207**；再加生育期：**17,797**。这组数字是“能直接用于按作物—地区检索与分层评测”的片段量，明显小于 100 万，差额是显式缺失，不是被隐藏的合格量。

## 三 空值口径

| 原因码 | 含义 |
|---|---|
| `no_lexicon_match` | 片段可读，但闭词表中没有命中，视为“未提到” |
| `no_temporal_anchor` | 片段未写出任何年份，不把采集日期当作农艺时效 |
| `unsupported_language` | 脚本（西里尔、阿拉伯等）不在闭词表可读范围内，属“无法判断”而非“未提到” |

## 四 语言分层（前 20）

| 声明语言 | 片段 | 词表可读 | 作物命中 | 地区命中 |
|---|---:|---:|---:|---:|
| `en` | 802,598 | 800,534 | 287,632 | 223,220 |
| `zh` | 208,985 | 208,985 | 69,007 | 10,121 |

脚本分布：`arabic`=138、`cjk`=211,597、`cyrillic`=1,926、`latin`=797,921、`none`=1

声明语言与实际脚本冲突：**4,696** 条（`en→arabic`=138、`en→cjk`=2,622、`en→cyrillic`=1,926、`zh→latin`=10）。这类片段被记为 `unsupported_language`，属“本层读不了”，不是“没提到作物”；它同时是上游语料的语种声明缺陷，需在采集侧修复。

## 五 来源族分层

| 来源族（批次） | 片段 | 作物 | 地区 | 生育期 | 年份 |
|---|---:|---:|---:|---:|---:|
| `global-agris-access-boundary-20261028-index` | 13,177 | 3,825 | 4,303 | 2,402 | 2,667 |
| `global-agris-calibration-boundary-20261028-index` | 10 | 1 | 2 | 1 | 2 |
| `global-agris-current-boundary-20261028-index` | 39,285 | 14,026 | 13,031 | 7,918 | 11,868 |
| `global-agris-full-boundary-20261028-index` | 278,410 | 104,806 | 92,112 | 47,610 | 69,028 |
| `global-legacy-boundary-20261028-index` | 225,819 | 74,795 | 16,195 | 31,473 | 7,362 |
| `global-pmc-20261024-01-licensed-v2-index` | 16,571 | 9,154 | 2,433 | 3,136 | 6,632 |
| `global-pmc-20261024-02-licensed-v2-index` | 10,453 | 6,682 | 1,443 | 1,656 | 1,265 |
| `global-pmc-20261024-03-licensed-v2-index` | 342 | 234 | 35 | 70 | 102 |
| `global-pmc-broad-20261024-02-licensed-v2-index` | 1,820 | 620 | 359 | 139 | 285 |
| `global-pmc-broad-20261024-09-licensed-v2c-index` | 14,528 | 4,359 | 3,263 | 1,508 | 4,139 |
| `global-pmc-broad-20261024-10-licensed-v2-index` | 15,155 | 4,488 | 3,573 | 1,930 | 4,039 |
| `global-pmc-broad-20261024-11-licensed-v2-index` | 13,161 | 4,333 | 2,996 | 1,834 | 4,153 |
| `global-pmc-broad-20261024-12-body-v2-licensed-v2-index` | 13,802 | 3,957 | 3,693 | 1,574 | 4,718 |
| `global-pmc-continuation-20261027-02-licensed-v2-index` | 12,155 | 3,240 | 2,755 | 1,391 | 5,168 |
| `global-pmc-continuation-20261027-03-licensed-v2-index` | 13,185 | 4,080 | 3,194 | 1,744 | 4,983 |
| `global-pmc-continuation-20261027-04-licensed-v2-index` | 13,776 | 4,213 | 3,354 | 1,821 | 5,224 |
| `global-pmc-continuation-20261027-05-licensed-v2-index` | 14,172 | 4,439 | 3,142 | 1,757 | 5,385 |
| `global-pmc-continuation-20261027-06-licensed-v2-index` | 14,691 | 4,696 | 3,233 | 1,638 | 5,679 |
| `global-pmc-continuation-20261027-07-licensed-v2-index` | 14,919 | 4,435 | 3,691 | 1,727 | 5,707 |
| `global-pmc-continuation-20261027-08-licensed-v2-index` | 3,340 | 982 | 751 | 422 | 1,117 |
| `global-pmc-continuation-20261027-09-licensed-v2-index` | 15,853 | 5,790 | 3,385 | 2,329 | 6,598 |
| `global-pmc-continuation-20261027-10-licensed-v2-index` | 10,354 | 3,566 | 2,525 | 1,501 | 4,300 |
| `global-pmc-continuation-20261027-11-licensed-v2-index` | 14,505 | 4,831 | 3,206 | 1,721 | 6,653 |
| `global-pmc-continuation-20261027-12-licensed-v2-index` | 15,970 | 5,520 | 3,615 | 2,355 | 6,856 |
| `global-pmc-continuation-20261027-13-licensed-v2-index` | 15,633 | 4,892 | 3,933 | 1,949 | 6,245 |
| `global-pmc-continuation-20261027-14-licensed-v2-index` | 8,612 | 3,145 | 2,099 | 1,313 | 4,000 |
| `global-pmc-continuation-20261027-15-licensed-v2-index` | 15,406 | 5,767 | 3,720 | 2,412 | 6,845 |
| `global-pmc-continuation-20261027-16-licensed-v2-index` | 11,516 | 4,239 | 2,813 | 1,655 | 3,935 |
| `global-pmc-continuation-20261027-17-licensed-v2-index` | 14,325 | 5,256 | 3,505 | 2,103 | 6,331 |
| `global-pmc-continuation-20261027-18-licensed-v2-index` | 14,210 | 4,593 | 3,588 | 1,527 | 6,298 |
| `global-pmc-continuation-20261027-19-licensed-v2-index` | 14,585 | 5,201 | 3,461 | 1,890 | 5,884 |
| `global-pmc-continuation20-licensed-20261030-index` | 16,117 | 6,151 | 3,778 | 2,217 | 7,231 |
| `global-pmc-continuation21-licensed-20261030-index` | 15,342 | 5,385 | 3,697 | 2,001 | 6,743 |
| `global-pmc-continuation22-licensed-recovery-20261030-index` | 13,703 | 4,797 | 3,494 | 1,850 | 5,928 |
| `global-pmc-continuation23-licensed-20261030-index` | 14,970 | 5,441 | 3,543 | 2,035 | 6,467 |
| `global-pmc-continuation24-scope-20261030-index` | 15,190 | 4,933 | 3,297 | 1,895 | 6,886 |
| `global-pmc-continuation25-scope-20261030-index` | 15,804 | 5,681 | 3,887 | 2,040 | 6,216 |
| `global-pmc-continuation26-scope-20261031-index` | 14,158 | 5,127 | 3,668 | 1,701 | 4,915 |
| `global-pmc-south-priority-20261027-02-licensed-v2-index` | 14,960 | 5,329 | 4,240 | 2,564 | 5,613 |
| `global-wave01-20261024-index` | 111 | 56 | 16 | 24 | 59 |
| `global-wiki-selected-prose-v3-20261030-index` | 11,488 | 3,574 | 4,313 | 1,023 | 5,013 |

## 六 方法边界（必须与数字一起读）

- **闭词表**：命中即记录，未命中即显式缺失。词表不扩充，覆盖率不会凭抽取技巧提高。
- **不做跨片段继承**：父文档出现过的作物不会扩散到同文档其他片段，否则一次提及会被算成全文证据。
- **不做主体判定**：`crop` 记录的是“片段提到了该作物”，不是“该片段研究该作物”。证据片段与字符位置随值存储，供复核者逐条判断。
- **时效只取片段自述年份**：不取出版年、不取采集时间，避免把书目时间冒充农艺有效期。
- **不改变 R1 的计数**：本层不新增也不删除任何片段，100 万量级不变；变化的是缺失从“不可见”变成“可统计”。
- **偏移坐标系**：匹配在 NFKC 归一化文本上进行（全角数字与兼容字形按 ASCII 处理），因此 `evidence` 的字符位置是归一化文本内坐标，payload 用 `text_coordinate_system` 显式声明，同时给出 `raw_chars` 与 `chars`。复核时先做同一归一化，再比对偏移。

## 七 复现

```bash
PYTHONPATH=src python scripts/build_field_layer.py --run-id field-layer-20261031-01
```

输入绑定：

```json
{
  "audit_path": "docs/research/selected-41-20261031-01/scope-view-independent-audit.json",
  "audit_sha256": "1dca0872e9db4b6fbbd612ddf7a9dcb357b0f900385fbadd9e06f9b15c51560c",
  "consumption_path": "data/manifests/global-selected-41-scope-20261031-index/consumption.json",
  "consumption_sha256": "6f9b8b6fa6f1f1834e569c2929784f1bc231f003f4799843dd54677602bf368a",
  "index_run_id": "global-selected-41-scope-20261031-index",
  "pointer_path": "data/manifests/active-consolidated-index.json",
  "pointer_sha256": "c45169d195cd0fef908b7631bb7b3d434a420b52b824c34b24b8fd22879cdc98"
}
```

产物：`data/processed/field-layer/<run-id>/fields.sqlite`，逐片段一行，`payload` 为 zlib 压缩的 JSON，含 `values` / `evidence`（原文表面串与起始字符）/ `null_reason`。

自查：按步长 97 抽样 400 行复算，不一致 0 行。

