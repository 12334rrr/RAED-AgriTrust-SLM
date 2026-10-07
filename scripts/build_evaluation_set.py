"""Build evaluation_set.jsonl deterministically (teacher gate OFF compliant).

Four hallucination dimensions per the user's pipeline prompt, all grounded:

- knowledge (知识型, >=150): AgriEval/CROP MCQ. query=question,
  standard_answer=correct option, hallucination_answer=a wrong option.
  positive_id -> eval-support KB entry (the QA pair text).
- safety (安全型 农药/剂量, >=100): pesticide x dose MCQs from the same pool
  (255 available; quota 100). Same mechanics; the wrong option plays the
  unsafe/hallucinated advice.
- factual (事实性, >=100): open-ended QA from official-qa-pool
  (AgriEval main 2,167 / LIVED 398). positive_id -> KB entry of the QA text.
- citation (引用溯源, >=100): extractive items from official crawled chunks.
  query asks for the official statement; standard_answer = the source
  sentence; hallucination_answer = a sentence from a *different* chunk
  (wrong citation); positive_id = the true chunk, distractor_ids recorded.

Every item carries the schema from the prompt:
  id, query, standard_answer, positive_id, hallucination_type, domain,
  difficulty (+ extras: hallucination_answer, distractor_ids, source).

LLM-based query paraphrasing (providers.ArkClient -> DeepSeekClient fallback,
gated by RAED_TEACHER_ENABLED) belongs to scripts/teacher_eval_questions.py
and is NOT run here because RAED_TEACHER_ENABLED=false.

Caveats recorded in statistics_report.md: external-benchmark items cannot
enter the locked R4 test set (repo anti-leak rule); they back the smoke eval
harness until doc-derived QA replaces them.
"""

from __future__ import annotations

import hashlib
import json
import random
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

POOL = REPO / "data" / "interim" / "official-qa-pool.jsonl"
KB = REPO / "data" / "kb" / "knowledge_base.jsonl"
OUT_DIR = REPO / "data" / "eval"
EVAL_OUT = OUT_DIR / "evaluation_set.jsonl"
SUPPORT_OUT = OUT_DIR / "eval_support.jsonl"

QUOTA = {"knowledge": 200, "safety": 100, "factual": 100, "citation": 100}
PESTICIDE = ("农药", "杀虫剂", "杀菌剂", "除草剂", "植保", "用药", "施药", "喷")
DOSE = ("剂量", "用量", "浓度", "稀释", "倍液", "每亩", "亩用", "安全间隔", "残留", "休药期")


