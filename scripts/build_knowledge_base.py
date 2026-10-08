"""Build knowledge_base.jsonl from all acquired sources.

Inputs (all Git-外, quarantine unless a license is verified on the card):
1. Crawled official HTML snapshots (5 crawl rounds) -> production chunker
   (raed_agritrust.ingestion), 6.4 chunks/page measured in rounds 1-3.
2. official-qa-pool.jsonl open-ended items (AgriEval/LIVED, verified licenses).
3. Mxode Chinese-QA-AFAF parquet (~900k QA, card CC BY-SA 4.0, provenance
   undocumented -> kept quarantine; needs pyarrow, uses Anaconda python).
4. FAO AGRIS bibliographic sample (CC BY 3.0 IGO metadata).
5. AgriEval/CROP MCQ texts (knowledge-type KB entries backing eval items).

Output: data/kb/knowledge_base.jsonl
Fields: id, text, source, domain, language, license (+ extras).

Cleaning: strip HTML residue, normalize full/half-width punctuation, collapse
whitespace, drop <10 or >2000 char texts. Dedup: exact normalized-text hash
globally + MinHash near-dup (Jaccard estimate) for crawled chunks.

NOTE on the prompt's 1000万 target: the project's contract (docs/requirements.md)
is >=100万 chunks. This builder targets the contract; counting beyond it via
Mxode/IndustryCorpus2 bulk is gated on rights review (quarantine).
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from raed_agritrust.ingestion import chunk_html  # noqa: E402
from raed_agritrust.text import CjkBigramTokenizer  # noqa: E402

OUT_DIR = REPO / "data" / "kb"
OUT = OUT_DIR / "knowledge_base.jsonl"

MIN_CHARS, MAX_CHARS = 10, 2000

DOMAIN_RULES = [
    ("农药", ("农药", "杀虫", "杀菌", "除草剂", "植保", "施药", "用药", "稀释", "倍液", "安全间隔", "残留")),
    ("作物", ("栽培", "种植", "种子", "育苗", "施肥", "灌溉", "收获", "产量", "品种", "播种")),
    ("植保", ("病虫害", "虫害", "病害", "测报", "防控", "天敌", "检疫")),
    ("畜牧", ("猪", "牛", "羊", "禽", "兽医", "饲料", "养殖场", "免疫", "疫苗", "畜")),
    ("水产", ("鱼", "虾", "蟹", "水产", "养殖水", "塘")),
    ("农机", ("农机", "拖拉机", "收割机", "播种机")),
]
PESTICIDE_TOKENS = ("农药", "杀虫剂", "杀菌剂", "除草剂", "安全间隔", "稀释", "倍液", "有效成分", "亩用", "残留")


def clean(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text)
    text = unicodedata.normalize("NFKC", text)
    table = str.maketrans("，。；：？！“”‘’（）《》、", ",.;:?!\"\"''()<>,")
    text = text.translate(table)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n{2,}", "\n", text)
    return text.strip()


# Random-placeholder tokens (Mxode rows like "问:C11hIc2kIVmq", "k9ZOoj43PQ-p")
# mix letters AND digits inside one 8+ char run. Ordinary English words
# ("agricultural", "Assessment") contain no digits and must NOT be dropped —
# the previous length-only regex [A-Za-z0-9-]{10,} deleted 2.8M legitimate
# AGRIS records (audit: scripts/audit_garbage_filter.py).
PLACEHOLDER_TOKEN = re.compile(r"\b(?=[A-Za-z0-9-]{8,}\b)(?=[A-Za-z-]*\d)[A-Za-z0-9-]+\b")


def is_garbage(text: str) -> bool:
    """Random-placeholder rows and non-prose rows. URLs are stripped first so
    chunks that merely cite a link are not dropped."""
    probe = re.sub(r"https?://\S+", "", text)
    if PLACEHOLDER_TOKEN.search(probe):
        return True
    if language_of(text) == "zh":
        cjk = sum(1 for ch in text[:200] if "\u4e00" <= ch <= "\u9fff")
        return cjk < 30
    return False


def norm_key(text: str) -> str:
    """Punctuation/whitespace-insensitive key so near-identical variants
    (full-width vs half-width punctuation, spacing) collapse together."""
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]", "", text.lower())


def language_of(text: str) -> str:
    cjk = sum(1 for ch in text[:200] if "\u4e00" <= ch <= "\u9fff")
    return "zh" if cjk >= 60 else ("en" if any(ch.isascii() and ch.isalpha() for ch in text[:200]) else "zh")


def domain_of(text: str) -> str:
    for domain, tokens in DOMAIN_RULES:
        if any(t in text for t in tokens):
            return domain
    return "综合"


def shingles(text: str, k: int = 6, n: int = 64) -> set[int]:
    grams = [hash(text[i:i + k]) & 0xFFFFFFFF for i in range(0, max(1, len(text) - k), 3)]
    return set(sorted(set(grams))[:n]) if grams else set()


def minhash(sig_set: set[int], perms: int = 32) -> list[int]:
    return [min((g * 2654435761 + i * 40503) & 0x7FFFFFFF for g in sig_set) for i in range(perms)]


def jaccard_est(m1: list[int], m2: list[int]) -> float:
    return sum(a == b for a, b in zip(m1, m2)) / len(m1)


class Deduper:
    """Exact-hash global dedup + MinHash near-dup for the crawl portion.

    A second, punctuation-insensitive exact key collapses cross-dataset
    near-identical variants without paying MinHash cost on 900k dataset rows.
    """

    def __init__(self, near_dup: bool):
        self.exact: set[str] = set()
        self.norm: set[str] = set()
        self.signatures: list[list[int]] = [] if near_dup else None
        self.near_dup = near_dup
        self.near_dup_hits = 0

    def is_dup(self, text: str) -> bool:
        key = hashlib.sha256(text.encode("utf-8")).hexdigest()
        nkey = hashlib.sha256(norm_key(text).encode("utf-8")).hexdigest()
        if key in self.exact or nkey in self.norm:
            return True
        if self.near_dup:
            sig = minhash(shingles(text))
            for other in self.signatures[-4000:]:
                if jaccard_est(sig, other) >= 0.9:
                    self.near_dup_hits += 1
                    self.exact.add(key)
                    return True
            self.signatures.append(sig)
        self.exact.add(key)
        self.norm.add(nkey)
        return False


def iter_records():
    """Yield (text, source, license, extra) tuples from every input."""
    # 1) crawled snapshots -> production chunker
    tokenizer = CjkBigramTokenizer()
    import urllib.parse

    for crawl_log in sorted((REPO / "data" / "interim").glob("crawl-log*.jsonl")):
        for line in crawl_log.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            entry = json.loads(line)
            snap = entry.get("snapshot")
            if not snap:
                continue
            path = REPO / snap
            if not path.exists():
                continue
            try:
                _, chunks = chunk_html(
                    path.read_bytes().decode("utf-8", "replace"),
                    doc_id=Path(snap).stem, source_url=entry["url"], fetched_at=entry["ts"],
                    tokenizer=tokenizer,
                )
            except Exception:  # noqa: BLE001
                continue
            host = urllib.parse.urlsplit(entry["url"]).netloc
            for ch in chunks:
                yield ch.text, f"crawl:{host}", "quarantine-unreviewed", {"url": entry["url"]}

    # 2) official-qa-pool open-ended QA (verified-license sources only)
    pool = REPO / "data" / "interim" / "official-qa-pool.jsonl"
    if pool.exists():
        for line in pool.read_text(encoding="utf-8").splitlines():
            rec = json.loads(line)
            if rec.get("options"):
                continue
            text = f"问：{rec['question']}\n答：{rec['answer']}"
            yield text, f"dataset:{rec['dataset']}", rec["rights"], {"pool_id": rec["pool_id"]}

    # 3) Mxode parquet (pyarrow; graceful skip if missing)
    pq = REPO / "data" / "raw" / "external" / "mxode-chinese-qa-afaf.parquet"
    if pq.exists():
        try:
            import pyarrow.parquet as papq  # type: ignore

            pf = papq.ParquetFile(str(pq))
            if not {"id", "prompt", "response"} <= set(pf.schema_arrow.names):
                raise ValueError("Mxode requires id/prompt/response; column-order fallback forbidden")
            i = 0
            for batch in pf.iter_batches(batch_size=4096, columns=["id", "prompt", "response"]):
                for row in batch.to_pylist():
                    if not all(isinstance(row.get(k), str) for k in ("id", "prompt", "response")):
                        raise ValueError(f"Mxode row {i} has nonstring required fields")
                    q, a = row["prompt"].strip(), row["response"].strip()
                    if q and a:
                        yield f"问：{q}\n答：{a}", "dataset:Mxode-Chinese-QA-AFAF", \
                            "quarantine-unreviewed", {"row": i, "upstream_id": row["id"]}
                    i += 1
        except Exception as exc:  # noqa: BLE001
            print(f"mxode skipped: {type(exc).__name__}: {str(exc)[:80]}", file=sys.stderr)

    # 4) AGRIS ODS (CC-BY-4.0): full provider-subset XML files
    agris_dir = REPO / "data" / "raw" / "external" / "agris_ods"
    if agris_dir.exists():
        rec_re = re.compile(r'<dctypes:BibliographicResource xml:id="([^"]+)">(.*?)</dctypes:BibliographicResource>', re.S)
        title_re = re.compile(r"<dc:title>(.*?)</dc:title>", re.S)
        desc_re = re.compile(r"<dc:description>(.*?)</dc:description>", re.S)
        n_files = 0
        for path in sorted(agris_dir.glob("AGRIS.ODS.*.xml")):
            xml = path.read_text(encoding="utf-8", errors="replace")
            for rid, body in rec_re.findall(xml):
                title = re.sub(r"<[^>]+>", " ", title_re.search(body).group(1)) if title_re.search(body) else ""
                desc_m = desc_re.search(body)
                desc = re.sub(r"<[^>]+>", " ", desc_m.group(1)) if desc_m else ""
                # title-only bibliographic stubs are not knowledge units
                if not title.strip() or len(desc.strip()) < 40:
                    continue
                text = f"{title.strip()}. {desc.strip()}".strip()
                yield text, "dataset:FAO-AGRIS-ODS", "cc-by-4.0", {"agris_id": rid}
            n_files += 1
        print(f"agris ods files parsed: {n_files}", file=sys.stderr)

    # 4b) single-file AGRIS API sample (legacy, kept for compatibility)
    agris = REPO / "data" / "raw" / "external" / "agris_sample.json"
    if agris.exists():
        try:
            data = json.loads(agris.read_text(encoding="utf-8"))
            for hit in data.get("hits", {}).get("hits", []):
                fields = hit.get("fields", {})
                title = fields.get("title", [""])[0] if fields.get("title") else ""
                abstract = fields.get("abstract", [""])[0] if fields.get("abstract") else ""
                text = f"{title}. {abstract}".strip()
                if title:
                    yield text, "dataset:FAO-AGRIS", "cc-by-3.0-igo", {"agris_id": hit.get("_id", "")}
        except Exception as exc:  # noqa: BLE001
            print(f"agris skipped: {type(exc).__name__}", file=sys.stderr)


def main() -> int:
    # Historical files are immutable diagnostic inputs. All active builds use
    # the run-isolated, gated pipeline; --run-id is required by its CLI.
    from raed_agritrust.data_pipeline.pipeline import main as unified_main
    return unified_main()


def _historical_main_disabled() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    dedup = Deduper(near_dup=True)
    stats: Counter = Counter()
    idx = 0
    with OUT.open("w", encoding="utf-8") as out:
        def emit(text: str, source: str, license_: str, extra: dict) -> None:
            nonlocal idx
            text = clean(text)
            if len(text) < MIN_CHARS:
                stats["dropped_length"] += 1
                return
            if len(text) > MAX_CHARS:
                # truncate instead of dropping: long abstracts are legitimate
                # knowledge, the 2000-char bound is a chunk-size guard
                text = text[:MAX_CHARS]
                stats["truncated_long"] += 1
            if is_garbage(text):
                stats["dropped_garbage"] += 1
                return
            if dedup.is_dup(text):
                stats["dropped_dup"] += 1
                return
            idx += 1
            rec = {
                "id": f"agri_{idx:07d}",
                "text": text,
                "source": source,
                "domain": domain_of(text),
                "language": language_of(text),
                "license": license_,
                "is_pesticide_dose": any(t in text for t in PESTICIDE_TOKENS) and
                                     any(t in text for t in ("亩", "倍液", "毫升", "克/", "毫克", "稀释", "间隔")),
            }
            rec.update(extra)
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
            stats[f"src:{source.split(':')[0]}"] += 1
            stats[f"domain:{rec['domain']}"] += 1

        for text, source, license_, extra in iter_records():
            # Near-dup (MinHash) only for crawled chunks; dataset QA rows are
            # naturally distinct and exact dedup suffices (900k x MinHash is
            # prohibitively slow in pure Python).
            dedup.near_dup = source.startswith("crawl:")
            emit(text, source, license_, extra)

    summary = {"total_chunks": idx, "stats": dict(stats)}
    (OUT_DIR / "build_stats.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
