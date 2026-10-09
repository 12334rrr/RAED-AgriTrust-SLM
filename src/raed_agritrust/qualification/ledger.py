"""Effective source-ledger resolution and rights-research ingestion.

Baseline ledgers stay untouched in Git history. A qualification run selects,
per ``source_id``, exactly one *effective* version:

- a qualification ledger record, which must declare ``supersedes`` (the
  baseline ledger refs it replaces), carry a resolvable
  ``permission_evidence_ref``, an honest reviewer identity and
  ``human_approval_required``; or
- when several baseline versions exist, they must agree on every
  non-``unknown`` rights value. Contradiction marks the source
  ``source_ledger_conflict`` and blocks every purpose until a reviewed
  version resolves it.

Taking the newest version is only allowed through the explicit supersede
path: a conflicting older clause is never silently swallowed by a newer
record.
"""
from __future__ import annotations

import json
from pathlib import Path

from .. import sources
from ..data_pipeline.contract import digest, file_hash
from . import RESEARCH_SCHEMA, REVIEW_LEDGER_SCHEMA


REVIEW_MODES = ("automated_research_pending_human_confirmation", "human_confirmed")


def _load_ledger(path: Path) -> tuple[str, list[dict], str | None]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not payload.get("schema_version") or not isinstance(payload.get("records"), list):
        raise ValueError(f"invalid ledger payload: {path}")
    mode = payload.get("review_mode")
    if mode is not None and mode not in REVIEW_MODES:
        raise ValueError(f"invalid review_mode {mode!r} in {path}")
    # Baseline ledgers predate the ledger_id field; the filename is a stable id.
    ledger_id = payload.get("ledger_id") or path.stem
    return ledger_id, payload["records"], mode


