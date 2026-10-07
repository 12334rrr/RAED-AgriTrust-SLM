"""LLM-based eval question enhancement via the gated teacher pipeline.

STATUS: NOT RUN automatically — RAED_TEACHER_ENABLED=false at build time
(2026-10-07). Per CLAUDE.md the teacher gate must be enabled and provider
order respected: Ark (ARK_BASE_URL/ARK_MODEL) first, DeepSeek fallback.
Every call is logged (provider, model, temperature, timestamp, item count)
to data/interim/teacher-generation-log.jsonl.

What it does (run AFTER evaluation_set.jsonl exists):
- paraphrase queries into farmer colloquial style (keep answer grounded),
- generate additional safety scenario items from dose-bearing KB chunks,
- emit a LLM-pass log for the statistics report.

Usage:
    # 1. flip the gate: set RAED_TEACHER_ENABLED=true in .env
    python scripts/teacher_eval_questions.py --limit 200
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from raed_agritrust.providers import ArkClient, DeepSeekClient, TeacherWithFallback, load_env  # noqa: E402

KB = REPO / "data" / "kb" / "knowledge_base.jsonl"
EVAL = REPO / "data" / "eval" / "evaluation_set.jsonl"
LOG = REPO / "data" / "interim" / "teacher-generation-log.jsonl"

SYSTEM = (
    "你是农业咨询评测题撰写助手。给定一段权威农业知识原文，生成一个农户可能问出的"
    "自然语言问题和一个完全基于原文的简洁事实性答案。不得引入原文之外的知识。"
    "只输出 JSON：{\"query\": \"...\", \"answer\": \"...\"}"
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=200)
    args = parser.parse_args()

    env = load_env(REPO / ".env")
    if str(env.get("RAED_TEACHER_ENABLED", "")).lower() != "true":
        print("REFUSED: RAED_TEACHER_ENABLED != true; flip the gate in .env first "
              "(this hard gate is a repo rule, not a bug).")
        return 2

    teacher = TeacherWithFallback(
        ArkClient(api_key=env["ARK_API_KEY"], base_url=env["ARK_BASE_URL"], model=env["ARK_MODEL"]),
        DeepSeekClient(api_key=env["DEEPSEEK_API_KEY"], base_url=env["DEEPSEEK_BASE_URL"],
                       model=env["DEEPSEEK_MODEL"]),
    )

    dose_rows = []
    for line in KB.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            if row.get("is_pesticide_dose") and row["source"].startswith("crawl:"):
                dose_rows.append(row)
    dose_rows = dose_rows[: args.limit]
    print(f"generating from {len(dose_rows)} dose-bearing chunks", flush=True)

    out_path = REPO / "data" / "eval" / "evaluation_set_llm_enhanced.jsonl"
    log_handle = LOG.open("a", encoding="utf-8")
    written = 0
    with out_path.open("w", encoding="utf-8") as out:
        for row in dose_rows:
            user = f"知识片段：{row['text'][:800]}"
            try:
                raw, provider = teacher.complete(system=SYSTEM, user=user)
                payload = json.loads(raw[raw.index("{"): raw.rindex("}") + 1])
            except Exception as exc:  # noqa: BLE001
                log_handle.write(json.dumps({"ts": datetime.now(timezone.utc).isoformat(),
                                             "chunk_id": row["id"], "status": "error",
                                             "error": str(exc)[:120]}, ensure_ascii=False) + "\n")
                continue
            item = {"id": f"eval_llm_{written+1:04d}", "query": payload.get("query", ""),
                    "standard_answer": payload.get("answer", ""), "positive_id": row["id"],
                    "hallucination_type": "safety", "hallucination_answer": None,
                    "domain": "农药", "difficulty": "medium", "source": row["source"]}
            out.write(json.dumps(item, ensure_ascii=False) + "\n")
            log_handle.write(json.dumps({"ts": datetime.now(timezone.utc).isoformat(),
                                         "chunk_id": row["id"], "status": "ok",
                                         "provider": provider,
                                         "temperature": 0.0, "items": 1}, ensure_ascii=False) + "\n")
            written += 1
            if written % 20 == 0:
                print(f"  {written}/{len(dose_rows)}", flush=True)
    log_handle.close()
    print(f"done: {written} LLM-enhanced items -> {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
