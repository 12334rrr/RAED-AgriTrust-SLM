# 2026-11-17 数据准备执行

用户原话“完成数据准备”，附原先完整提示词；后续原话“最好直接使用codex的额度进行完成 不行的话使用deepseek flash 模型上线50元”和“继续完成”。本记录保存可见请求与执行摘要，未取得客户端完整导出。

基线acdb905，工作区干净。重读共享规则、需求、原Word段、架构、整改提示词和最近会话。确认.env教师门禁false，用户后续指定DeepSeek及50元上限后，采用单独--authorized门禁，不改全局.env。根据用户指定覆盖Ark优先序。GET官方models成功，deepseek-flash可用；查官方价格、服务条款4.1/4.2/4.3及CC-BY-4.0许可。出处URL和实际处理范围在docs/research/data-execution-20261117-01/progress.md。源与材料不发送公共站点，API只处理本批原文和问答。

新增prepare_evidence_review.py，从前轮完整ID分流回放682,513条机器合格原文，全量写入并重验661,771待审及20,742返查。逐行文本、split、字节索引、文件/输入哈希一致，未新增正式资格。

新增run_grounded_flash_pilot.py，使用已获本机训练用途的实际CPT记录，仅取原XML主许可CC-BY-4.0且有农业标题线索的低风险正文，每篇一段，共200个train来源族，排除活动评测保留族。保留原文署名、许可XML、原件哈希和本次逐用途授权依据。真实调用DeepSeek生成及同模型另提示核查，361次HTTP均成功，149条模型支持但未校准、51隔离。RequestLedger持久事务预留50元，逐请求一次HTTP，不隐式重试。按峰值价格token-derived费用保守上界0.982346元，未取得实际账单，不把它称实际扣款。所有回执留本机。新增export_flash_pilot.py，完整校验回执与正文引用后导出149条messages、51隔离，首次正常全量加载5批/末21，131 answer及18 clarify，无abstain。正式R3=0，独立接地率仍未测。三份新producer被本地manifest绑定，后续修改须创建新版本保留历史代码。

实际命令从仓库根用PYTHONPATH=src、项目Python运行prepare_evidence_review.py --run-id evidence-review-20261117-01；run_grounded_flash_pilot.py --run-id flash-grounded-20261117-01 --limit 200 --authorized；export_flash_pilot.py --manifest data/processed/flash-grounded-pilot/flash-grounded-20261117-01/manifest.json --run-id flash-pilot-messages-20261117-01，均退出0。独立全量加载探针和日志在data/interim/data-execution-20261117-01/。py_compile通过，PYTHONNOUSERSITE=1和既有Wiki runtime下unittest discover 1,040项通过。diff检查通过。新增数据均processed派生，本轮无raw新下载，原始看板无需追加。

README增加可取用实际产物入口，dependencies登记具体DeepSeek型号/条款。完整数据准备尚未完成，R1原文净缺口、R2金标、R3扩量/独立校准、R4有效标签/安全题仍待处理。后续任何调用应共享本轮361请求的剩余预算，不重复授予50元。按会话协议冻结新manifest、verify-all，提交后按配置SSH推送，实际结果在工具输出和最终回复报告。无隐式思维链、无密钥、无原文或API回执提交Git。
