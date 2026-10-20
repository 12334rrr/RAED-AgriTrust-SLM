# 用小于1GB的小包在新电脑重建 RAED-AgriTrust-SLM

版本：2026-10-19。把本文全文交给能访问迁移ZIP、单独.key和新项目目录的Codex执行。

## 1. 用户已选择的目标和边界

用户明确选择：「只带小包、重新下载和计算，接受无法保证完全一致」。目标是恢复当前项目的源码、Git历史、原.env、配置、规则、看板和可复现的数据处理能力，然后重新下载缺失的大数据，重新清洗、导出并建立索引。

此ZIP是压缩后严格小于1,000,000,000字节的加密种子包，不是240GB完整数据备份。不得声称只用它能离线还原全部旧数据、旧SQLite字节、旧下载结果或旧指标。上游删除、内容变化、下载权限和重新运行时间会导致差异；接受差异但须记录真实结果。

本次授权在本地新建独立Anaconda环境、解密恢复到尚不存在的目录、下载既有计划中的公开资料、重新执行清洗/检索/看板、做必要兼容修复并留存记录。不要反复向用户询问常规可逆操作。缺少材料路径、系统安装授权或真实服务权限时说明具体缺项，不猜密钥或制造成功。

延续AGENTS.md/.claude/CLAUDE.md：保持仓库private，配置SSH远端不变；不公开上传项目、原数据、模型或密钥。用户未授权本次调用付费生成API、租GPU、公开发布。原.env中的API key和开关原样保留，不把key存在当成付费调用许可。

## 2. 需要的材料和空间

1. compact-20261019-01.zip，复制完整文件，不用旧65GB分卷包。
2. 单独的32字节二进制compact-20261019-01.key。不能从ZIP猜出它，不能把其内容放进聊天或命令参数。
3. 尚不存在的目标项目目录，以及足够的磁盘空间。

解密种子项目占用以包中transfer.json.source_bytes为准，通常大于ZIP。完整重建还会下载GB级资料、生成数十GB数据库和多个用途视图；建议数据盘有至少350GB空闲，并为临时文件保留额外余量。1GB限制针对迁移ZIP，不针对重建后项目大小。

源机Windows x86_64，Python3.13.9、Conda25.11.1；实际环境规格在包内。Anaconda本体、主机SSH私钥、Codex账户和GPU驱动未打包。新机若没有Anaconda，从官方渠道在独立用户目录安装；已有Anaconda时使用其conda.bat或Anaconda Prompt，不必改变全局PATH或base。

## 3. 解压外壳并建立独立环境

首先确认ZIP完整、目标解压目录未被其它工作占用；不覆盖已有项目。Windows PowerShell示例，路径均替换为真实位置：

~~~powershell
$seedZip = 'D:/Transfer/compact-20261019-01.zip'
$seedKit = 'D:/Transfer/compact-20261019-01'
$seedKey = 'E:/PrivateKeys/compact-20261019-01.key'
$newProject = 'D:/Code/RAED-AgriTrust-SLM'
Expand-Archive -LiteralPath $seedZip -DestinationPath $seedKit
conda env create --file "$seedKit/environment-minimal.yml"
conda run --no-capture-output -n raed-agritrust-migration python --version
~~~

同名环境存在时检查而不删除，不匹配则使用新环境名称/前缀，并同步修改后续命令。包缓存、环境和TEMP尽量放空间充足的数据盘。minimal用于解密、基础测试、Parquet与本地看板；需要更全依赖时另建环境使用full YAML。Win64 explicit只用于兼容Windows平台，并不替代pip-only包记录。

Conda官方依据：https://docs.conda.io/projects/conda/en/stable/user-guide/tasks/manage-environments.html 。跨操作系统包不可用时安装当前平台可验证版本，记录差异，不宣称源环境字节相同；不关闭TLS或绕过渠道认证。

## 4. 认证恢复，保护原.env

