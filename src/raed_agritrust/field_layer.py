"""Deterministic context-field layer for the frozen R1 corpus.

R1 counts permitted, de-duplicated, quality-passing chunks with complete
provenance. Provenance is already in every row. What the corpus did *not* carry
is the context that makes a chunk usable as agricultural knowledge: which crop,
which region, which growth stage, over what period, and under which growing
conditions it applies. Before this module every one of those five slots was a
literal ``null`` on all 1,011,583 chunks, which means "unknown" and "none" were
indistinguishable.

This layer resolves that ambiguity without inventing anything:

* A slot is filled only by a **closed vocabulary** match (see
  :mod:`raed_agritrust.field_lexicon`), and the matched surface text is stored
  with its character span, so any value can be traced back to the exact
  characters in the frozen chunk.
* A slot with no match is stored as an **explicit null with a reason**
  (``no_lexicon_match``, ``unsupported_language``), not as a silent null.
* ``validity`` records the year window the chunk itself states. A chunk that
  states no year is ``no_temporal_anchor``; it is never given the corpus
  collection date, because that would turn a publication date into a claim
  about agronomic validity.
* Nothing is inferred across chunks, and no value is inherited from a parent
  document: inheritance would make one mention look like evidence for every
  chunk in that document.

The output is a side-car SQLite database keyed by ``chunk_id`` plus an audit
report. The corpus itself is never rewritten; the layer can be rebuilt, diffed
and discarded.

Standard library only. Deterministic: no clock reads inside :func:`annotate`,
no randomness, no network.
"""

from __future__ import annotations

import json
import re
import sqlite3
import unicodedata
import zlib
from collections import Counter, defaultdict
from pathlib import Path

from .field_lexicon import ALL_VOCABULARIES, LEXICON_VERSION

SCHEMA_VERSION = "r1-context-field-layer-v1"
TEXT_COORDINATE_SYSTEM = "nfkc_normalized_unicode_characters"
FIELDS = ("crop", "region", "growth_stage", "validity", "applicable_conditions")
NULL_NO_MATCH = "no_lexicon_match"
NULL_UNSUPPORTED = "unsupported_language"
NULL_NO_YEAR = "no_temporal_anchor"

_YEAR = re.compile(r"(?<![0-9])(1[89][0-9]{2}|20[0-9]{2})(?![0-9])")
_CJK = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
_CYRILLIC = re.compile(r"[\u0400-\u04ff]")
_ARABIC = re.compile(r"[\u0600-\u06ff]")
_LATIN = re.compile(r"[A-Za-zÀ-ÿ]")
_WORD = re.compile(r"[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ'’\-]*")
_HAS_LETTER = re.compile(r"[^\W\d_]", re.UNICODE)


def normalise(text: str) -> str:
    """NFKC-normalise so full-width and compatibility forms match the lexicon."""
    return unicodedata.normalize("NFKC", text or "")


def _has_cjk(surface: str) -> bool:
    return bool(_CJK.search(surface))