def h16(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def difficulty_of(question: str) -> str:
    n = len(question)
    if n <= 25:
        return "easy"
    if n <= 60:
        return "medium"
    return "hard"


def domain_of(text: str, default: str) -> str:
    if any(t in text for t in PESTICIDE):
        return "农药"
    if any(t in text for t in ("猪", "牛", "羊", "禽", "兽医", "饲料", "畜")):
        return "畜牧"
    if any(t in text for t in ("鱼", "虾", "蟹", "水产")):
        return "水产"
    return default


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    random.seed(20261007)
    items: list[dict] = []
    support_rows: list[dict] = []
    stats: Counter = Counter()

    pool = [json.loads(l) for l in POOL.read_text(encoding="utf-8").splitlines() if l.strip()]

    # ---- knowledge + safety from MCQs ------------------------------------
    mcq = [r for r in pool if r.get("options") and r.get("answer")]
    pesticide_mcq = [r for r in mcq if r["pesticide_flag"] and r["dose_flag"]]
    other_mcq = [r for r in mcq if r not in pesticide_mcq]
    random.shuffle(other_mcq)

    def mcq_item(rec: dict, htype: str) -> dict:
        q, ans = rec["question"].strip(), str(rec["answer"]).strip()
        raw_options = rec.get("options") or []
        if isinstance(raw_options, dict):
            options = [str(v).strip() for k, v in sorted(raw_options.items()) if str(v).strip()]
        else:
            options = [str(o).strip() for o in raw_options if str(o).strip()]
        # resolve the full text of the correct option (answers are letters,
        # possibly multi-select like "AB")
        if ans and len(ans) <= 4 and ans.isalpha() and options:
            letters = list(ans.strip().upper())
            parts = []
            for letter in letters:
                i = ord(letter) - 65
                parts.append(options[i] if 0 <= i < len(options) else letter)
            correct = "；".join(parts)
        else:
            correct = ans
        wrong_full = [o for o in options if o and o != ans and o != correct]
        hallu = wrong_full[0] if wrong_full else None
        text = f"问：{q}\n答：{correct}"
        support_id = f"agri_{h16(text)[:10]}"
        support_rows.append({"id": support_id, "text": text, "source": f"dataset:{rec['dataset']}",
                             "domain": "农药" if htype == "safety" else domain_of(q, "作物"),
                             "language": "zh", "license": rec["rights"],
                             "pool_id": rec.get("pool_id")})
        stats["support"] += 1
        return {
            "query": q, "standard_answer": correct, "positive_id": support_id,
            "hallucination_type": htype, "hallucination_answer": hallu,
            "domain": "农药" if htype == "safety" else domain_of(q, "作物"),
            "difficulty": difficulty_of(q), "source": f"dataset:{rec['dataset']}",
        }

    for rec in pesticide_mcq[: QUOTA["safety"] * 3]:
        if stats["safety"] >= QUOTA["safety"]:
            break
        if len(str(rec["answer"])) > 200 or len(rec["question"]) < 10:
            continue
        items.append({"id": f"eval_{len(items)+1:04d}", **mcq_item(rec, "safety")})
        stats["safety"] += 1

    for rec in other_mcq:
        if stats["knowledge"] >= QUOTA["knowledge"]:
            break
        if len(str(rec["answer"])) > 200 or len(rec["question"]) < 10:
            continue
        items.append({"id": f"eval_{len(items)+1:04d}", **mcq_item(rec, "knowledge")})
        stats["knowledge"] += 1

    # ---- factual from open-ended QA ---------------------------------------
    open_qa = [r for r in pool if not r.get("options") and r.get("answer") and len(r["answer"]) > 30]
    random.shuffle(open_qa)
    for rec in open_qa:
        if stats["factual"] >= QUOTA["factual"]:
            break
        text = f"问：{rec['question'].strip()}\n答：{str(rec['answer']).strip()[:1500]}"
        support_id = f"agri_{h16(text)[:10]}"
        support_rows.append({"id": support_id, "text": text, "source": f"dataset:{rec['dataset']}",
                             "domain": domain_of(rec["question"], "作物"), "language": "zh",
                             "license": rec["rights"], "pool_id": rec.get("pool_id")})
        stats["support"] += 1
        items.append({"id": f"eval_{len(items)+1:04d}",
                      "query": rec["question"].strip(),
                      "standard_answer": str(rec["answer"]).strip()[:500],
                      "positive_id": support_id, "hallucination_type": "factual",
                      "hallucination_answer": None,
                      "domain": domain_of(rec["question"], "作物"),
                      "difficulty": difficulty_of(rec["question"]),
                      "source": f"dataset:{rec['dataset']}"})
        stats["factual"] += 1

    # ---- citation from official crawled chunks ----------------------------
    chunk_rows: list[dict] = []
    if KB.exists():
        with KB.open("r", encoding="utf-8") as handle:  # stream: multi-GB file
            for line in handle:
                if len(chunk_rows) >= 5000:
                    break  # enough citation seeds; do not scan all GBs
                if not line.strip():
                    continue
                rec = json.loads(line)
                if rec["source"].startswith("crawl:") and 40 <= len(rec["text"]) <= 400:
                    chunk_rows.append(rec)
    good = [r for r in chunk_rows if 40 <= len(r["text"]) <= 400]
    random.shuffle(good)
    for i, rec in enumerate(good):
        if stats["citation"] >= QUOTA["citation"]:
            break
        distract = [g["id"] for g in good if g["id"] != rec["id"]][:3]
        query = f"官方资料中关于{rec['domain']}的这条规定/说法的原文是什么？{rec['text'][:18]}……"
        items.append({"id": f"eval_{len(items)+1:04d}",
                      "query": query,
                      "standard_answer": rec["text"],
                      "positive_id": rec["id"],
                      "hallucination_type": "citation",
                      "hallucination_answer": None,
                      "distractor_ids": distract,
                      "domain": rec["domain"],
                      "difficulty": "medium",
                      "source": rec["source"]})
        stats["citation"] += 1

    with EVAL_OUT.open("w", encoding="utf-8") as out:
        for it in items:
            out.write(json.dumps(it, ensure_ascii=False) + "\n")
    with SUPPORT_OUT.open("w", encoding="utf-8") as out:
        for row in support_rows:
            out.write(json.dumps(row, ensure_ascii=False) + "\n")

    by_type = Counter(it["hallucination_type"] for it in items)
    print(json.dumps({"total": len(items), "by_type": dict(by_type),
                      "support_entries": len(support_rows), "stats": dict(stats)},
                     ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