~~~powershell
conda run --no-capture-output -n raed-agritrust-migration python "$seedKit/restore_transfer.py" restore --bundle "$seedKit" --key-file "$seedKey" --target "$newProject"
~~~

脚本先检查HMAC、分卷顺序/长度/SHA-256及AES-GCM认证，再写新staging目录，核对所有种子文件hash后发布目标。错误密钥、缺失/损坏分卷、路径越界、已有目标都必须失败，不能跳过检查。不要使用普通ZIP解压工具直接解开.raedenc。

原.env已在加密payload中按原字节保存，无需逐项让用户重新填API key。仅检查存在和读取成功的布尔结果；不要cat/Get-Content.env、打印完整环境变量、截屏密钥或提交Git。保留原始门禁，不默认启用外部教师/Embedding服务。

完成后记录env_verified、all_file_hashes_verified、文件数、字节数和源Git HEAD。包内VERIFIED.json验证的是源机生成的种子包，不是另一台已完成240GB重建。

## 5. 阅读规则并确认缺失项

~~~powershell
Set-Location $newProject
$env:PYTHONPATH = 'src'
$env:PYTHONIOENCODING = 'utf-8'
git status --short
conda run --no-capture-output -n raed-agritrust-migration python -m raed_agritrust.cli verify-all --root .
~~~

完整阅读AGENTS.md、.claude/CLAUDE.md、README.md、docs/requirements.md、docs/ai-sessions/README.md、ADR-0006及最近稳定审计。保留原有未提交/未跟踪脚本，不reset/clean或git add -A。

查看outputs/compact-reproduction/compact-20261019-01/：

- SCOPE.json：实际原项目与随包种子范围，明确complete_data_backup=false。
- omitted-files.jsonl：没有随包携带的文件清单及原体积/mtime，不能拿文件名当已恢复内容。
- download-plan.json：实际遗漏AGRIS/Wikipedia文件的公开下载位置与可用历史hash。
- original-dashboard-raw-extensions.json、unavailable-dashboard-extensions.json：原看板扩展登记及本次缺失项。当前扩展清单只登记随包真实存在的数据，未伪造缺失文件。

完整Git历史已重打包；不保留无效Git临时对象/垃圾及所有旧缓存的字节布局。源码、未提交工作和API配置保留，历史docs中旧数量是参考，必须另算当前结果。

## 6. 先验证本地代码和种子数据

~~~powershell
$localTemp = Join-Path $newProject 'outputs/rebuild-temp'
New-Item -ItemType Directory -Path $localTemp -Force | Out-Null
$env:TEMP = $localTemp
$env:TMP = $localTemp
$env:SQLITE_TMPDIR = $localTemp
conda run --no-capture-output -n raed-agritrust-migration python -m unittest discover -s tests -v
conda run --no-capture-output -n raed-agritrust-migration python scripts/rebuild_compact_project.py --help
~~~

只为本次进程设置临时目录，防止C盘不足。测试失败先区分依赖、路径、资源和真实代码错误；不能删断言、降低资源阈值或凭日志中部分OK宣告全部通过。

包保留Mxode Parquet、主要基准原始文件、已有网页快照、来源台账、评测候选、授权研究/审计材料。先检查实际文件及用途；基准与测试侧材料不进入咨询索引或训练。fixtures仍是合成工程夹具，不计农业数据量。

## 7. 下载缺失的大型公开输入

不要直接运行旧download_agris_ods.py：它关闭了TLS校验。使用本次增加的有证书校验、大小预算、If-Range断点续传和hash日志的入口：

~~~powershell
$downloadPlan = 'outputs/compact-reproduction/compact-20261019-01/download-plan.json'
conda run --no-capture-output -n raed-agritrust-migration python scripts/rebuild_compact_project.py --root . fetch --plan $downloadPlan --group agris --limit 3 --allow-network
# 检查试下载内容、失败原因与剩余磁盘，再运行完整组；已有文件会校验并跳过。
conda run --no-capture-output -n raed-agritrust-migration python scripts/rebuild_compact_project.py --root . fetch --plan $downloadPlan --group agris --allow-network
~~~

