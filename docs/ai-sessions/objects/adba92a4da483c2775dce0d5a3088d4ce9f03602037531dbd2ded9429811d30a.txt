# 数据准备实际执行 · 2026-11-17

本轮基线 acdb905。完整数据准备仍在进行，R1 百万、R2 正式相关性金标、R3 两万及接地校准、R4 农药百题尚有缺口。

| 产品 | 实际验证 | 本机目录 |
|---|---|---|
| 待复核原文 | 661,771行，3,843,038,467字节 | data/processed/evidence-review/evidence-review-20261117-01/review-corpus.jsonl |
| 返查原文 | 20,742行，122,839,071字节 | 同目录 repair.jsonl |
| 可定位索引 | 682,513唯一ID，逐行核偏移、长度、SHA及正文 | 同目录 members.sqlite、manifest.json |
| 教师输入 | 200个不同train来源族的CC-BY-4.0段落，逐篇核原XML主许可和原件SHA | data/processed/flash-grounded-pilot/flash-grounded-20261117-01/ |
| 中文证据问答 | 149条导出，131 answer、18 clarify；51条隔离 | data/processed/flash-pilot-export/flash-pilot-messages-20261117-01/messages.jsonl |
| 全量加载 | 32条/批，5批，末批21条；逐主张引用与回执对应全部核验 | 同目录 manifest.json、quarantine.jsonl |

输入原文的语义状态均为未审。149条问答标为 model_supported_uncalibrated，同一个模型另用核验提示检查，独立金标准校准尚缺。正式R1/R3数量未增加，没有生成不可答样本。每篇只选一段，排除765个评测保留族，保留原署名、DOI、许可和研究范围。与旧97组定义SFT分别消费。

## 实际授权和费用

用户明确“最好直接使用codex的额度进行完成 不行的话使用deepseek flash 模型上线50元”，随后要求继续。当前会话用于工程检查和样本核读，批处理使用用户指定的DeepSeek，覆盖旧Ark优先顺序。原.env未改，运行器--authorized显式开启仅本批的教师门禁。外发仅为已核CC-BY-4.0原始段落、公开署名和相应问答。

官方/models确认deepseek-flash可用。官方价格文档列DeepSeek-V4.1-Flash-1017，实际模型、response ID、时间、tokens和完整响应在本地receipts。服务条款4.2允许模型蒸馏，4.1要求输入权利，4.3说明可能使用输入输出优化服务，后续按账户设置继续管理。主许可和用户授权分别保留。原作品正文范围内的许可不延伸到未知第三方内容。[官方价格](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/) · [服务条款](https://cdn.deepseek.com/policies/zh-CN/deepseek-terms-of-use.html) · [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/legalcode.en)

共361次成功HTTP生成/核验请求，无隐藏重试。RequestLedger以50元预留硬上限，输入全按高峰未命中2元/百万、输出按高峰8元/百万，计算计费保守上界982,346微元，即0.982346元。实际账单未取得，剩余授权上界49.017654元。扩批须共享原账本，不能将新run的50元视为新增授权。隔离含skip、JSON/字段/引用不符和语义未通过，原始回执全留存。

## 入口与检查

scripts/prepare_evidence_review.py以--manifest接上述复核数据manifest，可全量重验。scripts/run_grounded_flash_pilot.py --run-id flash-grounded-20261117-01 --limit 200 --authorized已执行，旧run存在即拒绝覆盖。scripts/export_flash_pilot.py --manifest data/processed/flash-grounded-pilot/flash-grounded-20261117-01/manifest.json --run-id flash-pilot-messages-20261117-01已执行。所有命令从仓库根用PYTHONPATH=src和项目Python运行。

1,040项回归通过，三个脚本py_compile通过。149条messages全部重验哈希、逐字引文、生成和复核回执对应、重复问题和train来源。日志与加载探针在data/interim/data-execution-20261117-01/。没有新增raw下载，原始看板清单无新增。大产物和回执仅留本地。

下一批须对51条失败和咨询独立性复核，再在共同预算下扩批，覆盖真正缺证/拒答。现有R1仍需补足至少317,487条机器规则缺口及数学风险修复；R2问题/关系金标和R4有效农药标签、独立安全题仍未补齐。完整数据准备尚未完成。