class EffectiveLedger:
    """One effective version per source_id, plus honest conflict tracking."""

    def __init__(self, root: Path, baseline_paths: list[str], qualification_paths: list[str]):
        self.root = root
        self.baseline_refs: dict[str, list[tuple[str, dict]]] = {}
        for rel in baseline_paths:
            ledger_id, records, _ = _load_ledger(root / rel)
            for record in records:
                self.baseline_refs.setdefault(record["source_id"], []).append((f"{rel}#{ledger_id}", record))
        self.qual_refs: dict[str, tuple[str, dict]] = {}
        self.qual_modes: dict[str, str | None] = {}
        for rel in qualification_paths:
            ledger_id, records, mode = _load_ledger(root / rel)
            for record in records:
                sid = record.get("source_id")
                if not isinstance(sid, str) or not sid:
                    raise ValueError(f"qualification ledger {rel} has a record without source_id")
                if sid in self.qual_refs:
                    raise ValueError(f"source_id {sid} appears twice in qualification ledgers")
                self.qual_refs[sid] = (f"{rel}#{ledger_id}", record)
                self.qual_modes[sid] = mode
        self.versions, self.urls = {}, {}
        self._conflicts: dict[str, list[str]] = {}
        self._effective_ref: dict[str, str] = {}
        for sid, refs in sorted(self.baseline_refs.items()):
            strict: dict[str, str] = {}
            conflict = False
            for _, record in refs:
                for purpose, value in (record.get("rights") or {}).items():
                    if value in sources.RIGHTS_VALUES and value != "unknown":
                        if strict.get(purpose, value) != value:
                            conflict = True
                        strict[purpose] = value
            self._conflicts[sid] = (["baseline versions disagree on explicit rights values: " + sid] if conflict else [])
            self.versions[sid] = refs
        for sid, (ref, record) in self.qual_refs.items():
            self._validate_supersede(sid, ref, record, self.qual_modes.get(sid))
            self._conflicts.pop(sid, None)
            self.versions[sid] = [(ref, record)]
        for sid, (ref, record) in list(self.qual_refs.items()) + [
            (sid, refs[-1]) for sid, refs in self.baseline_refs.items() if sid not in self.qual_refs
        ]:
            self._effective_ref[sid] = ref
            url = (record.get("canonical_url") or "").rstrip("/")
            if url:
                self.urls.setdefault(url, set()).add(sid)
        self.cache: dict[tuple[str, ...], dict] = {}

    def _validate_supersede(self, sid: str, ref: str, record: dict, mode: str | None) -> None:
        superseded = record.get("supersedes") or []
        if not superseded and sid not in self.baseline_refs and record.get("new_candidate"):
            # A genuinely new candidate source has no prior version to supersede.
            pass
        elif not superseded:
            raise ValueError(f"{ref}: qualification record {sid} must declare supersedes")
        for target in superseded:
            if "#" not in target:
                raise ValueError(f"{ref}: supersedes ref {target!r} must be 'path#ledger_id'")
            target_path = target.split("#", 1)[0]
            if not (self.root / target_path).exists():
                raise ValueError(f"{ref}: supersedes ref points at a missing ledger file: {target}")
        evidence = record.get("permission_evidence_ref")
        if record.get("rights") and any(v == "yes" for v in record["rights"].values()):
            if not isinstance(evidence, str) or not evidence.strip():
                raise ValueError(f"{ref}: rights yes without permission_evidence_ref")
        if isinstance(evidence, str) and evidence.strip() and not (self.root / evidence).exists():
            # A filled evidence ref must resolve even for all-unknown verdicts:
            # the research provenance file is part of the audit trail.
            raise ValueError(f"{ref}: permission_evidence_ref does not resolve: {evidence}")
        if mode != "human_confirmed" and not record.get("human_approval_required"):
            raise ValueError(
                f"{ref}: automated rights research must keep human_approval_required=true; "
                "a machine verdict is not a human rights approval")
        if mode == "human_confirmed" and record.get("human_approval_required"):
            raise ValueError(
                f"{ref}: a human_confirmed ledger record must set human_approval_required=false; "
                "stale flags make the confirmation state unreadable")

    def source_for_url(self, url: str) -> str | None:
        ids = self.urls.get((url or "").rstrip("/"), set())
        return next(iter(ids)) if len(ids) == 1 else None

    def effective_record(self, sid: str) -> dict | None:
        row = self.versions.get(sid)
        return row[-1][1] if row else None

    def conflicts(self, sids: list[str]) -> list[str]:
        out: list[str] = []
        for sid in sorted(set(sids)):
            out.extend(self._conflicts.get(sid, []))
        return out

    def decisions(self, sids: list[str]) -> dict:
        """Mirror data_pipeline.rights.Registry.decisions over the effective set."""
        sids = sorted(set(s for s in sids if s))
        key = tuple(sids)
        if key in self.cache:
            return self.cache[key]
        refs, evidence, validation, results = [], [], [], {}
        reasons: list[str] = []
        if not sids:
            reasons.append("source_unmapped")
        for sid in sids:
            variants = self.versions.get(sid, [])
            if not variants:
                reasons.append("source_unregistered:" + sid)
            for ref, source in variants:
                issues = sources.validate_record(source)
                validation.extend(i.code for i in issues if i.severity == "error")
                for purpose in sources.PURPOSES:
                    denial = sources.gate(source, purpose)
                    if denial:
                        results.setdefault(purpose, []).append(denial.code + ":" + sid)
                refs.append(ref + "#source_id=" + sid)
                if source.get("permission_evidence_ref"):
                    evidence.append(source["permission_evidence_ref"])
        reasons.extend(self.conflicts(sids))
        for purpose in sources.PURPOSES:
            purpose_reasons = sorted(set(results.get(purpose, [])))
            results[purpose] = {"eligible": not purpose_reasons and not reasons,
                                "reason_codes": purpose_reasons + sorted(set(reasons))}
        out = {"ledger_ref": sorted(set(refs)), "permission_evidence_ref": sorted(set(evidence)),
               "source_ids": sids, "source_validation_errors": sorted(set(validation)), "purposes": results,
               "decision_ref": digest([sids, refs, results])}
        self.cache[key] = out
        return out

    def dataset_mapping(self, dataset_urls: dict[str, str]) -> dict[str, str | None]:
        """Resolve canonical dataset -> source_id over effective ledger URLs."""
        return {name: self.source_for_url(url) for name, url in sorted(dataset_urls.items())}


NC_MARKS = ("NonCommercial", "BY-NC", "非商业")
SA_MARKS = ("ShareAlike", "BY-SA", "相同方式共享")


