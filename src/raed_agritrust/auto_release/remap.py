"""Fix the 9,966 unmapped CrawledWeb record→source assignments (v2).

The prior qualification run left 9,966 records with an empty source id. This
stage re-derives mappings only from *provable* signals, in priority order:

1. the page's own ``metadata.canonical_url`` / ``canonical_url_candidates``
   equals a registered ledger URL (normalized: host lowercase, trailing ``/``
   stripped, fragment dropped);
2. the page URL lies under exactly one registered ledger URL prefix
   (scheme+host+path), i.e. the page was crawled from that one registered
   site.

Anything else stays unmapped and keeps quarantining — no host-string or
name-similarity guessing, no laundering a restricted work into a licensed
source. Ambiguous prefix matches (two registered sources both prefix the
page URL) are counted and left unmapped.

Output: a JSONL sidecar ``remap-v2.jsonl`` consumed by the eligibility stage
plus exact statistics (mapped / ambiguous / still-unmapped).
"""
from __future__ import annotations

import json
import sqlite3
import zlib
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

from ..data_pipeline.contract import file_hash


def _normalize(url: str | None) -> str:
    if not isinstance(url, str) or not url.strip():
        return ""
    url = url.strip()
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    path = parts.path or ""
    while path.endswith("/") and len(path) > 1:
        path = path[:-1]
    scheme = (parts.scheme or "https").lower()
    return f"{scheme}://{host}{path}"


def _ledger_url_index(ledger) -> list[tuple[str, str]]:
    """[(normalized ledger url, sid)] for every effective record with a URL."""
    entries: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for sid in sorted({*(ledger.researched or {}), *(ledger.baseline_refs or {})}):
        record = ledger.effective_record(sid)
        if not record:
            continue
        url = record.get("canonical_url")
        norm = _normalize(url)
        if norm and (norm, sid) not in seen:
            seen.add((norm, sid))
            entries.append((norm, sid))
    return entries


def _match_sids(page_urls: list[str], index: list[tuple[str, str]]) -> tuple[set[str], str | None]:
    matched: set[str] = set()
    basis = None
    for page_url in page_urls:
        norm = _normalize(page_url)
        if not norm:
            continue
        for ledger_url, sid in index:
            if norm == ledger_url:
                matched.add(sid)
                basis = f"exact_url:{ledger_url}"
            elif norm.startswith(ledger_url + "/"):
                matched.add(sid)
                basis = basis or f"url_prefix:{ledger_url}"
    return matched, basis


def run(root: Path, cfg: dict, base_dir: Path, interim_dir: Path, ledger) -> dict:
    prior_interim = root / "data/interim/qualification" / cfg["prior_qualification_run"]
    recmap_path = prior_interim / "recmap.sqlite"
    if not recmap_path.exists():
        raise ValueError(f"prior recmap.sqlite missing: {recmap_path}")
    state_path = base_dir / "state.sqlite"
    out_dir = interim_dir / "remap"
    out_dir.mkdir(parents=True, exist_ok=True)
    sidecar = out_dir / "remap-v2.jsonl"

    ledger_index = _ledger_url_index(ledger)
    registered_sids = set(ledger.researched) | set(ledger.baseline_refs)

    db = sqlite3.connect(f"file:{recmap_path.as_posix()}?mode=ro", uri=True)
    unmapped = [row[0] for row in db.execute(
        "SELECT rid FROM recmap WHERE sid IS NULL OR sid='' ORDER BY rid")]
    total_rows = db.execute("SELECT COUNT(*) FROM recmap").fetchone()[0]
    db.close()

    rdb = sqlite3.connect(f"file:{state_path.as_posix()}?mode=ro&immutable=1", uri=True)
    mapped_rows: list[str] = []
    ambiguous = 0
    still_unmapped = 0
    reasons = Counter()
    with sidecar.open("w", encoding="utf-8", newline="\n") as out:
        for rid in unmapped:
            row = rdb.execute("SELECT payload FROM records WHERE rid=?", (rid,)).fetchone()
            if row is None:
                still_unmapped += 1
                reasons["record_payload_missing"] += 1
                continue
            record = json.loads(zlib.decompress(bytes(row[0])).decode("utf-8"))
            meta = record.get("metadata") or {}
            page_urls = [meta.get("canonical_url")] + list(meta.get("canonical_url_candidates") or [])
            matched, basis = _match_sids(page_urls, ledger_index)
            matched = {sid for sid in matched if sid in registered_sids}
            if len(matched) == 1:
                sid = next(iter(matched))
                out.write(json.dumps({"rid": rid, "dataset": "CrawledWeb", "sid": sid,
                                      "basis": basis, "ambiguous": False},
                                     ensure_ascii=False, sort_keys=True) + "\n")
                mapped_rows.append(rid)
                reasons[basis.split(":", 1)[0]] += 1
            elif len(matched) > 1:
                ambiguous += 1
                reasons["ambiguous_prefix"] += 1
            else:
                still_unmapped += 1
                reasons["no_url_match"] += 1
    rdb.close()

    result = {
        "schema_version": "auto-agri-remap-v2",
        "prior_recmap": recmap_path.relative_to(root).as_posix(),
        "prior_recmap_sha256": file_hash(recmap_path),
        "recmap_total_rows": total_rows,
        "unmapped_input": len(unmapped),
        "mapped_v2": len(mapped_rows),
        "ambiguous": ambiguous,
        "still_unmapped": still_unmapped,
        "reasons": dict(reasons),
        "sidecar": sidecar.relative_to(root).as_posix(),
        "sidecar_sha256": file_hash(sidecar),
        "note": ("只接受精确 URL 或唯一 URL 前缀证据；歧义与无证据记录保持未映射并隔离，"
                 "不以域名相似度或名称猜测套用来源"),
    }
    (out_dir / "remap-result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return result
