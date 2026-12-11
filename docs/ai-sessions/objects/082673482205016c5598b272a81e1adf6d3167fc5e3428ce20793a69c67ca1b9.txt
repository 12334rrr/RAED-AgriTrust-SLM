# 在 8767 原看板中读取指定 PMC 原件

用户原话「我想在前端系统里面看早就说清楚了 这些数据用于项目知识库以及后训练必须要完整可用」。沿上一轮指定的 `PMC11377699.1` 对照源站、补齐论文原件、恢复前端阅读并显示下游资格。

## 原件、用途与定位

- 基线 `c4458da`，功能提交 `f006b07`。核验并登记本机 JSON 1,211 字节、PDF 1,693,282 字节（17 页）、JATS XML 225,004 字节。论文 PDF 与 JATS 从题录所列 PMC S3 官方地址取得。两个 MD5 与原题录相符，SHA-256、字节数与原格式均通过采集工作流复算，三件共 1,919,497 字节。XML 的 PMCID、版本及 DOI 与题录一致，含 9 个表结构和 4 个图声明，许可证链接为 CC BY-NC-ND 4.0。 [PMC 公开获取说明](https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/) · [期刊全文与数据可用性声明](https://www.nature.com/articles/s41598-024-71157-0) · [许可文本](https://creativecommons.org/licenses/by-nc-nd/4.0/)
- 从原看板「原始文件与快照」点题录可展开完整 JSON，打开同一详情内嵌的原版 PDF，或完整读取原 JATS。用途提示引用登记的 `index`、`train`。本次用途批准范围为原件的本机非商业查阅，索引、训练及其他下游状态仍为 `unknown`。登记计划含版本、三件哈希和源链接，独立于旧库存恢复基线。
- 论文的数据可用性说明只指向 CassavaBase。按 PMCID、DOI、作者及试验线索查询公开目录，没有可靠关联到逐地逐季的试验数据版本和用途许可。该缺口跟踪在题录页面，通过数据仓库入口继续核对。 [CassavaBase](https://www.cassavabase.org/)

## 验证

- 以 `scripts/download_pipeline_source.py --source pmc11377699-reading-20261212 --report data/interim/dashboard-pmc-view-20261212/_verification.json` 对已下载的三件原件验证并登记。旧基线 `restore-all --dry-run` 仍输出 2,860 个对象。
- 在已启动的 8767 使用 Chrome 查看本机真实题录、完整 JSON、PDF 17 页的内嵌阅读、完整 JATS XML、用途提醒及指定来源的下载区。桌面和 390 像素视口通过，浏览器无未捕获的脚本异常。浏览器截图和核对日志留在 `data/interim/dashboard-pmc-view-20261212/`。
- 真正的 Git 克隆中运行 `python -S -m unittest discover -s tests -v`，使用锁定的隔离可选依赖目录，1,136 项中 1,118 项通过、18 项跳过。JS 语法和 Git 差异检查通过。原件与本机登记存于忽略目录，既有用户 Git 状态前后一致。
