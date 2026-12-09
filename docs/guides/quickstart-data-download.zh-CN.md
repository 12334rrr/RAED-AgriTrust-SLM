# 快速上手：启动仓库并下载数据

这份文档面向第一次接手本仓库的人。照下面四步做即可在本机打开数据看板、查看数据集大小并下载；不需要先理解全部研究背景。

> **先说边界**：本仓库保存代码、配置、文档与会话证据；真实数据默认只在本机 `data/` 下，单独克隆仓库不会自动带来数据。页面上的数据是经过活动指针、SHA-256/字节/mtime 绑定校验的冻结发布视图。下载“可用数据”不等于 R1–R4 正式达标；当前正式合格数仍为 0。

## 一、最快启动（推荐）

前置条件：已安装 Anaconda/Miniconda，并已在本机恢复项目数据。若环境不存在，先在项目根目录执行一次：

```bash
conda env create -f infra/environments/macos-reproduction-minimal.yml
```

之后每次使用只需：

```bash
cd /path/to/RAED-AgriTrust-SLM
bash scripts/start_frontend_anaconda.sh --download
```

脚本会自动定位 conda 环境 `raed-agritrust-migration`、停止本脚本在 8767 端口启动的旧服务、启动只读看板，并直接打开下载中心。服务只监听 `127.0.0.1`，**不会上传任何数据**。

如果浏览器没有自动打开，手动访问：<http://127.0.0.1:8767/download>

## 二、立即下载：页面上的四个动作

进入下载中心后，每张数据集卡片都会先显示**名称、真实字节数、记录数、说明和用途**，再提供操作：

| 想做什么 | 在页面上怎么做 |
|---|---|
| 先看看数据长什么样 | 点“浏览样例”，弹窗每页固定 10 条，可上一页/下一页 |
| 下载一个数据集的全部内容 | 点该卡片上的“下载全部” |
| 只要前 N 条 | 在卡片输入框填写 1 至该数据集记录数之间的数量，点“下载所选数量” |
| 一次性拿到全部数据集 | 点顶部“一键下载全部数据集”，确认汇总大小后浏览器会连续触发多个下载 |

文件按 NDJSON 行流式写出，不会整份读入内存。单次限量下载上限为 2,000,000 行；超过上限请走“下载全部”。

当前页面提供六类数据集，用途不同、**数量不能相加**：

| 数据集 ID | 名称 | 用途 |
|---|---|---|
| `library` | 本地农业资料库 | 本机阅读、引用、检索 |
| `text_training` | 完整农业正文训练 | 本机继续预训练 |
| `evidence_qa` | 定义证据问答 SFT | 本机证据使用 SFT |
| `r1_qualification` | R1 任务书口径资格原文 | 机器规则资格，非正式合格 |
| `data_foundation` | 逐用途数据交付 | 逐用途本机交付 |
| `expert_review` | 农业专家送审包 | 专家送审，评审区为空 |

真实数量和大小以页面实时清单为准，不在文档中写死，避免发布版本切换后产生误导。

## 三、可选：命令行下载

服务启动后也可直接用本机 `curl`：

```bash
# 查看实时清单（名称、字节数、记录数、可用性）
curl -fsS 'http://127.0.0.1:8767/api/download-catalog'

# 下载某数据集的完整冻结导出文件
curl -OJ 'http://127.0.0.1:8767/api/download-file?dataset=evidence_qa'

# 只下载前 N 行
curl -OJ 'http://127.0.0.1:8767/api/download-limited?dataset=evidence_qa&limit=100'

# 浏览样例，每页最多 10 条
curl -fsS 'http://127.0.0.1:8767/api/download-sample?dataset=library&after=0&limit=10'
```

`-OJ` 会使用服务端 `Content-Disposition` 中的文件名保存。页面和接口都只提供本机 GET 访问，POST 会被拒绝。

## 四、启动脚本怎么选