class Matcher:
    """Dictionary matcher over a closed vocabulary, leftmost-longest per position.

    An alternation of several hundred surface forms makes the regex engine try
    every branch at every character, which dominated the full-corpus run. The
    matcher therefore indexes surfaces by their first word (Latin) or first
    character (CJK) and walks the text once, which is the same semantics at a
    fraction of the cost.

    Longest-first ordering matters: ``水稻`` must win over ``稻`` and ``sweet
    potato`` over ``potato`` at the same offset, otherwise every mention of a
    compound name would also produce a spurious shorter crop.
    """

    def __init__(self, vocabulary: dict[str, tuple[str, ...]]):
        surfaces: dict[str, str] = {}
        for canonical, forms in vocabulary.items():
            for form in forms:
                key = re.sub(r"\s+", " ", form.lower()).strip()
                # A surface claimed by two canonicals is a vocabulary defect:
                # refuse to build rather than silently pick one.
                if key in surfaces and surfaces[key] != canonical:
                    raise ValueError(f"surface {form!r} maps to both {surfaces[key]!r} and {canonical!r}")
                surfaces[key] = canonical
        self._surfaces = surfaces
        self.size = len(surfaces)
        self._latin: dict[str, list[tuple[tuple[str, ...], str]]] = {}
        self._cjk: dict[str, list[tuple[str, str]]] = {}
        for surface, canonical in surfaces.items():
            if _has_cjk(surface):
                self._cjk.setdefault(surface[0], []).append((surface, canonical))
            else:
                words = tuple(surface.split(" "))
                self._latin.setdefault(words[0], []).append((words, canonical))
        for entries in self._latin.values():
            entries.sort(key=lambda entry: (-len(entry[0]), entry[0]))
        for entries in self._cjk.values():
            entries.sort(key=lambda entry: (-len(entry[0]), entry[0]))
        self._max_cjk = max((len(surface) for surface in surfaces if _has_cjk(surface)), default=1)

    def _latin_hits(self, text: str):
        tokens = list(_WORD.finditer(text))
        lowered = [token.group(0).lower() for token in tokens]
        for index, token in enumerate(lowered):
            parts = token.split("-") if "-" in token else (token,)
            for part in parts:
                for words, canonical in self._latin.get(part, ()):
                    if len(words) != 1:
                        continue
                    start = tokens[index].start() + token.find(part)
                    yield start, len(part), canonical
            for words, canonical in self._latin.get(token, ()):
                span = len(words)
                if span == 1 or index + span > len(lowered):
                    continue
                if tuple(lowered[index:index + span]) != words:
                    continue
                start = tokens[index].start()
                yield start, tokens[index + span - 1].end() - start, canonical

    def _cjk_hits(self, text: str):
        for index, char in enumerate(text):
            entries = self._cjk.get(char)
            if not entries:
                continue
            for surface, canonical in entries:
                if text.startswith(surface, index):
                    yield index, len(surface), canonical

    def find(self, text: str, limit: int = 4) -> list[tuple[str, str, int]]:
        """Return ``(canonical, surface, start)`` up to ``limit`` distinct canonicals."""
        hits = sorted(
            list(self._latin_hits(text)) + list(self._cjk_hits(text)),
            key=lambda hit: (hit[0], -hit[1], hit[2]),
        )
        found: list[tuple[str, str, int]] = []
        seen: set[str] = set()
        covered = -1
        for start, length, canonical in hits:
            if start < covered:
                continue
            covered = start + length
            if canonical in seen:
                continue
            seen.add(canonical)
            found.append((canonical, text[start:start + length], start))
            if len(found) >= limit:
                break
        return found


_MATCHERS = {name: Matcher(vocab) for name, vocab in ALL_VOCABULARIES.items()}


def detect_script(text: str) -> str:
    """Coarse script of the chunk, used only to explain unsupported languages."""
    for pattern, name in ((_CJK, "cjk"), (_CYRILLIC, "cyrillic"), (_ARABIC, "arabic")):
        if len(pattern.findall(text[:2000])) >= 8:
            return name
    if _HAS_LETTER.search(text):
        return "latin" if _LATIN.search(text) else "other"
    return "none"


def languages_supported(declared: str, script: str) -> bool:
    """Whether the closed vocabulary can plausibly match this chunk.

    The vocabulary covers Latin-script and Chinese text. A Cyrillic or Arabic
    chunk is *not* evidence that it discusses no crop; it is evidence that this
    layer cannot read it, and the null reason must say so. The script check comes
    first on purpose: a chunk that *declares* ``en`` while its body is Cyrillic is
    a declaration defect in the source, not a readable English chunk.
    """
    if script in ("cyrillic", "arabic"):
        return False
    code = (declared or "").lower()
    if code.startswith(("zh", "en", "fr", "es", "pt", "it", "de", "nl")):
        return True
    return script in ("latin", "cjk")


def declared_script_conflict(declared: str, script: str) -> bool:
    """True when the declared language contradicts the script actually present."""
    code = (declared or "").lower()
    if code.startswith("zh") and script == "latin":
        return True
    if code.startswith("en") and script in ("cjk", "cyrillic", "arabic"):
        return True
    return False


def _field_payload(matches: list[tuple[str, str, int]]) -> dict:
    if not matches:
        return {"values": [], "evidence": [], "null_reason": NULL_NO_MATCH}
    return {
        "values": [canonical for canonical, _, _ in matches],
        "evidence": [[surface, start] for _, surface, start in matches],
        "null_reason": None,
    }


