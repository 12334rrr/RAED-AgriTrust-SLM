# 2026-12-09 WorkBuddy：仓库文件导航与下载数据快速上手

## 用户可见请求（原话）

“整理仓库的全部的文件要求清晰明确用户看了知道如何快速上手下载数据”

## AI 摘要与范围

把“仓库文件如何组织、新用户如何最快下载数据”整理成可直接照做的文档入口，并让启动脚本支持一步直达下载中心。本轮只改文档与启动脚本参数；不移动 `data/` 数据产物，不改正式资格、教师门禁或下载后端的数据校验逻辑。

## 关键决策

1. 遵守根目录白名单：不新增根目录 Markdown，新指南放在 `docs/guides/quickstart-data-download.zh-CN.md`，从 `README.md` 与 `docs/README.md` 顶部链接。
2. 指南先讲“四步上手”，再给仓库文件地图、命令行下载、常见问题和验证命令；真实数量与大小以页面实时清单为准，不在文档写死。
3. 给 `scripts/start_frontend_anaconda.sh` 增加 `--download`：启动后直接打开 `http://127.0.0.1:8767/download`；仍保持 loopback、只读、不上传。
4. 数据边界照旧写明：单独克隆仓库不会自动带来 `data/`；下载的是经绑定校验的冻结发布视图；正式 R1–R4 合格数仍为 0，用途不同不相加。
5. `data/` 与 `docs/research/full-unification/` 数据产物不“整理”到根目录，也不进入 Git 提交脚本。

## 变更清单（代码 / 文档 / 脚本）

新增：
- `docs/guides/quickstart-data-download.zh-CN.md`（134 行）：四步上手、六个数据集用途表、页面操作、curl 下载、脚本参数、仓库文件地图、故障排查、验证命令与验收边界。

修改：
- `README.md`：顶部新增“新用户快速上手：下载数据”；快速运行区把 `start_frontend_anaconda.sh --download` 列为推荐入口，同时保留通用看板脚本。
- `docs/README.md`：文档中心新增“新用户快速上手”入口。
- `docs/data/download-center.zh-CN.md`：链接快速上手指南，加入 `--download` 用法。
- `docs/guides/project-reference.md`：历史详细参考开头导向新指南。
- `scripts/start_frontend_anaconda.sh`：新增 `--download` 参数与 `OPEN_DOWNLOAD/OPEN_URL`，帮助文本、前台提示和浏览器打开目标同步更新；`--no-open` 仍可抑制打开浏览器。

数据变更：无。未新增、移动、删除任何 `data/` 数据产物或 manifest。

## 实际命令与检查结果

### 文档与脚本检查
- `bash -n scripts/start_frontend_anaconda.sh`：通过。
- `bash scripts/start_frontend_anaconda.sh --help`：正确显示新增 `--download` 及原有参数。
- 本地 Markdown 链接扫描（5 个相关文档）：`checked_links=157 missing=0`。
- `git diff --check`：通过。
- 改动汇总：5 个已跟踪文件 38 insertions / 5 deletions，另新增 1 个指南文件（134 行）。

### 下载中心端到端 HTTP 检查（现有服务，端口 8767）
| 路径 | 状态 | 结果 |
|---|---:|---|
| `/download` | 200 | 3342 bytes |
| `/download.js` | 200 | 7321 bytes |
| `/download.css` | 200 | 3675 bytes |
| `/api/info` | 200 | 121 bytes |
| `/api/download-catalog` | 200 | schema=download-center-v1，items=6，page_size=10 |
| `/api/download-sample?dataset=evidence_qa&after=0&limit=10` | 200 | total=97，rows=10，next_cursor=10 |
| `/api/download-limited?dataset=evidence_qa&limit=5` | 200 | 11178 bytes |
| `/api/download-file?dataset=evidence_qa` | 200 | 227301 bytes |

### 测试
- 下载中心契约：`python -m unittest tests.test_download_center -v` → `Ran 5 tests ... OK`。
- 完整回归：`python -m unittest discover -s tests -q` → `Ran 1106 tests ... FAILED (failures=1, errors=7, skipped=5)`。日志保存在 `data/interim/quickstart-navigation-20261209-01/_tests-full.log`（本机数据目录，不进 Git）。
  - 7 errors：`test_wiki_sections` 的 7 项因当前 conda 环境缺少 `mwparserfromhell`（`ModuleNotFoundError`）。
  - 1 failure：`test_text.CjkBigramTokenizerTests.test_no_third_party_import_is_pulled_in` 发现 `numpy` 已在 `sys.modules`；由同轮其它测试先导入第三方包导致，与本轮文档/脚本改动无关。
  - 首次完整测试调用显式传 `-t` 导致 discovery 拒绝导入，已按项目文档方式重跑；这不是代码测试失败。

## 限制与下一步

- 本轮没有安装 `mwparserfromhell`、没有调整测试导入隔离；这属于环境/依赖问题，应单独决策后处理，不在“文件导航与快速上手”范围内。
- 页面“一键下载全部”会触发约 14.5 GB 的多个文件；指南已提示按数据集或行数限量下载。
- 下一步若用户要继续整理仓库，可先运行环境依赖补齐，再复跑完整回归；数据准备与正式验收状态仍需看 `docs/data/continuous-preparation-pipeline.zh-CN.md` 和 `prompts/DATA_REMEDIATION_AND_ACCEPTANCE.zh-CN.md`。
