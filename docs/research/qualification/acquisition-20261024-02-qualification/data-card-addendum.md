# 数据卡附录：资格审核运行（acquisition-20261024-02-qualification）

- 本运行不产生新训练数据；所有正文与候选仍留在基线隔离区。新增对象为：权利台账（Git）、权利研究证据包（本地）、
  资格 sidecar（本地，5,337,025 记录 × 6 用途）、专家审核包（本地，含候选正文预览）、报告（Git，仅汇总）。
- 资格 sidecar 的坐标约定与基线一致：normalized 正文 Unicode 字符半开区间 [char_start, char_end)。
- 泄漏态势继承基线 v3：来源族/近重复组 split 绑定、基准与测试排除（benchmark_or_eval_origin_excluded）
  原样保留在资格判定原因码中；本轮未新增任何派生问答或改写，无新泄漏面。
- 台账 schema qualification-rights-ledger-v1；研究证据 schema rights-research-v1；
  资格 sidecar schema eligibility-sidecar-v1；机器研究身份 automated-ai-research，全部待人工确认。