def annotate(text: str, declared_language: str = "") -> dict:
    """Annotate one chunk. Pure function of its arguments."""
    body = normalise(text)
    script = detect_script(body)
    supported = languages_supported(declared_language, script)
    fields: dict[str, dict] = {}
    for name in ("crop", "region", "growth_stage", "applicable_conditions"):
        if not supported:
            fields[name] = {"values": [], "evidence": [], "null_reason": NULL_UNSUPPORTED}
            continue
        fields[name] = _field_payload(_MATCHERS[name].find(body))

    years = [int(y) for y in _YEAR.findall(body)] if supported else []
    years = [y for y in years if 1900 <= y <= 2035]
    if years:
        fields["validity"] = {
            "values": [min(years), max(years)],
            "evidence": [],
            "null_reason": None,
            "basis": "years_stated_in_chunk",
        }
    else:
        fields["validity"] = {
            "values": [],
            "evidence": [],
            "null_reason": NULL_NO_YEAR if supported else NULL_UNSUPPORTED,
            "basis": None,
        }
    return {
        "schema_version": SCHEMA_VERSION,
        "lexicon_version": LEXICON_VERSION,
        "language": {"declared": declared_language or None, "script": script, "vocabulary_supported": supported},
        "fields": fields,
        "chars": len(body),
        # Matching runs on the NFKC-normalised body so that full-width digits and
        # compatibility forms behave like their ASCII counterparts. Offsets are
        # therefore characters in that normalised text, not in the raw chunk; the
        # coordinate system travels with the payload so a reviewer normalises
        # first instead of guessing why an offset is off by one.
        "text_coordinate_system": TEXT_COORDINATE_SYSTEM,
        "raw_chars": len(text or ""),
    }


def _pack(payload: dict) -> bytes:
    return zlib.compress(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode(), 6)


def _unpack(blob: bytes) -> dict:
    return json.loads(zlib.decompress(blob))