def _license_flags(verdict: dict) -> tuple[bool, bool]:
    blob = " ".join([str(verdict.get("license_name") or ""), str(verdict.get("material_scope") or ""),
                     str(verdict.get("rationale") or "")]).lower()
    nc = any(mark.lower() in blob for mark in NC_MARKS)
    sa = any(mark.lower() in blob for mark in SA_MARKS)
    return nc, sa


def new_source_record(sid: str, *, publisher: str, title: str, url: str, retrieved_at: str,
                      document_type: str, authority_level: str, region: str | None,
                      verdicts: dict[str, str], evidence_ref: str, reviewer: str,
                      reviewed_at: str, supersedes: list[str], material_scope: str,
                      rationale: str, open_questions: list[str], confidence: str,
                      reachability: str, evidence_quotes: list[dict], notes: str = "",
                      commercial_restriction: bool | None = None,
                      sharealike: bool | None = None) -> dict:
    """One qualification ledger record produced by honest automated research."""
    return {
        "source_id": sid, "status": "rights_review",
        "rights": {p: verdicts.get(p, "unknown") for p in sources.PURPOSES},
        "publisher": publisher, "title": title, "canonical_url": url,
        "retrieved_at": retrieved_at, "document_type": document_type,
        "authority_level": authority_level, "region": region,
        "contains_personal_data": False, "retention_rule": None,
        "permission_evidence_ref": evidence_ref,
        "reviewer": reviewer, "reviewed_at": reviewed_at, "review_due_at": None,
        "rejection_reason": None,
        "supersedes": supersedes,
        "human_approval_required": True,
        "new_candidate": not supersedes,
        "research_material_scope": material_scope,
        "research_commercial_restriction": commercial_restriction,
        "research_sharealike_obligation": sharealike,
        "research_rationale": rationale[:1000],
        "research_open_questions": open_questions[:12],
        "research_confidence": confidence,
        "research_reachability": reachability,
        "research_evidence_quotes": evidence_quotes[:8],
        "notes": notes[:800],
    }


def load_research(research_dir: Path) -> dict[str, dict]:
    """Load every rights-research verdict file into source_id -> verdict map."""
    out: dict[str, dict] = {}
    for path in sorted(research_dir.glob("*.json")):
        if path.name in ("brief.json",) or path.name.startswith("_"):
            continue  # brief and underscore-prefixed agent scratch files are not verdicts
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload.get("schema_version") != RESEARCH_SCHEMA:
            raise ValueError(f"unsupported research schema in {path.name}: {payload.get('schema_version')}")
        for row in payload.get("sources", []):
            sid = row.get("source_id")
            if not sid:
                raise ValueError(f"research file {path.name} has a verdict without source_id")
            if sid in out:
                raise ValueError(f"source {sid} has verdicts in two research files")
            for purpose, value in row.get("verdicts", {}).items():
                if purpose not in sources.PURPOSES or value not in sources.RIGHTS_VALUES:
                    raise ValueError(f"invalid verdict {purpose}={value!r} for {sid}")
            out[sid] = {**row, "_file": path.name}
    return out


