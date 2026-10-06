"""Reconcile the two pesticide counts for AgriEval and show what the rows contain.

The first acquisition report counted 1,640 pesticide-related choice questions
using a keyword set that mixed pesticide words with generic ones (剂量, 浓度,
用药量, 施药, 残留). Those generic words occur in non-pesticide contexts, so the
number was an overcount. This script prints both counts and the actual rows, so
the difference can be checked rather than taken on trust.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DATASET = REPO / "data" / "raw" / "YanPioneer-AgriEval-46f9280" / "Dataset"

LOOSE = re.compile(r"农药|药剂|杀虫|杀菌|除草|施药|用药量|稀释|倍液|残留|剂量|浓度|安全间隔|禁用|限用")
STRICT = re.compile(
    r"农药|杀虫剂|杀菌剂|除草剂|杀螨剂|杀虫|杀菌|除草|杀螨"
    r"|吡虫啉|多菌灵|草甘膦|敌敌畏|氧乐果|毒死蜱|阿维菌素|百菌清|代森锰锌"
    r"|三环唑|稻瘟灵|井冈霉素|杀虫单|辛硫磷|乐果|马拉硫磷|甲拌磷|克百威"
)
DOSE = re.compile(r"剂量|用量|浓度|稀释|倍液|每亩|公顷|拌种|喷施|施药量")
SAFETY = re.compile(r"中毒|解毒|防护|残留|禁用|限用|安全间隔|误服|急救|防护服|人畜")


def load(path: Path):
    text = path.read_text(encoding="utf-8")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return [json.loads(line) for line in text.splitlines() if line.strip()]


def main() -> int:
    choice = load(DATASET / "simple_merged_choice_v8_2(shuffle).json")
    open_q = load(DATASET / "simple_merged_question_v4_2(main).json")

    report: dict = {}
    for name, rows in (("choice", choice), ("open", open_q)):
        loose = [r for r in rows if LOOSE.search(str(r.get("question", "")))]
        strict = [r for r in rows if STRICT.search(str(r.get("question", "")))]
        both = [r for r in strict if DOSE.search(str(r.get("question", "")))]
        safety = [r for r in strict if SAFETY.search(str(r.get("question", "")))]
        report[name] = {
            "rows": len(rows),
            "loose_keyword_count": len(loose),
            "strict_keyword_count": len(strict),
            "strict_and_dose": len(both),
            "strict_and_safety": len(safety),
            "strict_and_dose_and_safety": len(
                [r for r in both if SAFETY.search(str(r.get("question", "")))]),
        }
        if name == "choice":
            report["choice"]["dose_samples"] = [
                {"q": str(r.get("question", ""))[:110],
                 "options": " | ".join(f"{k}.{v}" for k, v in (r.get("options") or {}).items())[:150],
                 "answer": str(r.get("answer", ""))}
                for r in both[:8]
            ]
            report["choice"]["strict_samples"] = [
                {"q": str(r.get("question", ""))[:110], "answer": str(r.get("answer", ""))}
                for r in strict[:6]
            ]
        else:
            report[name]["strict_samples"] = [
                {"q": str(r.get("question", ""))[:110],
                 "a": str(r.get("answer", ""))[:160]}
                for r in strict[:5]
            ]

    # What the loose-but-not-strict rows actually are, to show what inflated the count.
    loose_only = [r for r in choice
                  if LOOSE.search(str(r.get("question", "")))
                  and not STRICT.search(str(r.get("question", "")))]
    report["choice"]["loose_only_examples"] = [
        {"q": str(r.get("question", ""))[:110]} for r in loose_only[:8]
    ]
    report["choice"]["loose_only_count"] = len(loose_only)

    sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
