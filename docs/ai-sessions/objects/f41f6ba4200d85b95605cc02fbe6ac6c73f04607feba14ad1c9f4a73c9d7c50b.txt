# WorkBuddy 数据准备交接

用户原话为“给出一份提示词交由workbuddy继续挖成”。按接手并继续完成 RAED-AgriTrust-SLM 全量数据准备理解。交接文件为 `prompts/WORKBUDDY_CONTINUE_DATA_PREPARATION_20261207.zh-CN.md`，编写前基线为 `cd72d2c`。

读取仓库需求、权限政策、旧交接提示词和近期流水线证据。12 月 7 日检查统一监督、底层控制和 PMC、AGRIS、R3 工作锁，均无实际持有者。最新冻结状态写于 12 月 4 日。已用 `scripts/publish_unified_candidate_data.py verify --snapshot unified-candidates-57d39633c8caa4e7755b` 重新加载四类数据，R1 1,992 条、R2 1,046 条、R3 3,730 条、R4 545 道。含 143 道历史农药题。4,356 个来源族中未发现来源族或规范化问题的跨拆分冲突。正式资格、Hit@5 与接地率仍待核验。

交接写明 PMC 第 26、27 波已筛查并待全局审计，第 28 波最后记录为磁盘等待。记录 AGRIS 序列的 21 批及 R3 抽查 24/36 的回执状态，并提示保持同一个本机工作区。既有 R3 未提交脚本和动态原始目录继续留在工作区，本次只交付交接提示词与会话证据。
