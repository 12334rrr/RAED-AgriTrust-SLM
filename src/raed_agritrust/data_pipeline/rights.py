"""Real source-ledger validation and conservative per-purpose decisions."""
from __future__ import annotations

import json
from pathlib import Path

from .. import sources
from .contract import digest


class Registry:
    def __init__(self, root: Path, ledger_paths: list[str]):
        self.versions, self.urls = {}, {}
        for rel in ledger_paths:
            payload = json.loads((root / rel).read_text(encoding="utf-8"))
            for source in payload["records"]:
                sid = source["source_id"]
                self.versions.setdefault(sid, []).append((rel, source))
                self.urls.setdefault(source.get("canonical_url", "").rstrip("/"), set()).add(sid)
        self.cache = {}

    def source_for_url(self, url: str) -> str | None:
        ids = self.urls.get(url.rstrip("/"), set())
        return next(iter(ids)) if len(ids) == 1 else None

    def decisions(self, ids: list[str]) -> dict:
        ids = sorted(set(ids))
        key = tuple(ids)
        if key in self.cache:
            return self.cache[key]
        refs, evidence, validation, results = [], [], [], {}
        for purpose in sources.PURPOSES:
            reasons = []
            if not ids:
                reasons.append("source_unmapped")
            for sid in ids:
                variants = self.versions.get(sid, [])
                if not variants:
                    reasons.append("source_unregistered:" + sid)
                for rel, source in variants:
                    issues = sources.validate_record(source)
                    validation.extend(i.code for i in issues if i.severity == "error")
                    denied = sources.gate(source, purpose)
                    if denied:
                        reasons.append(denied.code + ":" + sid)
                    refs.append(rel + "#source_id=" + sid)
                    if source.get("permission_evidence_ref"):
                        evidence.append(source["permission_evidence_ref"])
            results[purpose] = {"eligible": not reasons, "reason_codes": sorted(set(reasons))}
        out = {"ledger_ref": sorted(set(refs)), "permission_evidence_ref": sorted(set(evidence)),
               "source_ids": ids, "source_validation_errors": sorted(set(validation)), "purposes": results,
               "decision_ref": digest([ids, refs, results])}
        self.cache[key] = out
        return out


def purpose_decision(record: dict, purpose: str, *, benchmark_group: bool = False) -> dict:
    verdict = record["rights"]["purposes"][purpose]
    reasons = list(verdict["reason_codes"])
    if not record.get("source_id"):
        reasons.append("source_unmapped_or_ambiguous")
    if purpose in ("index", "train", "distill"):
        if record["quality"]["status"] != "expert_verified":
            reasons.append("quality_pending_expert")
        if record["evidence"]["status"] != "verified":
            reasons.append("claims_support_pending")
        if benchmark_group or record["metadata"].get("benchmark_or_eval_origin"):
            reasons.append("benchmark_or_eval_origin_excluded")
    if purpose == "distill":
        reasons.append("three_filters_not_passed")
    return {"eligible": not reasons, "reason_codes": sorted(set(reasons))}
