# 会话记录：项目根目录清理与目录约束落章（2026-10-09）

日期：2026-10-09（Asia/Shanghai）。执行者：Claude（Claude Code，GLM 后端）。范围：用户本轮可见指令——"对项目代码的根目录下进行清理，里面存在大量的莫名其妙的文件；在 claude.md 中添加对项目审查产生的工作文件的约束；整个项目的文件夹必须按照官方正规的项目进行配置"。本文件是可见交互与决策的留存摘要，不是完整聊天导出。

## 1. 用户可见需求（原话摘要）

> 对项目代码的根目录下进行清理 里面存在大量的莫名其妙的文件 在claude.md中添加对项目审查个好难过文件的约束 整个项目的文件夹必须按照官方正规的项目进行配置

（"好难过文件"按上下文理解为"产生的工作文件"，即审查/取证过程产出的一次性文件。）

## 2. 根目录"莫名其妙文件"的鉴定（如实记录）

根目录杂项共两类，均为上一轮资格审核（qualification-20261009-01）研究阶段的遗留：

1. **权利研究取证工作文件（约 60 项）**：根级 `_g*.json/.py/.txt`、`_extract_links.py` 等——研究 agent 抓取官方页面时落在当前工作目录（仓库根）的探针脚本、原始 HTML 缓存与临时 JSON。归属：`data/interim/qualification/qualification-20261009-01/rights-research/_evidence-root/`。
2. **`.cache/`（49 个文件，约 4.2MB）**：前期工具链的缓存垃圾场（含 dump 缓存、tmp 输出）。归属：`data/interim/cache-archive-20261009/`（整体归档，不删原始内容）。

另核实：`.workbuddy/` 为本地工具记忆目录，已被 Git 忽略，非项目文件，保留不动。

## 3. 实际执行的变更

- 移动（可逆，未删除）：`mv _g* _extract_links.py → data/interim/qualification/qualification-20261009-01/rights-research/_evidence-root/`；`mv .cache/* → data/interim/cache-archive-20261009/` 后移除空的 `.cache/` 目录。
- 移动后根目录仅剩标准条目：`AGENTS.md CLAUDE.md CONTRIBUTING.md NOTICE.md README.md SECURITY.md configs data docs experiments infra outputs prompts scripts src tests pyproject.toml`（+ 隐藏 `.git .github .gitignore .gitattributes .env .env.example .workbuddy`）。
- `.gitignore` 新增根级 `/_*` 守卫（带注释），防止根级草稿文件被意外提交。
- `CLAUDE.md` 新增"目录与工作文件约束"一章：根目录白名单、一次性工作文件必须落 `data/interim/<run-id>/` 且 `_` 前缀、每轮提交前根目录检查、研究证据默认本地留存不进 Git、禁止新建 `tmp/` 等绕过目录。
- 发现并纳入三件上一轮（10-08 校准轮）结束时遗漏提交的规范位置产物：`docs/research/2026-10-08-full-unification-calibration.json`、`docs/research/full-unification/cal-20261008-v2/`、`cal-20261008-v3/`（提交前已核验无凭证内容；经查它们从未属于任何既有提交，含 b002652）。

## 4. 检查结果

- 根目录清点：清理前后各一次，清理后仅白名单条目。
- `git status`：仅剩本次预期变更（.gitignore、CLAUDE.md、会话对象、三件校准产物），无其他越界未跟踪文件。
- 校准产物凭证扫描（api key/secret/sk- 模式）：无命中。
- 历史会话记录中引用 `.cache/` 路径的旧记录按历史保留，不改写。

## 5. 限制与下一步

- 本轮为纯文件移动与规则落章，未改动任何代码路径逻辑；研究证据仍可从归档路径取用。
- 下一步：后续轮次执行第 4 节的每轮根目录检查；若历史脚本硬编码了根级 `_g*` 路径，需按新位置更新（当前无已知脚本依赖）。
