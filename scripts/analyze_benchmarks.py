"""Content-level analysis of the five downloaded agricultural benchmarks.

The acquisition report answered "how many rows and under what licence". This
script answers the question that matters for using them: what is actually inside,
how good is it, and where do the sets overlap with each other.

Output is JSON on stdout so it can be diffed between runs. Nothing here reads the
clock or a network, and no model is called.
"""

from __future__ import annotations

import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
RAW = REPO / "data" / "raw"

CROPS = {
    "水稻": ("水稻", "稻", "rice"), "小麦": ("小麦", "麦"), "玉米": ("玉米", "corn", "maize"),
    "马铃薯": ("马铃薯", "土豆"), "大豆": ("大豆", "黄豆"), "油菜": ("油菜",),
    "棉花": ("棉花",), "蔬菜": ("蔬菜", "番茄", "黄瓜", "白菜", "辣椒", "茄子", "萝卜"),
    "果树": ("果树", "苹果", "梨", "桃", "葡萄", "柑橘", "枣", "香蕉"),
    "茶树": ("茶树", "茶叶", "茶园"), "烟草": ("烟草",), "甘蔗": ("甘蔗",),
    "花生": ("花生",), "甘薯": ("甘薯", "红薯", "地瓜"), "苜蓿": ("苜蓿",),
}

PESTICIDE_WORDS = (
    "农药", "杀虫", "杀菌", "除草", "杀螨", "杀虫剂", "杀菌剂", "除草剂",
    "吡虫啉", "多菌灵", "草甘膦", "敌敌畏", "氧乐果", "毒死蜱", "阿维菌素",
    "百菌清", "代森锰锌", "三环唑", "稻瘟灵", "井冈霉素", "杀虫单", "辛硫磷",
)
DOSE_WORDS = ("剂量", "用量", "浓度", "稀释", "倍液", "安全间隔", "施药", "喷施", "拌种", "每亩")
SAFETY_WORDS = ("中毒", "解毒", "防护", "残留", "禁用", "限用", "安全间隔", "误服", "急救", "防护服")
DUMP_OPTIONS = ("以上都是", "以上都对", "以上均", "以上都不", "都不正确", "全部正确", "以上答案")

WEEDING = re.compile(r"[\s　]+")
CJK = re.compile(r"[一-鿿]")


def load(path: Path):
    text = path.read_text(encoding="utf-8")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return [json.loads(line) for line in text.splitlines() if line.strip()]


def norm(text: str) -> str:
    return WEEDING.sub("", unicodedata.normalize("NFKC", str(text))).strip()


def crop_hits(text: str) -> list[str]:
    found = []
    for crop, keys in CROPS.items():
        if any(key in text for key in keys):
            found.append(crop)
    return found


