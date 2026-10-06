"""Generate consultation-style evaluation questions with a gated teacher.

The pipeline this script exercises is the one the topic requires for R4:

    seed (downloaded benchmark item) -> teacher (Ark, DeepSeek fallback)
    -> strict JSON output -> rule-based filters -> validated question set

Rules it enforces by construction:

* The teacher gate (``RAED_TEACHER_ENABLED``) is honoured through the provider
  classes; this script never talks to a provider on its own.
* Every output row records which provider produced it, the model, the seed it
  came from and the timestamp, so a batch can be audited later.
* Generated rows are marked as AgriEval derivatives: the source licence allows
  non-commercial derivatives with attribution, and the project forbids external
  benchmark material from entering training data or the retrieval index. These
  rows are evaluation-only.
* Filtering is rule-based, not model-judged: JSON parses, required fields are
  present, the question is Chinese and long enough, duplicates are dropped, and
  an answerable question must carry a non-empty answer.

Usage:
    PYTHONPATH=src python scripts/generate_eval_questions.py \
        --seeds data/raw/YanPioneer-AgriEval-*/Dataset/simple_merged_choice_v8_2(shuffle).json \
        --count 100 --out data/interim/generated-questions.jsonl
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from raed_agritrust.providers import (
    ArkClient,
    DeepSeekClient,
    ProviderError,
    TeacherWithFallback,
    load_env,
)

SYSTEM_PROMPT = (
    "你是农业评测题构建助手。只依据给定的种子题目所考察的农业知识点，把它改写成一道"
    "面向基层农技人员或农户咨询场景的中文问答题。规则："
    "1) 不得编造种子中不存在的农药剂量、浓度、登记作物或安全间隔期；"
    "2) 不得输出内部推理过程；"
    "3) 严格只输出一个 JSON 对象，字段为 question、answer、key_conditions、"
    "evidence_note、answerable、topic、needs_context；"
    "4) 若种子信息不足以支撑一个可靠的答案，把 answerable 设为 false 并在 needs_context "
    "里说明缺少什么（这同样是有价值的评测样本）。"
)

USER_TEMPLATE = (
    "种子题目：\n{seed_block}\n\n"
    "请改写成一道农户/农技员咨询场景的中文问答，并严格只输出 JSON。"
)

REQUIRED_FIELDS = ("question", "answer", "key_conditions", "evidence_note",
                   "answerable", "topic", "needs_context")
MIN_QUESTION_CHARS = 12
MAX_QUESTION_CHARS = 500


def pesticide_seeds(items: list[dict], limit: int) -> list[dict]:
    """Pick seed items whose text mentions pesticide handling."""
    pattern = re.compile(r"农药|药剂|杀虫|杀菌|除草|施药|用药|稀释|倍液|残留|剂量|浓度|安全间隔|禁用|限用")
    picked = [item for item in items if pattern.search(json.dumps(item, ensure_ascii=False))]
    return picked[:limit]


def seed_block(item: dict) -> str:
    parts = [f"题干：{item.get('question', '')}"]
    options = item.get("options")
    if isinstance(options, dict) and options:
        parts.append("选项：" + "；".join(f"{k}. {v}" for k, v in options.items()))
    answer = item.get("answer")
    if answer:
        parts.append(f"参考答案：{answer}")
    return "\n".join(parts)


def validate(row: dict) -> str | None:
    """Return a rejection reason, or None when the row passes every rule."""
    for field in REQUIRED_FIELDS:
        if field not in row:
            return f"missing_field:{field}"
    question = row.get("question")
    if not isinstance(question, str) or not MIN_QUESTION_CHARS <= len(question.strip()) <= MAX_QUESTION_CHARS:
        return "question_length"
    chinese = len(re.findall(r"[一-鿿]", question))
    if chinese < 6:
        return "not_chinese"
    if "json" in question.lower() or question.count("{") > 0:
        return "prompt_leakage"
    if not isinstance(row.get("key_conditions"), list):
        return "key_conditions_not_list"
    answerable = row.get("answerable")
    if not isinstance(answerable, bool):
        return "answerable_not_bool"
    if answerable and not str(row.get("answer", "")).strip():
        return "answerable_without_answer"
    if not str(row.get("topic", "")).strip():
        return "missing_topic"
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--temperature", type=float, default=0.3)
    parser.add_argument("--seed-offset", type=int, default=0,
                        help="skip this many pesticide seeds before starting")
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    env = load_env(root / ".env")
    gate = env.get("RAED_TEACHER_ENABLED", "").strip().lower() == "true"
    teacher = TeacherWithFallback(
        primary=ArkClient(
            api_key=env.get("ARK_API_KEY", ""),
            base_url=env.get("ARK_BASE_URL", "https://ark.cn-beijing.volces.com/api/v3"),
            model=env.get("ARK_MODEL", ""),
            teacher_enabled=gate,
        ),
        fallback=DeepSeekClient(
            api_key=env.get("DEEPSEEK_API_KEY", ""),
            base_url=env.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
            model=env.get("DEEPSEEK_MODEL", "deepseek-chat"),
            teacher_enabled=gate,
        ),
    )

    seeds = json.loads(args.seeds.read_text(encoding="utf-8"))
    pool = pesticide_seeds(seeds, limit=len(seeds))[args.seed_offset:]
    if len(pool) < args.count:
        print(f"NOT_ENOUGH_SEEDS need={args.count} have={len(pool)}")
        return 2

    rows: list[dict] = []
    rejected: list[dict] = []
    seen_questions: set[str] = set()
    started = time.time()

    for index, seed in enumerate(pool):
        if len(rows) >= args.count:
            break
        prompt = USER_TEMPLATE.format(seed_block=seed_block(seed))
        try:
            text, provider = teacher.complete(SYSTEM_PROMPT, prompt, temperature=args.temperature)
        except ProviderError as error:
            rejected.append({"seed_index": index, "stage": "provider",
                             "reason": str(error)[:300]})
            continue
        text = text.strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.S).strip()
        try:
            row = json.loads(text)
        except json.JSONDecodeError as error:
            rejected.append({"seed_index": index, "stage": "json", "provider": provider,
                             "reason": str(error)[:200]})
            continue
        reason = validate(row)
        if reason:
            rejected.append({"seed_index": index, "stage": "validate", "provider": provider,
                             "reason": reason})
            continue
        key = re.sub(r"\s+", "", str(row["question"]))
        if key in seen_questions:
            rejected.append({"seed_index": index, "stage": "dedup", "provider": provider,
                             "reason": "duplicate_question"})
            continue
        seen_questions.add(key)
        rows.append({
            "row_id": len(rows) + 1,
            "question": row["question"],
            "answer": row["answer"],
            "key_conditions": row["key_conditions"],
            "evidence_note": row["evidence_note"],
            "answerable": row["answerable"],
            "needs_context": row["needs_context"],
            "topic": row["topic"],
            "source_family": "agrieval-derived",
            "source_seed_id": seed.get("id"),
            "licence_note": "AgriEval 数据社区许可协议（非商业衍生，须显著标注）",
            "generated_by": provider,
            "model": env.get("ARK_MODEL", "") if provider == "ark" else env.get("DEEPSEEK_MODEL", ""),
            "temperature": args.temperature,
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        })

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    summary = {
        "requested": args.count,
        "accepted": len(rows),
        "rejected": len(rejected),
        "rejection_reasons": sorted({r["reason"].split(":")[0] for r in rejected}),
        "providers": sorted({row["generated_by"] for row in rows}),
        "answerable_true": sum(1 for row in rows if row["answerable"]),
        "elapsed_seconds": round(time.time() - started, 1),
        "out": str(args.out),
        "gate": "RAED_TEACHER_ENABLED=true",
        "note": "外部基准衍生样本：仅作评测用途，禁止进入训练数据或检索索引",
    }
    (args.out.parent / "generated-questions-summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(f"accepted={len(rows)} rejected={len(rejected)} providers={summary['providers']}")
    return 0 if len(rows) >= args.count else 1


if __name__ == "__main__":
    sys.exit(main())
