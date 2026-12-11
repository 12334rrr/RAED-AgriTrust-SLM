# 开题答辩看板验收记录

日期为 2026-12-11（北京时间）。基线为 `c9fbc9f`，功能验证版本为 `9285018`，发布分支为 `codex/defense-dashboard`。环境为 macOS arm64、Anaconda Python 3.13.9、Google Chrome 158.0.8127.108。验证在独立工作树、私有 SSH 检出和可丢弃测试目录完成。

## 干净克隆与真实原件

用私有 SSH 浅克隆交付分支，检查首次启动前无原始数据、旧下载队列和 `.env`。增量修复后快进到验证版本，将此前试验产物移到独立证据目录，再复验空库存和空队列。用 `bash scripts/start_frontend_anaconda.sh --foreground --no-open --port 8801` 启动。由 Chrome 打开首页，进入引导，设置数量、预估、提交，逐一打开按任务筛选的结果。启动与演示命令见[快速上手](quickstart-data-download.zh-CN.md)。

| 来源 | 推荐对象实测 | 预览与保存 |
|---|---:|---|
| PubMed Central | 1 个 JSON，741 B，SHA-256 `ac7e3c66fc440deb2b197875e58d9ee151fe710dcb358bff5c4a09e50902f5c6` | 校验 PMC 标识、版本、撤稿状态和许可门槛后，显示公开字段并导出字段 JSON。 [PMC 官方 AWS 文档](https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/) |
| CGIAR CGSpace | 1 个文本原件，3,857 B，SHA-256 `1b1ad322f8bcd1e163226513a0f715b0ee5ee5177c95af4d1e52d58f74769a59` | 以纯文本预览。逐项记录 `dcterms.license=CC-BY-4.0`，保存文件的 SHA-256 与原件一致。 [发布条目](https://cgspace.cgiar.org/items/623e55c2-3a35-4227-9fd8-c002904040e0) |
| GOV.UK | 1 个 CSV，884 B，SHA-256 `771b0e7a1fc674be03f320306707bf2795ddad523d2f7cfb490857dceb00ddd6` | 逐件核对政府发布页面及空白行政报表模板。原件 ANSI/CP1252 字节保持原样，表格仅展示标题及字段，保存字节与原件一致。 [官方指导及附件](https://www.gov.uk/guidance/european-maritime-and-fisheries-fund-emff-before-you-apply) · [GOV.UK 使用条款](https://www.gov.uk/help/terms-conditions) |

表中对象合计 3 个文件、5,482 字节、3 个来源、0 个归档，PMC 可浏览记录为 1 条。以相同设置再次预检时，预计新增量为 0 B、预计复用 3 件和 5,482 B。原件成功后登记为本机库存。历史库存恢复沿用冻结物理基线，报告可独立复跑。 [历史恢复覆盖](../data/raw-source-recovery-20261211.zh-CN.md)

## 扩展浏览器实测

在同一隔离检出另选六个来源，每源一个对象。浏览器在提交前明确显示两个长度未知对象的上下界与两个整包。各源尝试独立执行。

| 来源 | 浏览器落盘和展示结果 |
|---|---|
| FAOSTAT | 1 个 ZIP，33,190 B，原件按整包登记。 |
| HSE | 1 个历史登记 HTML，12,315 B，按评测侧用途管理。 |
| Figshare | 1 个当前 OAI ListSets XML，3,976 B，记录获取日期、格式和本机散列。 |
| ILRI | 1 个当前权利说明 HTML，114,168 B，记录获取日期、格式和本机散列。 |
| The Crop | 1 个固定提交 gzip 归档，1,736,859 B，来源登记有 130 个成员，原件保存为一个包。 |
| AGRIS | 固定对象回取 911,640 B，与登记长度 915,191 B 不符，未进入可用库存。 |

加上推荐样本，共有 8 个来源、8 个已校验文件、2 个压缩包、1 条可浏览 PMC 元数据，实际 1,905,990 字节。9 个任务的回执在服务重启前后完全一致。Figshare 和 ILRI 当前快照使用独立登记位置，旧版散列仍保留。并发登记采用可等待的操作系统文件锁，多个成功来源逐一追加扩展清单，取消或进程退出后锁由系统释放。

## 来源核查

当前执行入口来自统一注册表。浏览器只提交来源、格式、起始序号和数量。后端确定对象、计算预估、检查磁盘并签发十分钟有效的预估，再复核后开始。每源有自己的队列，归档整体保存，对象按落盘路径去重，冲突的版本需分批选择。格式与长度/散列按该对象登记校验。下载接收、缓存复用和归档成员各有自己的计量。

源站探测只使用公开请求。最新状态、方法、HTTP 和探测时点逐项见 [来源核查记录](../../configs/acquisition/dashboard-source-review.json)。HEAD 200 证明该对象入口可接触，完整内容仍以文件落盘与校验结果为准。保留了 12 月 10 日的原版冻结 GET 探测，与本次连接结果并列复查。浏览器仅在用户提交获取任务后由本机队列访问源站。

| 来源 | 现场口径 |
|---|---|
| PMC / Europe PMC | 推荐 PMC 对象已闭环。历史每日清单返回 404；Europe PMC 官方小查询从本机返回 503。 [Europe PMC REST 文档](https://europepmc.org/RestfulWebService) |
| AGRIS | 历史和当前登记批次对 HEAD 均返回 405，旧版回取曾有字节变化。每件按各版登记校验，优先试当前批次。 [FAO AGRIS 下载说明](https://www.fao.org/agris/download) |
| Wikimedia | 固定导出对象 HEAD 200。选择的是归档，解压成员不加到本机文件数。 [Wikimedia 数据导出](https://meta.wikimedia.org/wiki/Database_dumps) |
| CGSpace / ILRI | CGSpace 开放文献已闭环。ILRI 官方权限和许可说明可按当前网页获取，论文正文权限仍按具体项目核对。 [ILRI 权利与权限](https://www.ilri.org/rights-and-permissions) |
| GOV.UK / HSE | GOV.UK 报表模板已闭环，其他 GOV.UK 标为用途待核的原件仍按对应规定限制。HSE 登记与授权公告为历史/评测侧用途。 [HSE 登记入口](https://secure.pesticides.gov.uk/pestreg/ProdSearch.asp) |
| FAOSTAT / AGROVOC | 登记归档对象 HEAD 200；源版变化仍可能使固定哈希校验拒绝。 [FAOSTAT API](https://www.fao.org/faostat/en/docs/redoc-static.html) · [AGROVOC 获取说明](https://www.fao.org/agrovoc/access) |
| World Bank 指标与文档 | 本机无可用连接结果，保留官方入口和旧登记证据。 [文档 API](https://documents.worldbank.org/en/publication/documents-reports/api) |
| Figshare | 官方 OAI ListSets 的 GET 探测为 200，当前题录索引接入选择，展示权限依对象登记。 [Figshare API 文档](https://docs.figshare.com/v2/) |
| 国内公开农技、农药和标准 | 展示项目已发现的登记/索引入口和逐站检查记录。本机对 ICAMA 超时，国家标准公开目录、农技推广和农业农村部部分入口连接失败。权限未核定或缺少可验证对象时给出官方核查入口。 |
| 评测及其他来源 | 已登记 Hugging Face 和 Mxode 固定版，AgMMU、AgriEval、The Crop、LIVED 新接入已核对的官方提交外层归档。PEQQS 从本机返回 403，目录仍保留。压缩包成员暂不展开。 |

## 浏览器与异常场景

基线 390 px 时旧首页、旧下载和旧研究主界面的页面宽度实测为 432 px。旧答辩与原件页显示目录字符串。768、1280、1920 三组基线和页面导航均有截图及测量记录。新版首页、下载、浏览、研究资料和帮助在 360×800、390×844、768×1024、1280×800、1920×1080 下检查。Chrome 实际调整 125% 和 150% 后，1280×800 分别变成 1024、853 的 CSS 宽度，三个主页面的整体宽度均在视窗范围内。键盘焦点、Escape 关闭菜单和原件弹窗、已筛选任务入口和分页返回均实测。窄屏按卡片排版，CSV 表格只在预览容器内横向滚动。本机服务的外网代理和 Chrome 的外网域名解析均被阻断时，首页、下载、浏览和帮助仍可打开，页面资源请求均为本机地址。

隔离规模验证独立复算现有冻结 PMC 文件和登记的一致性，通过 5,200 个真实文件、5,200 条已许可公共元数据、1 个来源、0 个归档、8,083,202 字节。复制的是既有真原件，各自保留字节和时间指纹。Chrome 每页显示 24 条，跳到第 217 页后显示 16 条。按来源、格式和校验状态筛选仍为 5,200 条。搜索已知文件准确返回 1 条，并加载许可字段预览。该数字属于可浏览记录，课题正式合格口径保持独立。

访问检查确认未授权原件保存返回 400，未知文件返回 404，跨站请求返回 403。

测试夹具使用隔离目录、内存响应和可控的 HTTPS 请求入口。Chrome 验证 0 和小数不能通过数量校验，成功/404/错误散列同批返回部分成功（1/3），只显示 1 个入库文件。未知长度文件显示对象数和预计上限，取消留下 2 MiB 分片，刷新后可找到任务，重试再传输 4 MiB 并校验 6 MiB 的完整文件。重启夹具服务后复算保存的四份任务回执，已完成、已取消和部分成功状态及各自的对象、字节结果一致。重复提交返回同一个任务编号。空余磁盘为 0、预估过期和未登记输入由测试替身在后端实测拒绝，未填满实际磁盘。

## 路由与导航映射

| 基线页面或路由 | 原功能与新位置 |
|---|---|
| `/`、`/#overview` | 默认进入新「答辩总览」。旧首页书签转到 `/research#overview`，新「研究资料」保留链接。 |
| `/defense` | 新「答辩总览」。旧答辩快照移至 `/defense-legacy`，位于「历史版本维护」。 |
| `/#download`、`/raw#download` | 旧下载控制台仍可通过书签和历史维护入口访问。新「数据下载」为 `/get-data`，含预估和下载记录。 |
| `/raw`、`/raw?embedded=files` | 保留原始观测与嵌入接口。新「数据浏览」为 `/browse`。 |
| `/#knowledge`、`/#wiki`、`/#browse` | 保留当前统一语料、维基百科正文、快照与原始文件，位于「研究资料」→「语料与检索」，对应 `/research` 的同名锚点。 |
| `/#sources`、`/#acquisition`、`/acquisition`、`/#storage`、`/#gallery` | 保留来源与画像、获取进度、存储与运行、图表总览，位于「加工与交付」。 |
| `/#quality`、`/#acceptance`、`/#audit` 及既有别名 | 保留质量与用途、达标与校验，从「资格与评测」进入。 |
| `/library`、`/download`、`/quality-data`、`/training-data`、`/text-training`、`/data-foundation`、`/r1-qualification`、`/expert-review`、`/qualification` | 原路由与用途保留，统一从「研究资料」进入。加工取用按对应快照可用性打开。 |

新版的公开操作界面只显示文件名、发布来源、登记日期、任务号和中文错误。技术排查仍可在独立维护入口与本机日志执行。

## 证据与剩余范围

- 受控本机证据位于 `data/interim/defense-dashboard-20261211/`。含 `_baseline.json`、`_published/_after.json`、`_published/_extended.json`、`_zoom.json`、`_large-browser.json`、`_fixture-final-browser.json`、`_fixture-final-after-restart.json`、`_offline-browser.json`、前后对照 PNG、样本回执与保存文件 SHA-256。未将下载原件、浏览器运行状态和完整诊断日志提交到 Git。
- 回归采用 Python 3.13.9 隔离进程及项目已审核的 `mwparserfromhell 0.7.2`，避免站点包互相影响，运行 1,139 项，18 项跳过，其余通过。带既有完整第三方站点包的首次运行暴露了解析器未安装和一个共享进程导入测试受 NumPy 污染；按隔离配置复测通过。私有提交仅包含项目代码、来源配置、结论与会话证据。
- 尚无恢复完整历史 164,458 文件、逐件核对全部已登记来源对象或正式课题指标完成的证据。当前正式验收状态仍按稳定审计与任务书追踪。 [数据准备审计](../research/2026-11-16-data-readiness.md) · [课题要求](../requirements.md)

### 截图与验收回执指纹

| 本机证据相对文件 | SHA-256 |
|---|---|
| `_published/_after-home-390.png` | `89b3a90f54109d9d2280eb24b762d2500e0bd7bcea518ae8c1e53ea4bde2605f` |
| `_published/_after-download-768.png` | `799d9af2bee6202666745a5388773b94551adabb505132559d2290000e670e34` |
| `_published/_after-quote-1280.png` | `b3404624523261c2e00d7273c0b649d86af149133fd7f3d3ecd08a5525087067` |
| `_published/_after-home-1920.png` | `53830edde68cd018006d0deaaf56ae93c0da0aecc5d291b98168bedc304df2d0` |
| `_large-browser-1920.png` | `411806b120f05d69e1fb7d79acfc1a0d4d7a991c26df5bdd2d6cf776e5c127d9` |
| `_fixture-final-error-390.png` | `3f685513f46c756cb1a55ca9640fd8a66c15e1a066cd573ae80acfa2da6ea9f9` |
| `_published/_after.json` | `2bf5d60b5fa7fb3686be38568ee10483a288664601e419331b8e4006c2b49dbf` |
| `_published/_extended.json` | `75fba5977b5d9d0bc657ce428cb4b64064a11b78d712663efbf44a2bf6ced7c7` |