def build_qualification_ledger(root: Path, cfg: dict, ledger: EffectiveLedger,
                               research: dict[str, dict]) -> tuple[dict, dict]:
    """Assemble the run's rights ledger from baseline records + research verdicts."""
    brief = json.loads((root / cfg["research"]["brief"]).read_text(encoding="utf-8"))
    researcher = cfg["research"]["researcher_identity"]
    reviewed_at = cfg["review_cutoff_date"]
    records, stats = [], {"researched": 0, "unreached": 0, "missing_research": 0, "new_candidates": 0}
    for row in brief["sources"]:
        sid = row["source_id"]
        baseline_refs = [ref for ref, _ in ledger.baseline_refs.get(sid, [])]
        verdict = research.get(sid)
        if verdict is None:
            stats["missing_research"] += 1
            record = new_source_record(
                sid, publisher=row.get("publisher") or "", title=row.get("title") or "",
                url=row.get("url") or "", retrieved_at="2026-10-09",
                document_type=row.get("doc_type") or "other",
                authority_level=row.get("authority") or "unknown", region=row.get("region"),
                verdicts={}, evidence_ref=cfg["research"]["brief"],
                reviewer=researcher, reviewed_at=reviewed_at, supersedes=baseline_refs,
                material_scope="not_researched_this_round", rationale="本轮未完成查证，全部用途保持 unknown。",
                open_questions=["rights research pending"], confidence="low",
                reachability="unreachable", evidence_quotes=[],
                notes="; ".join(filter(None, [row.get("notes"), row.get("rights_concern")])))
        else:
            stats["researched"] += 1
            if verdict.get("reachability") == "unreachable":
                stats["unreached"] += 1
            quotes = [{"url": e.get("url"), "quote": (e.get("quote") or "")[:400]}
                      for e in verdict.get("evidence", []) if e.get("quote")]
            evidence_ref = "data/interim/qualification/" + cfg["baseline_run"]["run_id"].replace(
                "full", "qualification") + "/rights-research/" + verdict["_file"]
            if not (root / evidence_ref).exists():
                evidence_ref = cfg["research"]["dir"] + "/" + verdict["_file"]
            record = new_source_record(
                sid, publisher=row.get("publisher") or "", title=row.get("title") or "",
                url=row.get("url") or "", retrieved_at=row.get("retrieved_at") or "2026-10-09",
                document_type=row.get("doc_type") or "other",
                authority_level=row.get("authority") or "unknown", region=row.get("region"),
                verdicts=verdict.get("verdicts", {}),
                evidence_ref=evidence_ref, reviewer=researcher, reviewed_at=reviewed_at,
                supersedes=baseline_refs,
                material_scope=verdict.get("material_scope") or "",
                rationale=verdict.get("rationale") or "",
                open_questions=verdict.get("open_questions") or [],
                confidence=verdict.get("confidence") or "low",
                reachability=verdict.get("reachability") or "unreachable",
                evidence_quotes=quotes,
                commercial_restriction=_license_flags(verdict)[0],
                sharealike=_license_flags(verdict)[1],
                notes="; ".join(filter(None, [row.get("rights_concern"), verdict.get("license_name")])))
        records.append(record)
    for sid, verdict in research.items():
        if sid not in {r["source_id"] for r in records}:
            stats["new_candidates"] += 1
            stats["researched"] += 1
            quotes = [{"url": e.get("url"), "quote": (e.get("quote") or "")[:400]}
                      for e in verdict.get("evidence", []) if e.get("quote")]
            records.append(new_source_record(
                sid, publisher=verdict.get("rights_holder") or "", title=sid,
                url=(verdict.get("evidence") or [{}])[0].get("url", ""),
                retrieved_at="2026-10-09", document_type="dataset",
                authority_level="community", region=None,
                verdicts=verdict.get("verdicts", {}),
                evidence_ref=cfg["research"]["dir"] + "/" + verdict["_file"],
                reviewer=researcher, reviewed_at=reviewed_at, supersedes=[],
                material_scope=verdict.get("material_scope") or "",
                rationale=verdict.get("rationale") or "",
                open_questions=verdict.get("open_questions") or [],
                confidence=verdict.get("confidence") or "low",
                reachability=verdict.get("reachability") or "unreachable",
                evidence_quotes=quotes,
                commercial_restriction=_license_flags(verdict)[0],
                sharealike=_license_flags(verdict)[1],
                notes="qualification 新增候选来源（补 source_unmapped）"))
    ledger_payload = {
        "schema_version": REVIEW_LEDGER_SCHEMA,
        "ledger_id": "sources.qualified-" + cfg["review_cutoff_date"].replace("-", ""),
        "created_at": cfg["review_cutoff_date"],
        "review_mode": "automated_research_pending_human_confirmation",
        "records": records,
    }
    issues = sources.validate_ledger(ledger_payload, as_of=cfg["review_cutoff_date"])
    errors = [i for i in issues if i.severity == "error"]
    if errors:
        raise ValueError("qualification ledger failed validation: " + "; ".join(
            f"{i.code}({i.field})" for i in errors[:8]))
    return ledger_payload, stats


def ledger_file_report(root: Path, path: Path) -> dict:
    return {"path": path.relative_to(root).as_posix(), "sha256": file_hash(path),
            "bytes": path.stat().st_size, "records": len(json.loads(path.read_text(encoding="utf-8"))["records"])}