| 命令 | 适用场景 |
|---|---|
| `bash scripts/start_frontend_anaconda.sh --download` | **新用户首选**；启动后直接打开下载中心 |
| `bash scripts/start_frontend_anaconda.sh` | 启动后打开看板首页，再点顶栏“数据下载中心” |
| `bash scripts/start_frontend_anaconda.sh --port 8790 --no-open` | 8767 被占用，或不需要自动打开浏览器 |
| `bash scripts/start_frontend_anaconda.sh --foreground` | 前台运行，按 Ctrl+C 停止 |
| `bash scripts/start_frontend_anaconda.sh --stop` | 只停止 8767 上由本脚本启动的本项目服务 |
| `bash scripts/start_data_dashboard.sh --port 8767` | 已激活 conda 环境时的通用启动入口，默认端口是 8765，需显式传 `--port 8767` |

常见问题：

- **提示找不到 conda 环境**：先执行上面的 `conda env create ...`，不要改用系统 Python 绕过检查。
- **端口被占用**：用 `--port 8790` 换端口，或先 `--stop` 停止本项目旧服务；占用方不是本项目时脚本不会误杀。
- **某数据集显示 unavailable**：说明对应冻结视图未通过绑定校验。查看日志 `data/interim/data-preparation-pipeline-20261118-03/_frontend-8767.log`，不要绕过校验返回未核验候选。
- **一键下载体积很大**：当前六项合计约 14.5 GB；网络或磁盘紧张时优先用“下载所选数量”。

## 五、仓库文件地图

根目录保持精简，新增 Markdown 不应堆到根目录。用户只需要记住以下入口：

| 路径 | 这是什么 / 什么时候看 |
|---|---|
| `README.md` | 项目总入口；顶部有本指南链接和当前状态摘要 |
| `AGENTS.md`、`.claude/CLAUDE.md` | AI/人工协作规则；改代码或数据前必读 |
| `docs/README.md` | 文档中心；按主题找说明 |
| `docs/guides/quickstart-data-download.zh-CN.md` | 本指南；只关心启动和下载时看这里 |
| `docs/data/download-center.zh-CN.md` | 下载中心的字段、API、安全边界与复现命令 |
| `docs/data/usable-data.zh-CN.md` | 当前直接可用数据的范围说明 |
| `docs/data/compact-reproduction.zh-CN.md` | 换电脑后如何恢复本机数据的精简迁移指南 |
| `docs/requirements.md`、`docs/architecture.md` | R1–R9 验收口径与研究/系统架构 |
| `src/raed_agritrust/` | 系统实现；看板在 `dashboard/`，下载中心后端是 `dashboard/download_center.py` |
| `src/raed_agritrust/dashboard/static/` | 前端页面；下载中心为 `download.html/js/css` |
| `scripts/` | 启动、获取、审计与提交脚本；本项目常用脚本见上表 |
| `scripts/commit_and_push.sh` | 安全提交/推送；默认排除 `data/` 数据产物 |
| `configs/` | 管线配置与复现配置；重新处理应使用新 run id |
| `data/` | 真实数据、manifest、SQLite、JSONL 与原始材料；默认本机保留，不随 Git 分发 |
| `tests/` | 自动化测试；下载中心契约在 `tests/test_download_center.py` |
| `prompts/` | 研究与执行提示词；代表任务说明，不代表已经执行完成 |
| `infra/` | 环境与部署配置，含 Anaconda 最小环境定义 |
| `experiments/`、`outputs/` | 实验记录、本地运行产物和日志 |
| `docs/research/`、`docs/ai-sessions/` | 按日期/运行 ID 归档的研究结论与可见会话证据；历史数字按原文日期解释 |
| `.github/` | 贡献与安全说明；`docs/compliance/` 保存权利声明与依赖台账 |

`docs/research/full-unification/` 下的规范化产物和 `data/` 下的清单目录属于数据产物，按项目规则默认不进 Git，也不应被“整理文件”操作移动到根目录。

## 六、验证是否装好

```bash
cd /path/to/RAED-AgriTrust-SLM

# 语法检查启动脚本
bash -n scripts/start_frontend_anaconda.sh

# 下载中心契约测试
PYTHONPATH=src python -m unittest tests.test_download_center -v

# 会话与产物证据校验
PYTHONPATH=src python -m raed_agritrust.cli verify-all --root .
```

页面能打开、清单显示六项、样例每页 10 条、限量下载能保存文件，即可认为“快速上手下载数据”链路可用。后续数据整改与正式验收状态请看 `docs/data/continuous-preparation-pipeline.zh-CN.md` 与 `prompts/DATA_REMEDIATION_AND_ACCEPTANCE.zh-CN.md`。
