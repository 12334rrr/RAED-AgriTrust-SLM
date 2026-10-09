"""Evidence sidecar: claim registration, span validation, and a real pilot.

Span coordinates are half-open ``[char_start, char_end)`` over the declared
text version's Unicode characters — the same convention the chunk contract
uses. ``traceable`` means the quote was located in the declared source text;
it is never treated as factual verification. Only ``verified`` counts at the
purpose gates, and only with real review references.
"""
from __future__ import annotations

import json
import sqlite3
import zlib
from pathlib import Path

from ..data_pipeline.contract import digest, text_hash, validate_chunk
from . import EVIDENCE_SCHEMA

SUPPORT_RELATIONS = ("supported", "refuted", "condition_mismatch", "insufficient_basis")
EVIDENCE_STATUSES = ("absent", "traceable", "support_pending", "verified", "conflict")


def validate_claim_row(row: dict, fetch_text, *, require_review_for_verified: bool = True) -> list[str]:
    """Validate one claim sidecar row. Returns a list of problems (empty = valid)."""
    problems: list[str] = []
    for field in ("claim_id", "record_id", "claim_text", "evidence", "support", "status"):
        if field not in row or row[field] in ("", None):
            problems.append(f"missing {field}")
    if row.get("support") not in SUPPORT_RELATIONS:
        problems.append(f"support={row.get('support')!r} not in {SUPPORT_RELATIONS}")
    if row.get("status") not in EVIDENCE_STATUSES:
        problems.append(f"status={row.get('status')!r} not in {EVIDENCE_STATUSES}")
    evidence = row.get("evidence")
    if isinstance(evidence, dict) and evidence:
        start, end = evidence.get("char_start"), evidence.get("char_end")
        if not isinstance(start, int) or not isinstance(end, int) or isinstance(start, bool):
            problems.append("evidence char offsets must be integers")
        else:
            try:
                text, version = fetch_text(evidence.get("text_ref"))
            except KeyError:
                problems.append("evidence text_ref does not resolve")
            else:
                if evidence.get("doc_version") and version and evidence["doc_version"] != version:
                    problems.append("evidence doc_version mismatch")
                if not (0 <= start < end <= len(text)) or text[start:end] != evidence.get("quote"):
                    problems.append("evidence span does not match declared text slice")
    if row.get("status") == "verified" and require_review_for_verified:
        if not row.get("review_refs"):
            problems.append("verified status requires real review_refs")
    return problems


