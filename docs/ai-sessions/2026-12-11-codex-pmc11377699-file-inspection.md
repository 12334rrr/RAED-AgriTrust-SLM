# 核对 PMC11377699.1 原始文件的内容

用户原话「data/raw/external/pmc/agris-pmc-originals-20261203-p01/metadata/PMC11377699.1.json  只有路径分有暗示数据是什么字呢吗查看」。摘要为查看这份本机 JSON 实际存了什么，以及通过哪个入口可读论文正文。

- 基线 `c41626b`。以 `stat`、Python `json.loads` 和 SHA-256 核对原件，实物 1,211 字节，SHA-256 `0df87384b2f9771af5566cd838a685d0921ed4ad4544c31f4aa5742df53421cb`，与 `configs/acquisition/pmc-frozen-20261211/objects.tsv` 的对象项一致。PMC11377699 第 1 版，PMID `39237563`，DOI `10.1038/s41598-024-71157-0`，载于 2024 年 Scientific Reports 14:20709。文件包含论文题录、许可记录和 XML、PDF、正文及媒体定位链接。 [PubMed 题录](https://pubmed.ncbi.nlm.nih.gov/39237563/) · [期刊全文](https://www.nature.com/articles/s41598-024-71157-0)
- 用回环 `/api/raw/detail` 和 `/api/raw/preview` 核实当前详情页的权限状态，前者显示 `previewable=false`，后者拒绝返回预览。该文件登记的 `license_code` 为 `CC BY-NC-ND`，当前 PMC 源字段展示清单的许可范围为 CC BY 或 CC0。已通过 `open -t` 在本机编辑器打开用户指定的 JSON。直接交付题录信息和期刊全文入口。