每个成功文件记录当前SHA-256/字节及历史参考差异，下载XML立即追加到看板原始视图。部分失败时命令退出2并留存清单；不要把它当全量成功，也不要因个别来源不可达停止其它可用材料的清洗。

计划中的历史URL不是永久可用承诺。404/版本下架时查官方AGRIS目录/官方数据集仓库，登记当前版本/许可/URL再重建计划；允许新版本及较小覆盖，明确差异。不禁用TLS、不绕过登录/验证码，不循环轰炸403/429来源。旧snapshot参考hash只用于识别变化，不用它替代本次下载hash。

中文Wikipedia是可选扩展，原日期可能已不再提供：

~~~powershell
conda run --no-capture-output -n raed-agritrust-migration python scripts/rebuild_compact_project.py --root . fetch --plan $downloadPlan --group wikipedia --allow-network
~~~

只有确实需要扩展时下载它，不把维基当农业权威金标准。DOAJ/OpenAlex/农知等未包含的大资料按其原脚本帮助和configs/crawl_config.yaml单独重取，使用新的run_id、遵守来源许可和访问限制；不能靠API key绕过版权、反爬或付费授权。拿不到的内容保持缺失/隔离，不伪造原始文件。

## 8. 创建关联一致的新运行配置

不能直接启动硬编码源机G盘路径的launch_auto_release_full.py，也不能假装原full-20261008-v3数据库已经随包。使用新配置生成入口：

~~~powershell
$rebuildId = 'rebuild-20261019-01'
conda run --no-capture-output -n raed-agritrust-migration python scripts/rebuild_compact_project.py --root . configs --run-id $rebuildId
$rebuildConfigs = "outputs/compact-reproduction/$rebuildId/configs"
$baseRun = "$rebuildId-full"
$qualificationRun = "$rebuildId-qualification"
$releaseRun = "$rebuildId-release"
~~~

工具生成full/qualification/release三份配置和RUNS.json，统一baseline_run、prior_qualification_run、prior_config及评测候选路径；把已保留的权利研究证据复制到新qualification目录。旧配置、旧不可变会话对象和原始证据不批量改写。

同一rebuildId已经存在时读取其RUNS.json，确认绑定后续跑；若输入/配置/版本不匹配，使用另一个新ID。不要重复调用configs覆盖已有目录，也不要用空数据库或手写完成标记填补旧状态。

## 9. 清洗、资格映射、自动发布与索引

先检查命令帮助与dry-run，再实际运行：

~~~powershell
conda run --no-capture-output -n raed-agritrust-migration python -m raed_agritrust.cli data-unify --root . --config "$rebuildConfigs/full.json" --run-id $baseRun --dry-run
conda run --no-capture-output -n raed-agritrust-migration python -m raed_agritrust.cli data-unify --root . --config "$rebuildConfigs/full.json" --run-id $baseRun
conda run --no-capture-output -n raed-agritrust-migration python -m raed_agritrust.cli data-unify --root . --config "$rebuildConfigs/full.json" --run-id $baseRun --verify-only
conda run --no-capture-output -n raed-agritrust-migration python -m raed_agritrust.cli data-qualify --root . --config "$rebuildConfigs/qualification.json" --run-id $qualificationRun
conda run --no-capture-output -n raed-agritrust-migration python -m raed_agritrust.cli auto-release --root . --config "$rebuildConfigs/release.json" --run-id $releaseRun
conda run --no-capture-output -n raed-agritrust-migration python -m raed_agritrust.cli auto-release-status --root . --run-id $releaseRun
~~~

资格v1用于生成来源/记录映射，可能仍显示正式专家门禁未过；这不要求用户新增人工审核。继续ADR-0006的v2自动协议，明确human_review_performed=false，不伪造专家、权利批准、独立证据或训练结果。未知材料逐用途隔离，其它已满足自动协议的部分继续。

