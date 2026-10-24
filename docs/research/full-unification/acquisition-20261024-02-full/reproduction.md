# 复现

```powershell
$env:PYTHONPATH='src'
$env:PYTHONIOENCODING='utf-8'
& 'G:/Languages/Anaconda/Anaconda/python.exe' -m raed_agritrust.cli data-unify --config configs/data-full-unification.json --run-id NEW_RUN_ID
```

采用新 run_id，禁止覆盖已完成快照。中断后同输入、配置、代码及运行时使用 --resume；SQLite 事务恢复提交位置、全部 exact/near/source/group 状态。

意外终止留下 RUNNING.lock 时，核对其 PID 已退出后才删除该单一锁文件，再 --resume；其他数据不删。已完成快照禁止修改。

旧 KB/评测及首批文件完整保留。COMPLETED 表示无 --limit/--sample-manifest 的声明输入全部处理完毕；selected_primary_inputs 仅覆盖配置 selected_paths，不代表全库完成或科研验收。