def pilot(root: Path, cfg: dict, baseline_dir: Path, out_dir: Path, limit: int) -> dict:
    """Structural span pilot over real baseline records and chunks.

    Re-derives each sampled record's split/representative exactly like the
    chunk stage did, then re-validates the stored chunk contract (range, text
    hash, chunk identity). Sidecar rows come out ``traceable`` /
    ``support_pending``: locating text inside its declared source is a
    structural check, never independent factual evidence.
    """
    if limit <= 0:
        return {"pilot_rows": 0, "chunk_spans_revalidated": 0, "qa_self_location_rows": 0,
                "failures": [], "failure_count": 0, "sidecar": None,
                "conclusion": "pilot skipped by configuration (limit<=0)",
                "evidence_upgrades_applied": 0}
    baseline = sqlite3.connect(
        (baseline_dir / "state.sqlite").resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    rows_written = verified_spans = qa_self_located = 0
    failures: list[str] = []
    path = out_dir / "evidence-sidecar-pilot.jsonl"
    with path.open("w", encoding="utf-8", newline="\n") as out:
        # Sample chunk rows joined to their candidate records (hit-rate is high,
        # so the scan stops after ~limit joined rows without any full sort).
        query = ("SELECT c.text_hash,c.chunk_id,c.payload,r.payload FROM chunks c "
                 "JOIN records r ON r.rid=json_extract(c.payload,'$.record_id') "
                 "WHERE r.state='content_candidate' LIMIT ?")
        for text_sha, chunk_id, chunk_payload, record_payload in baseline.execute(query, (limit,)):
            chunk = json.loads(chunk_payload)
            record = json.loads(zlib.decompress(record_payload))
            family = record["source_family"]
            split_row = baseline.execute(
                "SELECT group_id,split,benchmark FROM split_groups WHERE family=?", (family,)).fetchone()
            if not split_row:
                failures.append("split group missing for " + family)
                continue
            rep_row = baseline.execute(
                "SELECT representative FROM exact_groups WHERE key=?",
                (record["dedup"]["exact_group"],)).fetchone()
            record["split_group_id"], record["split"] = split_row[0], split_row[1]
            record["metadata"]["benchmark_group"] = bool(split_row[2])
            record["dedup"]["near_group"] = split_row[0]
            record["dedup"]["representative"] = rep_row[0] if rep_row else record["record_id"]
            try:
                validate_chunk(chunk, record)
            except ValueError as exc:
                failures.append(f"{chunk_id}: {exc}")
                continue
            verified_spans += 1
            text = record["content"]["text"]
            start, end = chunk["char_start"], chunk["char_end"]
            out.write(json.dumps({
                "schema_version": EVIDENCE_SCHEMA,
                "evidence_id": digest(["chunk-span", chunk_id]),
                "record_id": record["record_id"], "chunk_id": chunk_id,
                "claim_text": None, "claim_kind": "chunk_span_integrity",
                "evidence": {"text_ref": "record:" + record["record_id"] + "#content.text",
                             "doc_version": chunk["doc_version"],
                             "char_start": start, "char_end": end,
                             "quote": text[start:end][:200]},
                "support": "insufficient_basis", "status": "traceable",
                "check": "chunk_contract_span_revalidated",
                "note": "结构校验通过；不构成独立事实证据，也不升级 purpose 门禁",
                "review_refs": [], "row_sha256": None}, ensure_ascii=False) + "\n")
            rows_written += 1
        # QA candidates: locating the answer inside its own record text proves
        # self-consistency only — mirrors are never independent evidence.
        qa_ids: list[str] = []
        with (baseline_dir / "ordinary_qa_candidates.jsonl").open(encoding="utf-8") as f:
            for line in f:
                if len(qa_ids) >= max(1, limit // 4):
                    break
                qa_ids.append(json.loads(line)["record_id"])
        for rid in qa_ids:
            row = baseline.execute(
                "SELECT payload FROM records WHERE rid=?", (rid,)).fetchone()
            if not row:
                failures.append("qa record missing: " + rid)
                continue
            record = json.loads(zlib.decompress(row[0]))
            if record["record_type"] != "qa":
                continue
            answer = record["content"]["answer"]
            doc_text = record["content"].get("text") or ""
            pos = doc_text.find(answer) if answer else -1
            out.write(json.dumps({
                "schema_version": EVIDENCE_SCHEMA,
                "evidence_id": digest(["qa-self", record["record_id"]]),
                "record_id": record["record_id"], "chunk_id": None,
                "claim_text": (record["content"]["question"] or "")[:120],
                "claim_kind": "qa_answer_self_location",
                "evidence": ({"text_ref": "record:" + record["record_id"] + "#content.text",
                              "doc_version": text_hash(doc_text),
                              "char_start": pos, "char_end": pos + len(answer),
                              "quote": answer} if pos >= 0 else None),
                "support": "insufficient_basis",
                "status": "traceable" if pos >= 0 else "absent",
                "check": "qa_answer_located_in_own_record" if pos >= 0 else "no_self_location",
                "note": "同一答案的自身出处不是独立证据；独立证据需合格检索库与人工复核",
                "review_refs": [], "row_sha256": None}, ensure_ascii=False) + "\n")
            qa_self_located += 1
            rows_written += 1
    baseline.close()
    return {"pilot_rows": rows_written, "chunk_spans_revalidated": verified_spans,
            "qa_self_location_rows": qa_self_located, "failures": failures[:20],
            "failure_count": len(failures), "sidecar": path.relative_to(root).as_posix(),
            "conclusion": ("structural spans verified on real rows; independent factual "
                           "evidence remains pending (no eligible corpus, no expert review)"),
            "evidence_upgrades_applied": 0}