data-unify中断后仅在输入/配置/版本绑定一致时加--resume；已完成快照只读。下载仍在变时不启动冻结清洗；先完成本次输入集，记录未取得来源。不要覆盖旧课题数据以凑数量。

auto-release默认阶段链会生成候选资格、语料、普通QA、证据QA、元数据、索引、自动评测和用途导出。必需角色为空时不能报完成；分析真实门禁/输入缺项并修复可自动修复的问题。对源权限未明、专家未校准、教师门禁关闭等情况保持准确标签，不能通过放宽安全规则使出口非空。

教师生成、学生训练、外部Embedding、GPU部署不属于此次默认重建步骤。原课题≥100万片段、≥2万蒸馏、≥500评测、Hit@5≥85%、48GB实测等数值保持不变；原历史数量不能当本次验收。实际重建达不到时报告差距并交付真实可用部分。

## 10. 证明重建数据可加载、可检索、可分页

~~~powershell
conda run --no-capture-output -n raed-agritrust-migration python -m raed_agritrust.cli auto-release-load --root . --run-id $releaseRun --role ordinary_qa --limit 3
conda run --no-capture-output -n raed-agritrust-migration python -m raed_agritrust.cli auto-release-query --root . --run-id $releaseRun --query '水稻稻瘟病的症状' --top-k 5
~~~

先看各命令--help确认实际版本参数。验证非空角色、引用ID、检索结果与JSON分页，报告实际数量与示例ID；原始咨询或个人信息不能贴入Git报告。程序返回JSON、工程测试通过不等于农技事实安全效果得到验证。

获取新环境真实Python位置并启动新基线看板：

~~~powershell
$newPython = conda run -n raed-agritrust-migration python -c "import sys; print(sys.executable)"
.\scripts\start_data_dashboard.ps1 -PythonPath $newPython.Trim() -RunId $baseRun -Port 8765
~~~

端口被其它项目占用时使用支持的其它端口，不杀陌生进程。检查/api/info、/api/release-runs、首页图表、规范/原始JSON分页和新发布运行。前端已改为选择实际发布run，不再把auto-release-20261010-01写死；旧数量、缺失数据和未测项不能显示成新结果。

新下载/转换的数据须按CLAUDE同步登记原始数据视图，bytes+mtime冻结验证必须真实。旧扩展清单保存在种子范围目录；未携带的农知等完整数据必须显示为缺失，不能把小样本写成同名完整文件。新增来源未取得时不要求用户充当农业专家，继续可核验部分。

## 11. 保存真实结果并交付

生成脱敏复现报告，至少包含：ZIP大小及hash、源快照HEAD、实际OS/Conda/Python/包差异、种子认证/hash结果、测试数、下载成功/失败/变化、清洗/发布run绑定、各角色数量、查询与分页、看板地址、资源消耗、未重建项和最短启动命令。

状态分开写：seed_restored（种子已恢复）、raw_inputs_acquired（下载覆盖）、pipeline_rebuilt（实际新运行完成）、consumption_verified（加载/检索/分页）、full_byte_identity=false。只有真实执行的阶段可标完成。部分来源不可达时提供可用子集和具体缺项，不声称回到完全相同的240GB。

按docs/ai-sessions/README.md记录本轮可见请求、决策、实际命令和限制，新建唯一不可变session并verify-all。只显式提交代码/文档/脱敏统计，密钥、ZIP、原数据和完整内部清单不进Git。远端保持git@github.com:12334rrr/RAED-AgriTrust-SLM.git；新机未配置SSH权限时保留本地提交，不复制旧主机私钥或冒称已推送。

现在开始执行：定位ZIP/独立key/新目录 → 建Anaconda环境 → 认证恢复 → 测试 → 下载可得原始输入 → 新配置清洗与发布 → 实际加载、检索、分页及看板 → 留存报告。继续完成常规可逆步骤，不把这份提示词或历史报告本身当成已完成复原。