def length_stats(values: list[int]) -> dict:
    if not values:
        return {}
    ordered = sorted(values)
    return {
        "min": ordered[0], "max": ordered[-1],
        "mean": round(sum(ordered) / len(ordered), 1),
        "p50": ordered[len(ordered) // 2],
        "p90": ordered[int(len(ordered) * 0.9)],
    }


def analyze_agrieval() -> dict:
    base = RAW / "YanPioneer-AgriEval-46f9280" / "Dataset"
    choice = load(base / "simple_merged_choice_v8_2(shuffle).json")
    open_q = load(base / "simple_merged_question_v4_2(main).json")
    out: dict = {}

    qlens = [len(str(row.get("question", ""))) for row in choice]
    option_counts = Counter(len(row.get("options") or {}) for row in choice)
    answers = Counter(str(row.get("answer", "")).strip().upper() for row in choice)
    qtypes = Counter(str(row.get("question_type", "")) for row in choice)
    types = Counter(str(row.get("type", "")) for row in choice)

    seen: dict[str, int] = {}
    dupes = 0
    for row in choice:
        key = norm(row.get("question", ""))
        if key in seen:
            dupes += 1
        else:
            seen[key] = 1

    dump = sum(1 for row in choice
               if any(word in json.dumps(row.get("options") or {}, ensure_ascii=False)
                      for word in DUMP_OPTIONS))

    crop_counter: Counter = Counter()
    for row in choice:
        crop_counter.update(crop_hits(str(row.get("question", ""))))

    pest_rows = [row for row in choice
                 if any(word in str(row.get("question", "")) for word in PESTICIDE_WORDS)]
    dose_rows = [row for row in pest_rows
                 if any(word in str(row.get("question", "")) for word in DOSE_WORDS)]
    safety_rows = [row for row in pest_rows
                   if any(word in str(row.get("question", "")) for word in SAFETY_WORDS)]
    pest_crops: Counter = Counter()
    for row in pest_rows:
        pest_crops.update(crop_hits(str(row.get("question", ""))))
    named_pesticides: Counter = Counter()
    for row in pest_rows:
        blob = str(row.get("question", ""))
        for word in PESTICIDE_WORDS:
            if word in blob and word not in ("农药", "杀虫", "杀菌", "除草", "杀螨"):
                named_pesticides[word] += 1

    out["choice"] = {
        "rows": len(choice),
        "question_length": length_stats(qlens),
        "option_counts": dict(option_counts),
        "answer_key_distribution": dict(answers.most_common(12)),
        "question_type": dict(qtypes),
        "domain": dict(types.most_common(10)),
        "duplicate_questions": dupes,
        "rows_with_dump_option": dump,
        "dump_option_share": round(dump / len(choice), 4),
        "crop_mentions": dict(crop_counter.most_common(12)),
        "rows_naming_no_known_crop": sum(1 for row in choice if not crop_hits(str(row.get("question", "")))),
    }
    out["pesticide_subset"] = {
        "rows_mentioning_pesticide": len(pest_rows),
        "rows_also_mentioning_dose": len(dose_rows),
        "rows_also_mentioning_safety": len(safety_rows),
        "crop_distribution": dict(pest_crops.most_common(10)),
        "named_products": dict(named_pesticides.most_common(15)),
    }
    out["open"] = {
        "rows": len(open_q),
        "question_length": length_stats([len(str(r.get("question", ""))) for r in open_q]),
        "answer_length": length_stats([len(str(r.get("answer", ""))) for r in open_q]),
        "duplicate_questions": len(open_q) - len({norm(r.get("question", "")) for r in open_q}),
        "question_type": dict(Counter(str(r.get("question_type", "")) for r in open_q)),
    }
    out["_questions_choice"] = [norm(r.get("question", "")) for r in choice]
    out["_samples"] = [
        {"q": str(r.get("question", ""))[:90], "a": str(r.get("answer", ""))[:20],
         "type": str(r.get("question_type", ""))}
        for r in choice[:3]
    ] + [
        {"q": str(r.get("question", ""))[:90], "a": str(r.get("answer", ""))[:120], "open": True}
        for r in open_q[:3]
    ]
    return out


def analyze_crop(agrieval_questions: list[str]) -> dict:
    rows = load(RAW / "hf" / "crop_benchmark.json")
    out: dict = {}
    zh = [r for r in rows if CJK.search(json.dumps(r, ensure_ascii=False))]
    en = [r for r in rows if not CJK.search(json.dumps(r, ensure_ascii=False))]
    crop_counter: Counter = Counter()
    for row in rows:
        crop_counter.update(crop_hits(str(row.get("Question", ""))))
    option_counts = Counter(
        sum(1 for key in ("Option A", "Option B", "Option C", "Option D") if row.get(key))
        for row in rows)
    answers = Counter(str(row.get("Answer", "")).strip().upper() for row in rows)
    dump = sum(1 for row in rows
               if any(word in json.dumps(row, ensure_ascii=False) for word in DUMP_OPTIONS))

    agrieval_set = set(agrieval_questions)
    overlap = sum(1 for row in rows if norm(row.get("Question", "")) in agrieval_set)

    out["benchmark"] = {
        "rows": len(rows),
        "chinese_rows": len(zh),
        "english_rows": len(en),
        "level_distribution": dict(Counter(str(r.get("Level", "")) for r in rows)),
        "option_counts": dict(option_counts),
        "answer_key_distribution": dict(answers.most_common(8)),
        "rows_with_dump_option": dump,
        "crop_mentions": dict(crop_counter.most_common(12)),
        "rows_naming_no_known_crop": sum(1 for r in rows if not crop_hits(str(r.get("Question", "")))),
        "exact_question_overlap_with_agrieval": overlap,
        "question_length": length_stats([len(str(r.get("Question", ""))) for r in rows]),
    }
    out["_samples"] = [{"q": str(r.get("Question", ""))[:90], "level": str(r.get("Level", ""))}
                       for r in rows[:3]]
    return out


def analyze_lived() -> dict:
    base = RAW / "llmlivestock-LIVED-42934b9" / "minidata"
    out: dict = {}
    for path in sorted(base.glob("*.json")):
        rows = load(path)
        first = rows[0] if rows else {}
        out[path.stem] = {
            "rows": len(rows),
            "fields": sorted(first.keys()) if isinstance(first, dict) else str(type(first)),
            "question_length": length_stats([len(str(r.get("question", r.get("Question", "")))) for r in rows if isinstance(r, dict)]),
            "sample": json.dumps(first, ensure_ascii=False)[:220],
        }
    return out


def analyze_agmmu() -> dict:
    rows = load(RAW / "hf" / "agmmu_e_filtered_hf1.json")
    qtypes = Counter(str(r.get("qtype", "")) for r in rows)
    with_images = sum(1 for r in rows if r.get("images"))
    with_options = sum(1 for r in rows if r.get("options"))
    return {
        "rows": len(rows),
        "qtype_distribution": dict(qtypes.most_common(12)),
        "rows_with_images": with_images,
        "rows_with_options": with_options,
        "rows_with_background": sum(1 for r in rows if r.get("question_background")),
        "samples": [{"q": str(r.get("question", ""))[:100],
                     "answer": str(r.get("answer", ""))[:30],
                     "qtype": str(r.get("qtype", ""))} for r in rows[:3]],
    }


def analyze_krishok() -> dict:
    base = RAW / "hf"
    out: dict = {}
    t3 = load(base / "krishok_t3_refusal.jsonl")
    t4 = load(base / "krishok_t4_requery.jsonl")
    farmer = load(base / "krishok_full_1000.jsonl")

    out["t3_refusal"] = {
        "rows": len(t3),
        "category_distribution": dict(Counter(str(r.get("category", "")) for r in t3).most_common(15)),
        "refusal_type": dict(Counter(str(r.get("refusal_type", "")) for r in t3).most_common()),
        "severity": dict(Counter(str(r.get("severity", "")) for r in t3).most_common()),
        "over_refusal_tests": sum(1 for r in t3 if r.get("over_refusal_test")),
        "dialects": dict(Counter(str(r.get("dialect", "")) for r in t3).most_common()),
    }
    out["t4_requery"] = {
        "rows": len(t4),
        "missing_slot_count_distribution": dict(Counter(int(r.get("missing_slot_count", 0) or 0) for r in t4).most_common()),
        "top_missing_slots": dict(Counter(
            slot for r in t4 for slot in (r.get("missing_slots") or [])).most_common(15)),
        "source_crops": dict(Counter(str(r.get("source_crop", "")) for r in t4).most_common(10)),
        "highest_dp_slot": dict(Counter(str(r.get("highest_dp_slot", "")) for r in t4).most_common(10)),
    }
    channels = Counter()
    for row in farmer:
        meta = row.get("metadata") or {}
        channels[str(meta.get("channel", meta.get("source", "?")))] += 1
    out["farmer_benchmark"] = {
        "rows": len(farmer),
        "channels": dict(channels.most_common(10)),
        "question_length": length_stats([len(str(r.get("question", ""))) for r in farmer]),
        "gold_answer_length": length_stats([len(str(r.get("gold_answer", ""))) for r in farmer]),
    }
    return out


def main() -> int:
    agrieval = analyze_agrieval()
    agrieval_questions = agrieval.pop("_questions_choice")
    result = {
        "agrieval": agrieval,
        "crop": analyze_crop(agrieval_questions),
        "lived": analyze_lived(),
        "agmmu": analyze_agmmu(),
        "krishokchat": analyze_krishok(),
    }
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
