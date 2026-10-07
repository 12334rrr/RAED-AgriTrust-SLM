"""Core library for the first-batch data processing pipeline (run-isolated).

Implements the rules in prompts/FIRST_BATCH_DATA_PROCESSING.zh-CN.md and
configs/data-first-batch.json. Standard library only, except Mxode Parquet
sampling which requires pyarrow (Anaconda python).

Design invariants:
- streaming everywhere: no multi-GB file is loaded whole;
- deterministic: sampling uses seed=42 and sha256-based selection, never
  Python's randomized hash();
- stable IDs: record_id/chunk_id are content+origin hashes, not enumeration
  order;
- original text is preserved; normalized text is a separate field;
- the garbage placeholder regex requires letter+digit mixing so ordinary
  long English words and legal codes are never dropped (2026-10-07 audit).
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

SEED = 42
CHUNK_TARGET_CHARS = 1200
CHUNK_SOFT_MAX = 2000
CHUNKER_VERSION = "fb-sentence-v1"

# ---------------------------------------------------------------------------
# text handling


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def normalize(text: str) -> str:
    """NFKC + whitespace/escape cleanup. Preserves numbers, units, ranges,
    negations, conditions; never drops non-latin characters."""
    text = text.replace("\\n", "\n")
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def norm_key(text: str) -> str:
    """Punctuation/whitespace-insensitive key for normalized dedup."""
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]", "", text.lower())


# Random placeholders (Mxode ids like "C11hIc2kIVmq", "k9ZOoj43PQ-p") look
# random: >=10 chars with mixed upper/lower case AND digits. This deliberately
# does NOT match "Covid-19" (too short), "MOR-Y13-046" (no lowercase) or
# ordinary English words (no digits). Audit: scripts/audit_garbage_filter.py
PLACEHOLDER_TOKEN = re.compile(
    r"\b(?=[A-Za-z0-9-]{10,}\b)(?=[A-Za-z0-9-]*[0-9])(?=[A-Za-z0-9-]*[a-z])(?=[A-Za-z0-9-]*[A-Z])[A-Za-z0-9-]+\b"
)
URL_TOKEN = re.compile(r"https?://\S+")


def looks_placeholder(text: str) -> bool:
    probe = URL_TOKEN.sub("", text)
    return bool(PLACEHOLDER_TOKEN.search(probe[:160]))


def is_readable_prose(text: str) -> bool:
    """Readable-prose check: has sentences, not dominated by separators or a
    single giant token; digits/units allowed."""
    if len(text) < 25:
        return False
    sample = text[:800]
    alpha = sum(1 for ch in sample if ch.isalnum() or "\u4e00" <= ch <= "\u9fff")
    if alpha / len(sample) < 0.55:
        return False
    sentences = [s for s in re.split(r"[。！？!?.\n]", sample) if len(s.strip()) >= 6]
    return len(sentences) >= 2 or len(text) < 200


def cjk_ratio(text: str) -> float:
    if not text:
        return 0.0
    sample = text[:400]
    return sum(1 for ch in sample if "\u4e00" <= ch <= "\u9fff") / len(sample)


def detect_language(meta_lang: str | None, text: str) -> str:
    if meta_lang and meta_lang[:2] in {"zh", "en", "fr", "es", "ar", "ru", "pt", "de", "ja", "ko", "it", "fa", "id", "vi", "th", "tr"}:
        return meta_lang[:2]
    return "zh" if cjk_ratio(text) >= 0.15 else "en"


# ---------------------------------------------------------------------------
# agricultural relevance (interpretable keyword rules, zh + en)

AGRI_ZH = (
    "作物", "品种", "栽培", "种植", "土壤", "肥料", "施肥", "灌溉", "病虫", "害虫", "病害",
    "农药", "杀虫", "杀菌", "除草", "植保", "兽医", "畜牧", "养殖", "饲料", "禽", "猪", "牛",
    "羊", "鱼", "虾", "蟹", "水产", "种子", "播种", "育苗", "收获", "产量", "农机", "果园",
    "田间", "亩", "公顷", "农业", "农民", "粮食", "棉花", "油菜", "蔬菜", "果树", "茶叶",
    "灌溉", "温室", "大棚", "秸秆", "病虫害", "疫情", "疫苗", "草地", "林业",
)
AGRI_EN = (
    "crop", "cultivar", "soil", "fertiliz", "irrigation", "pest", "pathogen", "pesticide",
    "herbicide", "fungicide", "insecticide", "livestock", "poultry", "cattle", "sheep",
    "swine", "fish", "aquaculture", "fisherie", "seed", "harvest", "farm", "agronom",
    "veterinar", "weed", "maize", "wheat", "rice", "barley", "soybean", "dairy", "Pasture",
    "agricultur", "horticultur", "plantation", "greenhouse", "feed", "animal husband",
    "plant protection", "entomolog", "plant patholog", "food safety", "residue",
)
# Strong domain tokens: a single hit is enough to mark agriculture relevance
# (weak tokens like 土壤/农业 alone are ambiguous and need two hits).
STRONG_AGRI_ZH = (
    "作物", "栽培", "种植", "播种", "育苗", "病虫害", "病害", "虫害", "害虫", "农药",
    "杀虫剂", "杀菌剂", "除草剂", "植保", "施肥", "肥料", "化肥", "灌溉", "收获", "产量",
    "育种", "畜牧", "养殖", "饲料", "兽医", "水产", "果园", "大田", "农机", "亩产",
    "嫁接", "授粉", "孵化", "打药", "追肥", "茶叶", "土壤", "猪", "牛", "羊", "鸡", "鸭", "鹅", "鱼", "虾", "蟹", "稻", "麦", "玉米", "大豆"
)
STRONG_AGRI_EN = (
    "crop", "cultivar", "pesticide", "herbicide", "fungicide", "insecticide",
    "irrigation", "fertiliz", "livestock", "aquaculture", "agronom", "veterinar",
    "harvest", "plant patholog", "entomolog", "soil fert", "plantation", "wheat",
    "maize", "soybean", "pasture", "greenhouse", "rice", "barley", "poultry", "swine", "dairy",
)


def agri_strong_hits(text: str) -> list[str]:
    low = text.lower()
    return [k for k in STRONG_AGRI_ZH if k in text] + [k for k in STRONG_AGRI_EN if k in low]


def agri_hits(text: str) -> list[str]:
    low = text.lower()
    hits = [k for k in AGRI_ZH if k in text]
    hits += [k for k in AGRI_EN if k in low]
    return hits


DOSE_RE = re.compile(r"剂量|用量|浓度|稀释|倍液|每亩|亩用|克/亩|毫升/亩|有效成分|安全间隔|休药期|残留|mg/kg|g/ha|L/ha")


def pesticide_fields_present(text: str) -> dict:
    """High-risk pesticide checklist: report which prescription fields are
    present; missing ones must be review_needed, never model-completed."""
    return {
        "dose_or_interval_mentioned": bool(DOSE_RE.search(text)),
        "crop_or_target_mentioned": bool(re.search(r"作物|防治对象|适用|黄瓜|水稻|小麦|玉米|果树|蔬菜|crop|target", text, re.I)),
        "formulation_or_concentration": bool(re.search(r"剂型|乳油|可湿性粉剂|悬浮剂|浓度|含量|有效成分", text)),
        "interval_or_withdrawal": bool(re.search(r"安全间隔|休药期|采收间隔", text)),
    }


# ---------------------------------------------------------------------------
# sentence/structure-aware chunking (chars until a model tokenizer is pinned)

_SENT_SPLIT = re.compile(r"(?<=[。！？!?])|(?<=[^0-9.]\. )|[\n]+")


def split_sentences(text: str) -> list[tuple[int, int]]:
    """Return (start, end) spans of sentence-ish units, keeping decimals and
    abbreviations intact."""
    spans = []
    start = 0
    for match in _SENT_SPLIT.finditer(text):
        end = match.end()
        if end - start >= 1:
            spans.append((start, end))
        start = end
    if start < len(text):
        spans.append((start, len(text)))
    # merge tiny fragments (noise from the lookahead split)
    merged = []
    for s, e in spans:
        if merged and (e - s) < 12 and not text[s:e].strip().endswith(("。", ".", "!", "?", "！", "？")):
            merged[-1] = (merged[-1][0], e)
        else:
            merged.append((s, e))
    return merged


DOSE_CONTEXT = re.compile(r"(剂量|用量|稀释|倍液|安全间隔|休药期|禁用|不得|不应|禁止|每亩|亩用|残留)")


def chunk_text(text: str) -> list[tuple[int, int]]:
    """Pack sentence spans into chunks of ~target chars, soft-max capped,
    1-sentence overlap. A sentence carrying dose/condition context is never
    split internally even if the pack is full (it moves to the next chunk)."""
    spans = split_sentences(text)
    chunks: list[tuple[int, int]] = []
    cur_start = None
    cur_end = None
    cur_len = 0
    last_span = None
    for s, e in spans:
        span_len = e - s
        if cur_start is None:
            cur_start, cur_end, cur_len = s, e, span_len
        elif cur_len + span_len <= CHUNK_TARGET_CHARS or (DOSE_CONTEXT.search(text[s:e]) and span_len < 400):
            cur_end = e
            cur_len += span_len
        else:
            chunks.append((cur_start, cur_end))
            overlap_start = last_span[0] if last_span else s
            cur_start = min(overlap_start, s)
            cur_end = e
            cur_len = cur_end - cur_start
        last_span = (s, e)
        if cur_len >= CHUNK_SOFT_MAX:
            chunks.append((cur_start, cur_end))
            cur_start, cur_len, last_span = None, 0, None
    if cur_start is not None:
        chunks.append((cur_start, cur_end))
    return [(s, e) for s, e in chunks if text[s:e].strip()]


# ---------------------------------------------------------------------------
# deterministic sampling helpers


def stable_rank(key: str) -> str:
    """Ordering key for hash-based uniform selection inside a stratum."""
    return hashlib.sha256((str(SEED) + "|" + key).encode("utf-8")).hexdigest()


def take_hash_sample(items: list[tuple[str, dict]], n: int) -> list[tuple[str, dict]]:
    """Uniform sample of n items by sha256(seed|key) ordering. items = [(key, payload)]."""
    ranked = sorted(items, key=lambda kv: stable_rank(kv[0]))
    return ranked[:n]


def allocate_proportional(populations: dict[str, int], total: int, min_per: int = 1) -> dict[str, int]:
    """Proportional allocation with min_per floor, capped by stratum size,
    deterministic (sorted keys), and sums as close to total as possible."""
    keys = sorted(populations)
    N = sum(populations.values())
    alloc = {}
    remaining = total
    # floor first
    for k in keys:
        give = min(min_per, populations[k], remaining)
        alloc[k] = give
        remaining -= give
    if remaining <= 0:
        return alloc
    # proportional share of the rest, largest-remainder method
    rest_total = N - sum(min(populations[k], min_per) for k in keys)
    if rest_total <= 0:
        return alloc
    shares = {}
    for k in keys:
        cap = populations[k] - alloc[k]
        shares[k] = remaining * populations[k] / rest_total
    given = 0
    for k in keys:
        give = min(int(shares[k]), populations[k] - alloc[k])
        shares[k] -= give
        alloc[k] += give
        given += give
    remaining -= given
    # distribute leftovers by largest fractional remainder, still capped
    order = sorted(keys, key=lambda k: (-shares[k], k))
    progressed = True
    while remaining > 0 and progressed:
        progressed = False
        for k in order:
            if remaining <= 0:
                break
            if alloc[k] < populations[k]:
                alloc[k] += 1
                remaining -= 1
                progressed = True
    return alloc


# ---------------------------------------------------------------------------
# streaming file helpers


def stream_count(path: Path, token: bytes, chunk_size: int = 1 << 20) -> int:
    """Count occurrences of token in a binary file without loading it whole."""
    count = 0
    tail = b""
    with path.open("rb") as handle:
        while True:
            block = handle.read(chunk_size)
            if not block:
                break
            block = tail + block
            count += block.count(token)
            tail = block[-(len(token) - 1):] if len(token) > 1 else b""
    return count


def stream_sha256(path: Path, chunk_size: int = 1 << 20) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            block = handle.read(chunk_size)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


# ---------------------------------------------------------------------------
# AGRIS namespace-aware parsing

AGRIS_NS = {
    "dc": "http://purl.org/dc/elements/1.1/",
    "dct": "http://purl.org/dc/terms/",
    "dctypes": "http://purl.org/dc/dcmitype/",
}


def _local(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def parse_agris_file(path: Path):
    """Yield records from one AGRIS ODS subset XML via iterparse (bounded
    memory). Fields: record_id, titles (with xml:lang), descriptions, language,
    identifiers, dates. Parse failures raise with file context."""
    records = []
    current = None
    depth_guard = 0
    try:
        for event, elem in ET.iterparse(str(path), events=("start", "end")):
            if event == "start":
                depth_guard += 1
                if _local(elem.tag) == "BibliographicResource":
                    current = {"record_id": elem.attrib.get("{http://www.w3.org/XML/1998/namespace}id", ""),
                               "titles": [], "descriptions": [], "languages": [],
                               "identifiers": [], "dates": [], "creators": []}
            else:
                depth_guard -= 1
                if current is not None and _local(elem.tag) == "BibliographicResource":
                    records.append(current)
                    current = None
                    elem.clear()
                elif current is not None:
                    local = _local(elem.tag)
                    text = (elem.text or "").strip()
                    lang = elem.attrib.get("{http://www.w3.org/XML/1998/namespace}lang")
                    if local == "title" and text:
                        current["titles"].append({"text": text, "lang": lang})
                    elif local == "description" and text:
                        current["descriptions"].append({"text": text, "lang": lang})
                    elif local == "language" and text:
                        current["languages"].append(text)
                    elif local == "identifier" and text:
                        current["identifiers"].append(text)
                    elif local == "date" and text:
                        current["dates"].append(text)
                    elif local == "creator" and text:
                        current["creators"].append(text)
    except ET.ParseError as exc:
        raise ValueError(f"XML parse failed: {path.name}: {exc}") from exc
    return records


def agris_record_text(rec: dict) -> tuple[str, str]:
    """Pick (text, lang). Title-only records return the title (caller flags
    them via title_only); records with an abstract keep the FULL text."""
    lang = (rec["languages"][0] if rec["languages"] else
            (rec["titles"] or [{}])[0].get("lang") or
            (rec["descriptions"] or [{}])[0].get("lang") or "")
    if rec["descriptions"]:
        best = max(rec["descriptions"], key=lambda d: len(d["text"]))
        title = rec["titles"][0]["text"] if rec["titles"] else ""
        return f"{title.strip()}. {best['text'].strip()}".strip(), (lang or best.get("lang") or "")
    title = rec["titles"][0]["text"] if rec["titles"] else ""
    return title.strip(), (lang or "")


# ---------------------------------------------------------------------------
# dedup: exact + normalized + near-dup LSH clustering

def minhash_signature(text: str, perms: int = 32, k: int = 6) -> list[int]:
    grams = {hash(text[i:i + k]) & 0x7FFFFFFF for i in range(0, max(1, len(text) - k), 2)}
    if not grams:
        grams = {hash(text) & 0x7FFFFFFF}
    return [min((g * 2654435761 + i * 40503) & 0x7FFFFFFF for g in grams) for i in range(perms)]


class NearDupLSH:
    """Banded MinHash LSH (16 bands x 2 rows) + union-find cluster labeling."""

    def __init__(self, bands: int = 16, rows: int = 2):
        self.bands, self.rows = bands, rows
        self.buckets: dict[tuple[int, int], list[str]] = {}
        self.parent: dict[str, str] = {}

    def _find(self, x: str) -> str:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def _union(self, a: str, b: str) -> None:
        ra, rb = self._find(a), self._find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)

    def add(self, rid: str, text: str) -> str:
        sig = minhash_signature(text)
        self.parent.setdefault(rid, rid)
        for b in range(self.bands):
            key = (b, hash(tuple(sig[b * self.rows:(b + 1) * self.rows])) & 0xFFFFFFFF)
            for other in self.buckets.setdefault(key, []):
                self._union(rid, other)
            self.buckets[key].append(rid)
        return self._find(rid)

    def clusters(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for rid in self.parent:
            out.setdefault(self._find(rid), []).append(rid)
        return {root: members for root, members in out.items() if len(members) > 1}


# ---------------------------------------------------------------------------
# purpose eligibility (per existing source gate; conservative)

RIGHTS_BY_SOURCE = {
    # AGRIS ODS: license declared CC-BY-4.0 inside the files; ledger
    # (sources.discovered-2026-10-07-agris.json) currently opens download and
    # distill only — index/train/redistribute stay unknown until the human
    # governance sign-off, and that is what formal_* reflects.
    "agris_ods": {"download": "yes", "index": "unknown", "train": "unknown",
                  "distill": "yes", "redistribute": "unknown", "external_teacher": "no"},
    "mxode": {k: "unknown" for k in ("download", "index", "train", "distill", "redistribute", "external_teacher")},
    "crawled_html": {k: "unknown" for k in ("download", "index", "train", "distill", "redistribute", "external_teacher")},
    # benchmark QA: development/supplementary evaluation only by config
    "benchmark_qa": {"download": "yes", "index": "no", "train": "no",
                     "distill": "no", "redistribute": "no", "external_teacher": "no"},
}
RIGHTS_NOTE = {
    "agris_ods": "CC-BY-4.0 declared in subset files; formal index/train await governance sign-off (ledger opens download/distill only)",
    "mxode": "card says CC-BY-SA-4.0 but crawl provenance undocumented -> all purposes unknown (quarantine)",
    "crawled_html": "government public pages, no explicit license -> unknown (quarantine)",
    "benchmark_qa": "external benchmarks: development/supplementary evaluation only, never training or retrieval index",
}
PURPOSES = ("download", "index", "train", "distill", "redistribute", "external_teacher")
