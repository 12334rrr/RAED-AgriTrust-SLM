"""v2 effective ledger: automated rights verification without a human queue.

v1 (``raed_agritrust.qualification.ledger``) keeps every machine-researched
source at ``rights_review`` until a human flips it to ``approved``; machine
verdicts could never unlock a purpose. The user's autonomous mandate replaces
that human gate with a two-layer automatic check:

1. the original AI rights research (kept immutable, 138 sources);
2. an evidence audit that re-derives each purpose verdict strictly from the
   quoted license text and local snapshot caches (``rights-audit`` files).

A purpose becomes ``yes`` in the v2 ledger only when BOTH layers agree it is
supported; any disagreement degrades to ``unknown`` (fail closed). Records
with at least one verified ``yes`` get status ``approved`` under review mode
``auto_verified`` with ``human_review_performed: false`` — never presented as
``human_confirmed`` or ``expert_verified``. All-research-no records become
``rejected`` with a written reason; anything else stays ``rights_review``
(quarantine per purpose downstream).

v1 behavior is preserved: v1 schemas, statuses and the researched ledger file
are read-only inputs; baseline conflicts still block; every ``yes`` points at
a resolvable ``permission_evidence_ref`` whose SHA-256 is bound into the
record.
"""
from __future__ import annotations

import json
from pathlib import Path

from .. import sources
from ..data_pipeline.contract import digest, file_hash
from . import AUTO_QUALIFICATION_VERSION, REVIEW_BASES, REVIEW_LEDGER_SCHEMA, REVIEW_MODE

V2_ONLY_KEYS = (
    "review_mode", "review_basis", "human_review_performed", "license_family",
    "license_version", "license_version_conflict", "obligations", "audit_ref",
    "audit_ref_sha256", "research_evidence_ref", "research_evidence_sha256",
    "research_open_questions", "valid_from", "valid_until", "protocol_version",
)

_PURPOSES = sources.PURPOSES


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def combine_verdicts(research: dict, recheck: dict) -> dict[str, str]:
    """Layer the audit recheck over the research verdicts (fail closed)."""
    combined: dict[str, str] = {}
    for purpose in _PURPOSES:
        r = research.get(purpose)
        a = recheck.get(purpose)
        if r == "yes" and a == "yes":
            combined[purpose] = "yes"
        elif r == "no" or a == "no":
            combined[purpose] = "no"
        elif r in sources.RIGHTS_VALUES and a in sources.RIGHTS_VALUES:
            # any disagreement or unknown on either side degrades to unknown
            combined[purpose] = "unknown" if r != a else r
        else:
            combined[purpose] = "unknown"
    return combined


def build_v2_record(researched: dict, audit: dict, *, run_id: str, auto_identity: str,
                    reviewed_at: str, valid_until: str, audit_rel: str,
                    audit_sha256: str, research_rel: str, research_sha256: str,
                    supersede_ref: str) -> dict:
    """Assemble one v2 ledger record from the researched record + audit finding."""
    rights = combine_verdicts(researched.get("rights", {}), audit.get("verdict_recheck", {}))
    any_yes = any(v == "yes" for v in rights.values())
    all_no = all(v == "no" for v in rights.values())
    if any_yes:
        status = "approved"
    elif all_no:
        status = "rejected"
    else:
        status = "rights_review"
    obligations = {
        "attribution": audit.get("attribution_required"),
        "sharealike": audit.get("sharealike"),
        "noncommercial_only": audit.get("noncommercial_only"),
        "ai_use_ban": audit.get("ai_use_ban"),
        "revocable": audit.get("revocable"),
    }
    record = {
        "source_id": researched["source_id"],
        "status": status,
        "rights": rights,
        "publisher": researched.get("publisher"),
        "title": researched.get("title"),
        "canonical_url": researched.get("canonical_url"),
        "retrieved_at": researched.get("retrieved_at") or reviewed_at,
        "document_type": researched.get("document_type"),
        "authority_level": researched.get("authority_level"),
        "region": researched.get("region"),
        "contains_personal_data": bool(researched.get("contains_personal_data", False)),
        "retention_rule": researched.get("retention_rule"),
        "permission_evidence_ref": audit_rel,
        "reviewer": auto_identity,
        "reviewed_at": reviewed_at,
        "review_due_at": valid_until,
        "rejection_reason": ("auto audit: no purpose supported by license evidence" if status == "rejected" else None),
        "supersedes": [supersede_ref],
        "human_approval_required": False,
        "new_candidate": False,
        "protocol_version": AUTO_QUALIFICATION_VERSION,
        "review_mode": REVIEW_MODE,
        "review_basis": "official_source_checked",
        "human_review_performed": False,
        "license_family": audit.get("license_family"),
        "license_version": audit.get("license_version"),
        "license_version_conflict": audit.get("license_version_conflict"),
        "obligations": obligations,
        "audit_ref": audit_rel,
        "audit_ref_sha256": audit_sha256,
        "research_evidence_ref": research_rel,
        "research_evidence_sha256": research_sha256,
        "research_open_questions": researched.get("research_open_questions", []),
        "valid_from": reviewed_at,
        "valid_until": valid_until,
        "notes": (researched.get("notes") or "")[:800],
    }
    return record