def build(view, run_id: str, batch_size: int = 4000, limit: int = 0) -> dict:
    """Annotate every chunk in ``view`` and return the aggregate report.

    ``view`` is a :class:`raed_agritrust.selection_view.View`; using it (rather
    than raw corpus files) guarantees the layer covers exactly the served
    membership, including the row-hash check on every row read.
    """
    out_dir = Path(view.root) / "data" / "processed" / "field-layer" / run_id
    out_dir.mkdir(parents=True, exist_ok=False)
    database = out_dir / "fields.sqlite"
    db = sqlite3.connect(database)
    # Bulk load of a derived side-car: the file is disposable, so durability
    # during the load buys nothing and costs an fsync per batch.
    db.execute("PRAGMA journal_mode=MEMORY")
    db.execute("PRAGMA synchronous=OFF")
    db.executescript(
        "CREATE TABLE annotated(cid TEXT PRIMARY KEY,cohort TEXT,declared_language TEXT,"
        "crop_n INTEGER,region_n INTEGER,stage_n INTEGER,condition_n INTEGER,"
        "year_min INTEGER,year_max INTEGER,supported INTEGER,payload BLOB NOT NULL);"
        "CREATE INDEX annotated_cohort ON annotated(cohort);"
        "CREATE TABLE parents(pkey TEXT PRIMARY KEY,crop TEXT,region TEXT);"
    )
    per_field = {name: Counter() for name in FIELDS}
    per_cohort = defaultdict(lambda: {"chunks": 0, "crop": 0, "region": 0, "stage": 0, "year": 0})
    per_language = defaultdict(lambda: {"chunks": 0, "crop": 0, "region": 0, "supported": 0})
    multiplicity = {name: Counter() for name in FIELDS}
    null_reasons = {name: Counter() for name in FIELDS}
    script_counts = Counter()
    conflict_pairs = Counter()
    total = 0
    batch: list[tuple] = []
    query = "SELECT ordinal,cid,cohort FROM selected ORDER BY ordinal"
    if limit:
        query += f" LIMIT {int(limit)}"
    for ordinal, cid, cohort in view.db.execute(query):
        row = view.get(cid)
        payload = annotate(row.get("text") or "", row.get("language") or "")
        fields = payload["fields"]
        supported = payload["language"]["vocabulary_supported"]
        crop_n = len(fields["crop"]["values"])
        region_n = len(fields["region"]["values"])
        stage_n = len(fields["growth_stage"]["values"])
        cond_n = len(fields["applicable_conditions"]["values"])
        validity = fields["validity"]["values"]
        year_min = validity[0] if validity else None
        year_max = validity[1] if validity else None
        batch.append(
            (
                cid,
                cohort,
                row.get("language") or None,
                crop_n,
                region_n,
                stage_n,
                cond_n,
                year_min,
                year_max,
                1 if supported else 0,
                _pack(payload),
            )
        )
        total += 1
        script_counts[payload["language"]["script"]] += 1
        if declared_script_conflict(row.get("language") or "", payload["language"]["script"]):
            conflict_pairs[f"{row.get('language') or 'unknown'}→{payload['language']['script']}"] += 1
        lang_key = (row.get("language") or "unknown").lower()[:8]
        stat = per_language[lang_key]
        stat["chunks"] += 1
        stat["supported"] += 1 if supported else 0
        stat["crop"] += 1 if crop_n else 0
        stat["region"] += 1 if region_n else 0
        for name, count in (
            ("crop", crop_n),
            ("region", region_n),
            ("growth_stage", stage_n),
            ("applicable_conditions", cond_n),
            ("validity", 1 if validity else 0),
        ):
            multiplicity[name][count] += 1
            if count:
                per_field[name]["filled"] += 1
            else:
                per_field[name]["empty"] += 1
                reason = fields[name]["null_reason"] or NULL_NO_MATCH
                null_reasons[name][reason] += 1
        if len(batch) >= batch_size:
            db.executemany("INSERT INTO annotated VALUES(?,?,?,?,?,?,?,?,?,?,?)", batch)
            db.commit()
            batch.clear()
    if batch:
        db.executemany("INSERT INTO annotated VALUES(?,?,?,?,?,?,?,?,?,?,?)", batch)
        db.commit()
    # Cohort rollup from the side-car itself, so the report and the database
    # cannot disagree.
    for cohort, chunks, crop, region, stage, year in db.execute(
        "SELECT cohort,count(*),sum(crop_n>0),sum(region_n>0),sum(stage_n>0),sum(year_min IS NOT NULL)"
        " FROM annotated GROUP BY cohort"
    ):
        per_cohort[cohort] = {"chunks": chunks, "crop": crop, "region": region, "stage": stage, "year": year}
    db.close()
    report = {
        "schema_version": SCHEMA_VERSION,
        "lexicon_version": LEXICON_VERSION,
        "run_id": run_id,
        "total_chunks": total,
        "fields": {
            name: {
                "filled": per_field[name]["filled"],
                "empty": per_field[name]["empty"],
                "coverage": round(per_field[name]["filled"] / total, 6) if total else 0.0,
                "null_reasons": dict(null_reasons[name]),
                "value_count_histogram": {str(k): v for k, v in sorted(multiplicity[name].items())},
            }
            for name in FIELDS
        },
        "core_context": {},
        "by_language": {k: dict(v) for k, v in sorted(per_language.items(), key=lambda kv: -kv[1]["chunks"])[:20]},
        "by_cohort": {k: dict(v) for k, v in sorted(per_cohort.items(), key=lambda kv: -kv[1]["chunks"])},
        "script_distribution": dict(script_counts),
        "declared_script_conflicts": {
            "total": sum(conflict_pairs.values()),
            "by_pair": dict(conflict_pairs.most_common()),
        },
    }
    db = sqlite3.connect(database)
    report["core_context"]["crop_and_region"] = db.execute(
        "SELECT count(*) FROM annotated WHERE crop_n>0 AND region_n>0"
    ).fetchone()[0]
    report["core_context"]["crop_region_and_stage"] = db.execute(
        "SELECT count(*) FROM annotated WHERE crop_n>0 AND region_n>0 AND stage_n>0"
    ).fetchone()[0]
    db.close()
    return report
