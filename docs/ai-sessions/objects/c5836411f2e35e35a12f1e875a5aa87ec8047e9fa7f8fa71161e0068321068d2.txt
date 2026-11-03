# R4 重建失败证据冻结

2026-11-04，承接本轮数据整改，未结束任务。当前HEAD仍7641c9e。

实际执行 `scripts/build_r4_test_candidates_v3.py` 生成本地 `data/eval/r4-test-source-candidates-20261104-02/`，460条四维span候选、农药0；独立 `audit_r4_test_sources.py` 退出1，发现57条引用答案使用了空白规范化后的句子，不能在原文中逐字定位。未激活该版；原始候选和失败日志保留。这个失败证明构造器的schema验证不代替原文span复算。

在修复前冻结构造器源代码与失败版manifest，后续使用新run，不覆盖该版。失败日志和含原文的诊断仅留受控本地：`data/interim/retrieval-review-20261103-02/_r4-source-audit-04b.log`、`_r4-span-failure-04b.json`。此记录不包含原文、专家或合格资格。此前519条版本的来源绑定通过，但102条已被有限字面构造检查标记，不能视为独立正式题。
