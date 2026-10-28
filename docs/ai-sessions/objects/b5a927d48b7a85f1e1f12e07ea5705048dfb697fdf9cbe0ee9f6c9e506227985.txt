# 摘要截断原因核对与版本修订

用户原话：“为什么存在摘要截断”，附带一条AGRIS片段JSON，末尾为“at various”。保存的记录仅含可见需求摘要及必要定位信息，未归档用户粘贴的整段资料或客户端完整聊天历史，不含隐式推理。

基线bc4997d。已读取项目共享政策、需求、会话证据协议、README/架构和整改入口，检查并保留raw登记/CGSpace既有修改及其他来源未追踪文件。私有SSH远端不变。长期数据目标仍未达到；goal工具现场返回usageLimited，本轮按用户可见请求继续完成这条质量调查和同小批次修订，没有将总体目标标记完成。

已核对：原XML哈希匹配，原始多字段摘要完整；旧片段0–1254和1161–1830覆盖完整父文档，单换行误作句界导致半句切分。提供了直接原因说明，并承诺新版本修订及旧快照保留。修订限同一冻结批次5份父记录，14旧片段改为10新片段；用户条目变为0–1830完整短摘要，其余批次不据此宣称无缺陷。

实现独立abstract_boundaries与abstract_release模块、不可覆盖输出/审计保护、独立XML和全部旧获准字符覆盖校验、新ID/新质量引用/旧ID谱系及配置。未修改运行中SHA绑定的通用quality/parser/PMC获取/规范化/许可发布组件，未停止源PID96193/96194。来源许可、冻结split保持，论文链接不被当作全文授权。看板标出“检索片段正文”及范围，只有经修订证明的完整短摘要才显示“标题与完整摘要”；“完整JSON”改为“本条检索记录JSON”。静态资源由原服务按请求读取，无需重启8767服务或干扰用户原页。

实际验证：8项新增回归、601项完整unittest通过，Node语法检查通过；独立源核对5父记录/1XML/14旧片段/10新片段，10条schema/范围/ID契约通过，原source/rights/split/署名字段保持。重复发布现有ID触发FileExistsError，冻结清单SHA不变。初次发布后补充CLI/审计保护和严格校验，对既有冻结输出再复核通过，保留初次报告而不伪称初次调用采用了后来版本。报告不含原始摘要正文。

主要命令：PYTHONPATH=src并使用/opt/anaconda3/envs/raed-agritrust-migration/bin/python调用repair release/reference_audit；python -m unittest discover -s tests -p 'test_abstract*.py' -v；完整unittest重定向至data/interim/abstract-boundary-20261028-01/_all-tests-final.log；bundled Node --input-type=module --check；独立consolidated publisher/audit/activation脚本；本机HTTP/CUA检查；CLI record/verify-all及暂存检查后正常私有commit/push。结果与日志哈希由本轮汇总报告补充。

失败/限制：初步查找误用了不存在的data_pipeline/parsers.py，后改读adapters.py；查找不存在schema glob产生zsh错误，后从docs/data找到实际schema。两次都仅为只读查找失败，未改数据。无新依赖、付费调用、教师生成、训练、公开发布或用户资料上传。标点规则仍是工程启发式；其他大批次的全量边界修订尚未执行。全局正式R1/R3/R4及独立检索、模型/硬件验收缺口保持真实。

完成检查点：新统一903202/25批次已通过v4独立全字段/闭包/实际ID审计并条件激活；真实HTTP及浏览器确认首条完整1830字符与末句。截图_complete-abstract.png留本机。新用户追加原话：“很多都存在截断的问题 以及在维基百科中为什么逐句这么少 此外存在一个问题维基百科现在还是html界面没有进行分析 全部进行解决”。该追加作为全库边界、维基覆盖与解析、展示整改请求继续执行，本次先保存已完成小批次修复检查点，不把追加范围写为已完成。源码核实维基目前保留wikitext、模板未展开且主动禁止入咨询索引；主图表仍是启动快照中的6篇维基/47候选，并非全量维基处理状态。后续另存全范围整改会话证据。
