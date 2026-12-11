# 2026-12-11 原有看板启动与团队数据对齐

## 用户需求

用户原话为「将服务打开 并确保其他用户按照操作能够和我们目前的数据对齐」。随后明确「不是新开一个端口和服务是在原来的基础上面进行修改 完善」。本记录为可见请求与执行摘要，未导出完整客户端历史。

## 原服务改动

原工作区为仓库原有检出，分支 `codex/raw-dashboard-recovery`，原默认端口 8767。将上轮已验收提交 `a1d62c5` 快进到原分支。快进前后比较 Git 未提交路径及状态，完全相同。使用原工作区和 `bash scripts/start_frontend_anaconda.sh --foreground --no-open` 运行，在本机浏览器打开 `http://127.0.0.1:8767/`。确认响应 `/api/info` 的 root 是原检出后关闭上轮隔离验证的 8801 端口。原看板读取现有原始库存，展示 5,200 条已核验 PMC 元数据。追加登记生成较短的本机清单时，仅对已有预览批准的缺失条目从提交读取历史核验信息，保持已有预览可见。

新增 `scripts/sync_defense_inventory.py` 和两份版本化路径／字节数／SHA-256 清单。演示原件沿用已登记的源站、许可与格式校验。获准本地根目录可补入相同字节的缺失原件。同名不同字节的原件保留并在报告中标出。PMC 清单额外执行公开字段、版本和许可检查，并重新生成接收机器的本地登记。所有检查均无需另起看板服务。更新手册到原私有分支和原启动入口。

## 真实结果和限制

- 使用 `python scripts/freeze_raw_inventory.py --compare data/interim/raw-recovery-20261210/_physical.jsonl --output data/interim/defense-alignment-20261211/_main-alignment.jsonl` 对原库只读逐文件核验，164,458 个基线路径全部匹配，临时文件和附属项与看板显示口径不同。完整物理基线 SHA-256 为 `fcaf3fa8e999af21e71025c8c973348631acc9185ba4ee4df6ef8e48cf1c4f7a`。
- 在空数据测试检出运行 `python scripts/sync_defense_inventory.py`，公开源站取得冻结版 7/8 件。Figshare OAI 官方响应尺寸相同但散列不同，被拒收。使用之前留存的已授权样例目录再运行，8/8 件和 1,905,990 字节全部匹配。受控冲突夹具验证不覆盖现有文件。
- 在同一隔离检出使用先前冻结的获准 PMC 原件目录执行 `python scripts/sync_defense_inventory.py --pmc-preview --from-approved-root <获准目录>`，随后 `--pmc-preview --verify-only`。5,200/5,200 件、8,083,202 字节完全匹配。使用原看板的 `RawIndex` 逐条验证可浏览状态，无需额外启动 HTTP 服务。原服务库存也通过独立 PMC 清单只读核对。
- 相关 Python 回归 46 项及 Shell 语法检查通过。命令输出、快进前后工作区状态、哈希回执及完整对比留在受控本机目录 `data/interim/defense-alignment-20261211/`。 [对齐与启动手册](../guides/quickstart-data-download.zh-CN.md)
- 历史全库从公开站点独立恢复仍有 55,761 个路径缺少可执行原版方案。跨机器精确对齐当前 5,200 条及已变化的 Figshare 冻结件需要团队授权副本；本轮未上传原件或创建额外共享服务。正式数据资格按课题审计另计。 [历史恢复记录](../data/raw-source-recovery-20261211.zh-CN.md)
