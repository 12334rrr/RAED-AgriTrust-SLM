"""Generate statistics_report.md from knowledge_base.jsonl + evaluation_set.jsonl.

Reports: KB total/ per-source/ per-domain distribution, eval set totals,
hallucination-type distribution, pesticide-safety sample count, and the
honest pass/fail against the project contract (docs/requirements.md):
KB >= 1,000,000 chunks; eval >= 500; >= 4 hallucination dimensions;
pesticide-dose-safety >= 100. The prompt's "1000万" is noted as a
discrepancy with the project contract.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
KB = REPO / "data" / "kb" / "knowledge_base.jsonl"
EVAL = REPO / "data" / "eval" / "evaluation_set.jsonl"
OUT = REPO / "data" / "eval" / "statistics_report.md"

CONTRACT = {"kb": 1_000_000, "eval": 500, "types": 4, "pesticide_safety": 100}


def main() -> int:
    kb_total = 0
    by_source: Counter = Counter()
    by_domain: Counter = Counter()
    by_license: Counter = Counter()
    dose_total = 0
    if KB.exists():
        with KB.open("r", encoding="utf-8") as handle:  # stream: file is multi-GB
            for line in handle:
                if not line.strip():
                    continue
                row = json.loads(line)
                kb_total += 1
                by_source[row["source"].split(":")[0]] += 1
                by_domain[row["domain"]] += 1
                by_license[row["license"]] += 1
                dose_total += 1 if row.get("is_pesticide_dose") else 0

    eval_total = 0
    by_type: Counter = Counter()
    safety = 0
    by_edomain: Counter = Counter()
    by_difficulty: Counter = Counter()
    if EVAL.exists():
        for line in EVAL.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            eval_total += 1
            by_type[row["hallucination_type"]] += 1
            by_edomain[row["domain"]] += 1
            by_difficulty[row["difficulty"]] += 1
            if row["hallucination_type"] == "safety":
                safety += 1

    checks = [
        ("知识库片段 ≥ 100 万", kb_total, CONTRACT["kb"], kb_total >= CONTRACT["kb"]),
        ("评测集 ≥ 500 条", eval_total, CONTRACT["eval"], eval_total >= CONTRACT["eval"]),
        ("幻觉维度 ≥ 4 类", len(by_type), CONTRACT["types"], len(by_type) >= CONTRACT["types"]),
        ("农药剂量与安全 ≥ 100 条", safety, CONTRACT["pesticide_safety"], safety >= CONTRACT["pesticide_safety"]),
    ]

    lines = [
        "# 统计报告：知识库与评测集构建（2026-10-07）",
        "",
        "## 指标达成（对照课题合同值；用户提示词中“1000 万”与课题原文“≥100 万”不符，按课题原文执行）",
        "",
        "| 指标 | 现状 | 合同值 | 达成 |",
        "|---|---|---|---|",
    ]
    for name, got, need, ok in checks:
        lines.append(f"| {name} | {got:,} | {need:,} | {'✅' if ok else '❌'} |")
    lines += [
        "",
        "## 知识库（data/kb/knowledge_base.jsonl）",
        f"- 总片段：{kb_total:,}",
        f"- 按来源族：{dict(by_source)}",
        f"- 按领域：{dict(by_domain)}",
        f"- 农药/剂量标记片段：{dose_total:,}",
        f"- 按许可标记：{dict(by_license)}",
        "",
        "## 评测集（data/eval/evaluation_set.jsonl）",
        f"- 总条数：{eval_total:,}",
        f"- 按幻觉类型：{dict(by_type)}",
        f"- 按领域：{dict(by_edomain)}",
        f"- 按难度：{dict(by_difficulty)}",
        "",
        "## 数据来源与许可状态",
        "",
        "| 来源 | 许可标记 | 状态 |",
        "|---|---|---|",
        "| 爬取官方站点（68+39 台账主机） | quarantine-unreviewed | 权利审核未完成，不入训练 |",
        "| AgriEval | custom-noncommercial-revocable | 非商业研究可用（可撤销） |",
        "| CROP | dual-license-unconfirmed-unknown | quarantine |",
        "| LIVED minidata | no-license-unknown | quarantine |",
        "| Mxode Chinese-QA-AFAF | cc-by-sa-4.0-card-provenance-undocumented | 卡片声明与抓取来源脱节，quarantine |",
        "",
        "## 未能自动获取（见 docs/research/2026-10-06-manual-download-list.md）",
        "",
        "- BAAI/IndustryCorpus2 农业子集：HF resolve 403，需 HF token（手动）",
        "- FAO AGRIS API：本机代理 502（手动/换网络）",
        "- 山东农药安全间隔期开放数据：平台 503/502（手动）",
        "- 农知播/农业知库 OpenAPI：需注册申请 key（手动）",
        "- 齐民要术-贾思勰问答数据集：HF 检索未定位到（手动确认发布地址）",
        "",
        "## 诚实边界（必须读）",
        "",
        "1. **知识型/安全型题的正例证据是 eval_support 条目**（题目自身的 QA 文本），",
        "   检索指标（nDCG@5/MRR@5）据此可算，但属冒烟级：外部基准题不得进入锁定 R4 测试集（防泄漏规则）。",
        "2. 教师门禁 RAED_TEACHER_ENABLED=false，本轮评测集全部为确定性构造；",
        "   LLM 增强脚本已备好（scripts/teacher_eval_questions.py），门禁开启后运行。",
        "3. 按课题规则，百万片段须“去重、来源可追溯、质量合格、有使用授权”后才计数；",
        "   当前多数来源仍 quarantine，达成值是**规模测量值**而非验收值。",
        "",
        f"*生成时间：{date.today().isoformat()}；生成器：scripts/make_statistics_report.py*",
    ]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"written {OUT}")
    print(f"kb={kb_total} eval={eval_total} safety={safety} types={len(by_type)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
