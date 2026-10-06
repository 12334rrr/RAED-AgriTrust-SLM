"""Convert already-acquired official datasets into one auditable QA pool.

User directive (2026-10-06): official datasets first; only crawl the web for
what they do not cover. This script turns every usable *text* QA item from the
acquired datasets into a single provenance-tagged JSONL pool:

- AgriEval (YanPioneer, commit 46f9280): main choice 14,500 + main question
  2,167 + rag variants 1,074 + 541. License: custom community agreement,
  non-commercial use granted, revocable (see Dataset/ agreement in repo).
- CROP (RenqiChen, commit bbc4707): crop_benchmark.json MCQ. LICENSE
  Apache-2.0 + LICENSE-CC-BY-NC 4.0 dual; data/README mapping unconfirmed ->
  rights stay unknown, pool items tagged accordingly.
- LIVED (llmlivestock, commit 42934b9) minidata: 998 Chinese livestock QA.
  No LICENSE file -> rights unknown, internal measurement only.
- AgMMU (image-dependent) and KrishokChat (Bengali) are excluded by design.

Every output line carries dataset, ledger source_id, origin file, item id,
question/answer/options, language guess, and pesticide/dose flags so the R2
(distill seed) and R4 (eval item) quotas can be counted honestly. Nothing here
is training data yet: all ledger records remain quarantine.

Standard library only.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "data" / "interim" / "official-qa-pool.jsonl"

PESTICIDE = re.compile(
    r"农药|杀虫剂|杀菌剂|除草剂|杀螨|杀虫|杀菌|除草|吡虫啉|多菌灵|草甘膦|敌敌畏|氧乐果"
    r"|毒死蜱|阿维菌素|百菌清|代森锰锌|三环唑|稻瘟灵|井冈霉素|辛硫磷|乐果|氯虫|甲维盐"
    r"|虱螨脲|茚虫威|植保|用药|施药|喷药"
)
DOSE = re.compile(
    r"剂量|用量|浓度|稀释|倍液|每亩|亩用|公顷|克/亩|毫升/亩|g/亩|ml/亩|有效成分|拌种|喷施"
    r"|安全间隔|休药期|残留|MRL"
)

SOURCES = {
    "AgriEval": {
        "source_id": "disc-301b9af9eba47e62",
        "rights": "custom-noncommercial-revocable",
        "files": {
            "choice_main": REPO / "data/raw/YanPioneer-AgriEval-46f9280/Dataset/simple_merged_choice_v8_2(shuffle).json",
            "question_main": REPO / "data/raw/YanPioneer-AgriEval-46f9280/Dataset/simple_merged_question_v4_2(main).json",
            "choice_rag": REPO / "data/raw/YanPioneer-AgriEval-46f9280/Dataset/simple_merged_choice_v6_5(rag).json",
            "question_rag": REPO / "data/raw/YanPioneer-AgriEval-46f9280/Dataset/simple_merged_question_v2_2(rag).json",
        },
    },
    "CROP": {
        "source_id": "disc-48711129859d3c07",
        "rights": "dual-license-unconfirmed-unknown",
        "files": {
            "benchmark": REPO / "data/raw/hf/crop_benchmark.json",
        },
    },
    "LIVED": {
        "source_id": "disc-0498f6ccda10ab7f",
        "rights": "no-license-unknown",
        "files": {
            "mcq": REPO / "data/raw/llmlivestock-LIVED-42934b9/minidata/multiple-choice.json",
            "judgment": REPO / "data/raw/llmlivestock-LIVED-42934b9/minidata/judgment.json",
            "completion": REPO / "data/raw/llmlivestock-LIVED-42934b9/minidata/completion.json",
            "open": REPO / "data/raw/llmlivestock-LIVED-42934b9/minidata/open-ended.json",
        },
    },
}


def sha16(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def iter_items() -> "iter[tuple[dict, str, str, str]]":
    """Yield (raw_item, dataset, file_key, origin_file_name)."""
    for dataset, spec in SOURCES.items():
        for file_key, path in spec["files"].items():
            if not path.exists():
                yield {"__missing__": str(path)}, dataset, file_key, str(path)
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                yield {"__error__": f"{type(exc).__name__}: {exc}"}, dataset, file_key, str(path)
                continue
            if not isinstance(data, list):
                continue
            for idx, item in enumerate(data):
                yield item, dataset, file_key, path.name


def normalize(item: dict, dataset: str, file_key: str, origin: str) -> dict | None:
    if dataset == "AgriEval" or (dataset == "CROP" and file_key == "benchmark"):
        question = (item.get("question") or item.get("Question") or "").strip()
        options = item.get("options")
        if options is None:  # CROP: Option A..D layout
            options = [item.get(f"Option {c}") for c in "ABCD" if item.get(f"Option {c}")]
        answer = item.get("answer") or item.get("Answer") or ""
        qtype = item.get("question_type") or item.get("type") or ("mcq" if options else "open")
        if not question:
            return None
        return {
            "item_id": item.get("id") or f"{file_key}-{sha16(question)[:10]}",
            "question": question,
            "options": options or None,
            "answer": str(answer).strip(),
            "qtype": qtype,
            "domain": item.get("domain"), "cls": item.get("class"),
        }
    if dataset == "LIVED":
        if file_key == "mcq":
            question = (item.get("question") or "").strip()
            options = [item.get(c) for c in "ABCD" if item.get(c)]
            if not question:
                return None
            return {"item_id": f"{file_key}-{sha16(question)[:10]}", "question": question,
                    "options": options, "answer": str(item.get("answer", "")).strip(),
                    "qtype": "mcq", "domain": None, "cls": None}
        answer = item.get("answers") or item.get("answer") or ""
        if isinstance(answer, list):
            answer = " ".join(str(a) for a in answer)
        question = (item.get("question") or "").strip()
        if not question:
            return None
        return {"item_id": f"{file_key}-{sha16(question)[:10]}", "question": question,
                "options": None, "answer": str(answer).strip(),
                "qtype": file_key, "domain": None, "cls": None}
    return None


def main() -> int:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    stats: Counter = Counter()
    written = 0
    with OUT.open("w", encoding="utf-8") as out:
        for raw, dataset, file_key, origin in iter_items():
            if "__missing__" in raw or "__error__" in raw:
                stats[f"{dataset}/{file_key}:LOAD_ERROR"] += 1
                print(f"  {dataset}/{file_key}: {raw}", file=sys.stderr)
                continue
            norm = normalize(raw, dataset, file_key, origin)
            if norm is None:
                stats[f"{dataset}/{file_key}:SKIP"] += 1
                continue
            text = norm["question"] + " " + (norm["answer"] or "")
            text += " " + " ".join(norm["options"] or [])
            record = {
                "pool_id": f"{dataset}-{sha16(norm['question'] + str(norm['item_id']))[:12]}",
                "dataset": dataset,
                "source_id": SOURCES[dataset]["source_id"],
                "rights": SOURCES[dataset]["rights"],
                "origin_file": origin,
                "file_key": file_key,
                **norm,
                "pesticide_flag": bool(PESTICIDE.search(text)),
                "dose_flag": bool(DOSE.search(text)),
                "rights_status": "quarantine",
            }
            out.write(json.dumps(record, ensure_ascii=False) + "\n")
            stats[f"{dataset}/{file_key}"] += 1
            if record["pesticide_flag"]:
                stats[f"{dataset}:pesticide"] += 1
            if record["pesticide_flag"] and record["dose_flag"]:
                stats[f"{dataset}:pesticide+dose"] += 1
            if not record["options"]:
                stats[f"{dataset}:open_ended"] += 1
            written += 1

    print(json.dumps({"written": written, "out": str(OUT.relative_to(REPO)),
                      "stats": dict(stats)}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
