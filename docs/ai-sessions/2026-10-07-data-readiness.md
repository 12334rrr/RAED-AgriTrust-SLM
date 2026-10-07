# 数据就绪性审计会话

日期：2026-10-07；基线提交：2f33be9。范围：可见用户请求与本轮执行的整理记录，不是客户端完整聊天导出。

## 用户原话

> 查看现在的数据是否满足要求

## 执行与依据

- 完整读取CLAUDE.md、课题要求和会话证据协议；核对冻结R4评测协议。
- 检查Git状态，发现用户正在修改build_knowledge_base.py及build_evaluation_set.py，并有未跟踪的data/kb、data/eval和pilot脚本；保留这些修改。
- 逐行核查当前知识库、评测与support文件；运行来源授权闸门和冻结评测loader，核验原始Parquet的列与20条候选对应row。
- 不读取.env，不调用教师/embedding API，不加载pickle，不把原始对话或农业数据提交到公共服务。

实际命令：

```text
git status --short
git log -5 --oneline
python scripts/audit_data_readiness.py --out docs/research/2026-10-07-data-readiness.audit.json
```

审计器两次成功退出，输入读取期间保持稳定。另以独立二进制逐行计数复核knowledge_base，结果325,950。读取raw Parquet显示927,864行、id/prompt/response三列；20条映射抽查全部复现字段错位。

## 结果与决策

当前数据未满足验收：325,950候选中293,719条Mxode问答映射错误；136个独立来源全部quarantine，正式用途放行0。评测500行、safety100行只是规模；冻结契约失败、4条重复、400条正例为测试QA、100条citation引用与当前文本不匹配。教师衍生评测问题100条，不属于已接纳蒸馏训练数据；无可信Hit@5或接地率验收测量。

新增 `scripts/audit_data_readiness.py`、机器统计及中文审计报告。保留原数据与用户未提交的构建修改；先修映射、授权与评测独立性，再扩规模和训练。

本轮尚未通过专家语义事实审查，不以字段、关键词或样本数量代替此审查。文件hash及结果见审计JSON，源码快照和最终归档提交用于定位本轮证据。
