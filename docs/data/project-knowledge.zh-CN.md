# 从下载原件构建项目知识库

## 在 8767 盘点和清洗 ZIP

打开「研究与加工 → 项目知识库」。下载页的「清洗已下载的 ZIP」也可直达。 [打开项目知识库](http://127.0.0.1:8767/#workbench/project-knowledge)

1. 在「清洗进度」点击「盘点 ZIP」，再到「ZIP 清单」查看成员格式和清洗登记状态。可按来源和状态筛选，也可保存盘点清单。盘点读取归档目录，校验原件与正文读取发生在构建中。
2. 点击「清洗 ZIP 并发布」。页面显示文件处理数量、当前 CSV 成员、读取字节与行数，以及构建索引、校验和发布阶段。有解析失败、版本变化或缺件时，任务结果会列出对应对象。页面刷新后可重新读取正在运行的任务。现有已发布版本在新版本就绪前仍可查询。
3. 点击「知识库查询」查看按登记方案生成的统计和食品成分。PMC 可用「准备 PMC 正文」单独运行，任务显示论文数和候选段落数；候选需完成文献拆分核验后才能用于检索发布。

同一套脚本也可用 `python scripts/prepare_project_knowledge.py audit-archives` 生成本机 ZIP 清单。任务进度、盘点结果和后台日志位于 `data/interim/project-knowledge/`。网页只启动登记的任务类型。

## 命令行构建

在仓库根目录运行以下命令。输入来自现有下载页登记的冻结版原件，构建在本机执行。`--run-id` 为新发布使用的版本名。

```bash
python scripts/prepare_project_knowledge.py build --run-id agriculture-20261212-02
python scripts/prepare_project_knowledge.py verify
python scripts/prepare_project_knowledge.py query apples
python scripts/prepare_project_knowledge.py statistics RL --area Afghanistan --item 'Country area' --year 1961
python scripts/prepare_project_knowledge.py food 2003590
```

运行 `build` 前，可在下载页查找 `faostat-20261024` 与 `usda-fdc-foundation-20261212`。构建检查原件字节和 SHA-256，对缺失或版本不符的已登记对象留下缺口记录。成功构建后原子切换当前版本，前端刷新即可使用。 [项目知识库](http://127.0.0.1:8767/#workbench/project-knowledge)

- `data/processed/project-knowledge/<run-id>/knowledge.jsonl` 和 `index/` 提供检索条目及物理 BM25 索引。应用可用 `raed_agritrust.project_knowledge.Knowledge` 的 `query`、`statistics`、`food` 方法加载结果，HTTP 入口为 `/api/project-knowledge`。
- `faostat-*.sqlite` 提供结构化精确查询，保留原始数值文本、单位、年份、标记、CSV 成员及逻辑记录号。`reference.sqlite` 提供 USDA 成分。默认搜索当前食品版本，历史版本可用 `food --edition` 定位。数据中的原始数值与不确定标记随结果保留。 [FAO 使用条款](https://www.fao.org/contact-us/terms/db-terms-of-use/) · [USDA 官方数据](https://fdc.nal.usda.gov/download-datasets/)
- `inventory.jsonl` 对本机原始目录逐文件记录处理状态，`manifest.json` 绑定实际输入版本和输出 SHA-256。统计观测与文本检索条目各有分母，统计观测不可作为正式 R1 片段计数。

## 准备文献正文

```bash
python scripts/prepare_project_knowledge.py prepare-documents --run-id pmc-20261212-01
```

该命令复用 PMC 冻结清单，逐件核验 JATS 与配套元数据、原件哈希、版本、撤稿和主许可，保留清洗后的叙述段落及 XPath。表格、媒体、混合权利或规则命中的风险段落不进入这个正文出口。每件处理决定与段落清单位于 `data/processed/project-documents/<run-id>/`。正文候选仍须绑定评测保留来源和文献组拆分才能进入项目检索。

首版发布用途为本机阅读、引文查找和检索。训练与蒸馏仍按项目各自的用途审核与数据拆分执行。未纳入适配或尚待确认的来源可从清单定位，原件保留在本机。
