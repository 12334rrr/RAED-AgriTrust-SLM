# 复现

```powershell
$env:PYTHONPATH='src'
$env:PYTHONIOENCODING='utf-8'
& 'G:/Languages/Anaconda/Anaconda/python.exe' -m raed_agritrust.cli data-qualify --config configs/data-qualification.json --run-id acquisition-20261024-03-qualification --stage all
& 'G:/Languages/Anaconda/Anaconda/python.exe' -m raed_agritrust.cli sources-check --ledger data/manifests/acquisition-20261024-03-qualification/sources.researched-20261009.json --as-of 2026-10-09
```

eligibility 阶段可断点续跑：删除 interim 下 eligibility-resume.json 即整段重算；
两阶段之间重复运行同 stage 得到相同业务结果（写入前拒绝覆盖既有 ledger 文件）。
