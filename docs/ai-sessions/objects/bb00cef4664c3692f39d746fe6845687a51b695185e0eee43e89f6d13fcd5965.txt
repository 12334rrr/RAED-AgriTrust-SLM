# 逐版本许可全文发布与当前要求核对

日期：2026-10-26，Asia/Shanghai；基线efb3aa5。可见项目请求原话：“目前的数据满足要求吗”。承接此前已明确授权的持续获取、处理和不达标继续推进目标。这里只记录可见任务、动作和结果摘要，非客户端完整消息导出，不含隐式思维链。

结论：不满足完整课题要求。上一轮取得可量化进展：当前AGRIS 52,072自动索引的全部原文引用核查及私有推送；本轮继续可执行支路，未将等待作为完成，也未暂停/完成目标。

动作：读取共享规则、需求、架构、整改入口与最近会话；检查Git并保留用户申请材料；核实活跃PID/真实OS租约。核验CC BY 2.0/2.5/3.0/4.0及CC0官方条款，缓存SHA已登记。新增独立许可发布模块和CLI，实际运行PMC第9波，保持下载/索引之外用途unknown、无教师/训练/付费/项目内容外发。

首个v2受控中断，以补强规范源SHA比对，保留本地失败材料；v2b完成633片段后定位相邻ALI链接/正文拼接的误拒。先保存完成版本精确代码副本，再修复并增加回归测试，以v2c新ID重新完成15,046自动索引，全部原文范围/哈希和实际SQLite索引ID独立复核通过；相对最初版本净增5,118。原版本不修改，历史通过supersedes绑定并从有效版本计数排除。807篇许可入口通过，618篇实际贡献片段，不把807篇都当成已索引文档。

9份指定工程语料350,965行/350,963种精确文本，仍不能算合格R1：旧254,241行导出缺source_family，语义/翻译去重召回和独立质量未测。R3合格蒸馏0，R2/R4独立验收未证明。全量AGRIS 1,045,022候选的发布仍活跃，无完成consumption，未计最终数量。目录/统计/词项/百科原件均按其资格说明，不灌水。

看板加入v2发现和经base/旧SHA核对的版本关系，仅重启已核验本任务8767服务；实际API确认最终版本1项，2个旧版本均历史。8许可专项、5看板专项及完整508回归全部通过。原始扩展清单旧前缀不变，新原件追加可见；本轮root白名单/暂存及凭证检查和record/verify-all结果以实际工具输出为准。

命令包括：scripts/release_licensed_articles.py（三次具体PID/参数见execution.json）；unittest discover -s tests -v；本地独立_audit_licensed_release.py核查原件和索引；_reconcile_active_corpora.py冻结盘点；dashboard API；cli record/verify-all；正常git commit与configured SSH push。gh命令不存在，未执行可见性修改；保留已配置私库SSH远端，不创建公开仓库。

可复现报告：docs/research/article-license-20261026-01/progress.md、execution.json、reference-audit.json、active-corpora.json、checkpoint.json及ADR-0008。原始日志、原件、SQLite、条款HTML和探针留data/interim/article-license-20261026-01；报告列SHA。两份历史模块和独立审计脚本也在本session内容寻址对象中冻结，以保持非最终实现版本可复核。

后续：全量AGRIS终态和原件复核、其他PMC批次新许可规则、旧导出族关系恢复与全局拆分去重、访问失败恢复以及R2/R3/R4缺口。CGSpace全文第41窗口host_access_blocked如实记录，目录活支路不冒称全文恢复。目标保持active；普通提交及私库SSH推送结果由工具返回确认。