class AutoLedger:
    """Effective v2 rights decisions over baseline + researched + v2 records."""

    def __init__(self, root: Path, baseline_ledger_paths: list[str],
                 researched_ledger_rel: str, v2_ledger_rel: str | None):
        self.root = root
        self.baseline_refs: dict[str, list[tuple[str, dict]]] = {}
        for rel in baseline_ledger_paths:
            payload = load_json(root / rel)
            lid = payload.get("ledger_id") or Path(rel).stem
            for record in payload.get("records", []):
                sid = record.get("source_id")
                if isinstance(sid, str) and sid:
                    self.baseline_refs.setdefault(sid, []).append((f"{rel}#{lid}", record))
        self.researched: dict[str, tuple[str, dict]] = {}
        res_payload = load_json(root / researched_ledger_rel)
        res_lid = res_payload.get("ledger_id") or Path(researched_ledger_rel).stem
        for record in res_payload.get("records", []):
            sid = record.get("source_id")
            if isinstance(sid, str) and sid:
                self.researched[sid] = (f"{researched_ledger_rel}#{res_lid}", record)
        self.v2: dict[str, tuple[str, dict]] = {}
        if v2_ledger_rel:
            v2_payload = load_json(root / v2_ledger_rel)
            v2_lid = v2_payload.get("ledger_id") or Path(v2_ledger_rel).stem
            for record in v2_payload.get("records", []):
                sid = record.get("source_id")
                if isinstance(sid, str) and sid:
                    if sid in self.v2:
                        raise ValueError(f"duplicate v2 record for {sid}")
                    self.v2[sid] = (f"{v2_ledger_rel}#{v2_lid}", record)
        self._cache: dict[tuple[str, ...], dict] = {}

    def effective_record(self, sid: str) -> dict | None:
        hit = self.v2.get(sid)
        if hit:
            return hit[1]
        hit = self.researched.get(sid)
        if hit:
            return hit[1]
        refs = self.baseline_refs.get(sid)
        return refs[-1][1] if refs else None

    def decisions(self, sids: list[str]) -> dict:
        key = tuple(sorted(set(s for s in sids if s)))
        if key in self._cache:
            return self._cache[key]
        reasons: list[str] = []
        purpose_reasons: dict[str, list[str]] = {p: [] for p in _PURPOSES}
        refs: list[str] = []
        evidence: list[str] = []
        if not key:
            reasons.append("source_unmapped")
        for sid in key:
            record = self.effective_record(sid)
            if record is None:
                purpose_reasons = {p: reasons + [f"source_unregistered:{sid}"] for p in _PURPOSES}
                continue
            refs.append(f"{self._ref(sid)}#source_id={sid}")
            if record.get("permission_evidence_ref"):
                evidence.append(record["permission_evidence_ref"])
            for issue in sources.validate_record(record):
                if issue.severity == "error":
                    reasons.append(f"{issue.code}:{sid}")
            for purpose in _PURPOSES:
                denial = sources.gate(record, purpose)
                if denial is not None:
                    purpose_reasons[purpose].append(f"{denial.code}:{sid}")
        results = {"purposes": {}, "ledger_ref": sorted(set(refs)),
                   "permission_evidence_ref": sorted(set(evidence)),
                   "source_ids": list(key),
                   "source_validation_errors": sorted({r.split(":")[0] for r in reasons})}
        for purpose in _PURPOSES:
            codes = purpose_reasons[purpose] + reasons
            results["purposes"][purpose] = {
                "eligible": not codes,
                "reason_codes": sorted(set(codes)),
            }
        results["decision_ref"] = digest([key, refs, results])
        self._cache[key] = results
        return results

    def _ref(self, sid: str) -> str:
        hit = self.v2.get(sid) or self.researched.get(sid)
        if hit:
            return hit[0]
        refs = self.baseline_refs.get(sid)
        return refs[-1][0] if refs else f"unknown#{sid}"


def write_v2_ledger(root: Path, out_path: Path, records: list[dict], *, run_id: str,
                    reviewed_at: str) -> dict:
    """Validate + write the v2 ledger atomically (refuse overwrite)."""
    payload = {
        "schema_version": REVIEW_LEDGER_SCHEMA,
        "ledger_id": f"sources.auto-verified-{run_id}",
        "created_at": reviewed_at,
        "review_mode": REVIEW_MODE,
        "protocol_version": AUTO_QUALIFICATION_VERSION,
        "notice": ("自动权利查证台账：判定由机器证据审计得出，human_review_performed=false，"
                   "不冒称 human_confirmed 或 expert_verified；unknown/no 用途继续隔离。"),
        "records": records,
    }
    issues = sources.validate_ledger(payload)
    errors = [i for i in issues if i.severity == "error"]
    if errors:
        raise ValueError("v2 ledger failed validation: " + "; ".join(
            f"{i.code}@{i.field}: {i.message}" for i in errors[:10]))
    if out_path.exists():
        raise ValueError(f"v2 ledger already exists, refusing overwrite: {out_path}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(".json.partial")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(out_path)
    return {
        "path": out_path.relative_to(root).as_posix(),
        "sha256": file_hash(out_path),
        "records": len(records),
        "review_mode": REVIEW_MODE,
    }
