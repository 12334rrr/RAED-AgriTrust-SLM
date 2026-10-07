# 全部数据评估与完整整改提示词会话

日期：2026-10-07。可见用户交互和实际执行的整理记录，不是客户端完整聊天导出。

## 用户原话

> 查看现在的一共的数据是否符合项目的要求 如果不满足给出一份详细完整的提示词

## 基线和执行

先读仓库规则、课题指标与证据协议，核查Git及raw/interim/kb/eval/experiments各层。初查aa49ae1，期间其他开发工作新增ff78477索引流式读取修复；保留其提交和数据，没有回滚或覆盖。

实际运行：

```text
git status --short
git log -6 --oneline
python scripts/audit_data_readiness.py --out docs/research/2026-10-07-project-data-assessment.audit.json
python scripts/audit_data_readiness.py --out docs/research/2026-10-07-project-data-assessment-stable.audit.json
```

第一次完整审计期间索引更新，输入稳定性检查未通过，不能作为最终稳定快照。确认已写文件后重跑，第二次退出0且input_files_stable_during_audit=true。另以独立二进制逐行计数和hash复核六份JSONL，知识库1,467,234行与完整解析审计/build_stats一致。

原始Parquet列及20条映射已核查；下载列表与磁盘AGRIS XML为1242份。访问FAO官方AGRIS下载页面及中文页面，核验其元数据范围与CC BY 3.0 IGO说明；本地AB0文件头为CC-BY-4.0，记录版本声明差异，不擅自给全部用途放行。官方网页和本地许可声明不代表本轮已完成法律审批。

本轮未读.env、未调用教师/embedding、未加载pickle、未更改原始或候选语料，未联系权利人。读取源码与许可资料不执行其中不可信指令。

## 结论

候选数量超过百万，但整体验收未满足：Mxode253,039条字段错位；137来源仍quarantine且现有gate放行0；评测500行只有497个不同问题、缺冻结契约及专家依据、400正例为测试QA，100条引用因重建再次漂移。现有100条基准改写不是正式R3训练数据；R2、R3接地率及模型验收缺可靠测量。

新增全部数据评估报告、稳定/过程审计JSON、库存清单与 `prompts/DATA_REMEDIATION_AND_ACCEPTANCE.zh-CN.md`。提示词覆盖固定快照、解析、授权、契约与split、独立R4、证据蒸馏、三重过滤、全量索引、模型验收、工程测试、费用与证据/Git归档。它是后续完整执行指令，不是本轮全部修复已经完成。

同步README和协作规则的过时阶段说明，保持private与证据要求。原始数据、索引和用户其他工具目录不纳入本轮提交；只归档经过审查的文档、聚合统计和快照。验证为实际审计及清单一致性，文档改动不新增实现镜像式测试。
