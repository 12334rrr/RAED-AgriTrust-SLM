"""v2 automatic acceptance rules: purpose decisions for records, chunks and QA.

The v1 pipeline required ``quality_pending_expert`` and ``claims_support_pending``
to be lifted by human review. Under the autonomous mandate the equivalent
checks run automatically with declared machine bases:

- quality: baseline terminal state (``content_candidate`` already passed the
  agri-domain/placeholder/high-risk ladder of ``agri-signals-v2``) plus a v2
  chunk/QA-level rule re-check — basis ``structured_rule_checked``.
- evidence: knowledge chunks inherit the baseline validation-stage span
  attestation (``contract.validate_chunk`` ran on every chunk in
  ``full-20261008-v3``, hash-bound); anything cited by QA is re-verified
  exactly (``exact_span_checked``). High-risk material is quarantined unless
  label conditions are complete.
- benchmark/eval-origin exclusion and family splits are inherited unchanged.

Every decision returns ``{eligible, reason_codes}`` per purpose plus the
machine ``review_basis`` actually used; no code path can emit
``expert_verified``.
"""
from __future__ import annotations

import re

from .. import sources
from ..data_pipeline.quality import PII, PLACEHOLDER, RISK
from . import (
    AUTO_EVIDENCE_VERSION, V2_EVIDENCE_PREFIX, V2_POLICY_PREFIX, V2_QUALITY_PREFIX,
)

MIN_CHUNK_CHARS = 20
MIN_QA_QUESTION_CHARS = 6
MAX_QA_QUESTION_CHARS = 200
MAX_QA_ANSWER_CHARS = 1200

# Pesticide/label slots that must be present before a high-risk application
# answer may be released; the baseline never populates these (all-None
# pesticide_fields), so under the conservative policy every high-risk item
# quarantines unless a caller proves otherwise.
HIGH_RISK_SLOTS = ("formulation", "concentration", "crop", "target", "dose_unit",
                   "usage", "phi_days")

_CHROMIUM = re.compile(r"^\s*(责任编辑|来源[：:|]|作者[：:|]|编辑[：:|]|【|打印|关闭|分享|扫一扫|首页\s*>|当前位置)")


def quality_v2_codes_for_record(state: str, risk: int, *, pesticide_fields: dict | None = None) -> list[str]:
    codes: list[str] = []
    if state != "content_candidate":
        codes.append(f"{V2_QUALITY_PREFIX}not_candidate:{state}")
    if risk:
        missing = [s for s in HIGH_RISK_SLOTS
                   if not pesticide_fields or not (pesticide_fields.get(s) or "").strip()]
        codes.append(f"{V2_QUALITY_PREFIX}high_risk_missing_conditions:" + ",".join(missing[:6]))
    return codes


def quality_v2_codes_for_text(text: str, *, min_chars: int = MIN_CHUNK_CHARS) -> list[str]:
    codes: list[str] = []
    if len(text) < min_chars:
        codes.append(f"{V2_QUALITY_PREFIX}too_short")
    # Baseline placeholder semantics: only a whole field shaped like random
    # garbage is a rejection signal (v1 agri-signals-v2, anchored regex).
    tail = re.search(r"[A-Za-z0-9_-]{10,}\Z", text)
    if tail and PLACEHOLDER.fullmatch(tail[0]):
        codes.append(f"{V2_QUALITY_PREFIX}placeholder_signal")
    if any(marker in text for marker in ("@", "sk-", "AKIA", "-----BEGIN ")) and PII.search(text):
        codes.append(f"{V2_QUALITY_PREFIX}sensitive_signal")
    if _CHROMIUM.match(text):
        codes.append(f"{V2_QUALITY_PREFIX}boilerplate_head")
    return codes


def high_risk_text(text: str) -> bool:
    return bool(RISK.search(text or ""))


def purpose_decision_v2(*, rights_purposes: dict, state: str, benchmark: bool,
                        risk: int, quality_extra: list[str] | None = None,
                        evidence_extra: list[str] | None = None,
                        split: str | None = None,
                        three_filters: dict | None = None,
                        teacher_gate_open: bool = False,
                        require_train_split: bool = False) -> dict:
    """Compute v2 per-purpose eligibility.

    ``rights_purposes`` is the AutoLedger decision ``purposes`` map (eligible +
    reason_codes per purpose). Quality/evidence inputs come from the caller so
    records, chunks and QA rows can share one decision rule.
    """
    quality_codes = quality_v2_codes_for_record(state, risk) + list(quality_extra or [])
    benchmark_codes = ["benchmark_or_eval_origin_excluded"] if benchmark else []
    results: dict[str, dict] = {}
    for purpose in sources.PURPOSES:
        verdict = rights_purposes.get(purpose, {})
        codes = list(verdict.get("reason_codes", []))
        if verdict.get("eligible") is not True:
            codes.append(f"{V2_POLICY_PREFIX}purpose_not_explicitly_eligible:{purpose}")
        codes += quality_codes
        codes += benchmark_codes
        codes += list(evidence_extra or [])
        if purpose == "distill":
            if not teacher_gate_open:
                codes.append(f"{V2_POLICY_PREFIX}teacher_gate_closed")
            if not three_filters:
                codes.append(f"{V2_POLICY_PREFIX}three_filters_not_passed")
            else:
                for stage, verdict in sorted(three_filters.items()):
                    if not verdict.get("passed"):
                        codes.append(f"{V2_POLICY_PREFIX}three_filters_not_passed:{stage}")
        if require_train_split and purpose == "train" and split != "train":
            codes.append(f"{V2_POLICY_PREFIX}split_not_train")
        results[purpose] = {"eligible": not codes, "reason_codes": sorted(set(codes))}
    return results


def evidence_basis_for_chunk(parent_state_attested: bool, span_reverified: bool) -> dict:
    """Declare the machine evidence basis carried by a knowledge chunk."""
    if span_reverified:
        return {"status": "traceable", "basis": "exact_span_checked",
                "protocol_version": AUTO_EVIDENCE_VERSION}
    if parent_state_attested:
        return {"status": "traceable", "basis": "baseline_span_attestation",
                "protocol_version": AUTO_EVIDENCE_VERSION,
                "note": ("full-20261008-v3 validate_stage re-sliced every chunk against its "
                         "parent normalized text (hash-bound); v2 re-verified a sample only")}
    return {"status": "absent", "basis": "unresolved",
            "protocol_version": AUTO_EVIDENCE_VERSION}


def qa_decision(*, question: str, answer: str, rights_purposes: dict, split: str,
                benchmark: bool, high_risk: bool, evidence_fields: dict | None = None,
                duplicate_of: str | None = None) -> dict:
    """v2 acceptance decision for one ordinary QA sample (train purpose)."""
    quality_extra: list[str] = []
    if not (question or "").strip():
        quality_extra.append(f"{V2_QUALITY_PREFIX}empty_question")
    elif not (MIN_QA_QUESTION_CHARS <= len(question) <= MAX_QA_QUESTION_CHARS):
        quality_extra.append(f"{V2_QUALITY_PREFIX}question_length")
    if not (answer or "").strip():
        quality_extra.append(f"{V2_QUALITY_PREFIX}empty_answer")
    elif len(answer) > MAX_QA_ANSWER_CHARS:
        quality_extra.append(f"{V2_QUALITY_PREFIX}answer_too_long")
    if question and question.strip() == (answer or "").strip():
        quality_extra.append(f"{V2_QUALITY_PREFIX}answer_repeats_question")
    if PLACEHOLDER.search(question or "") or PLACEHOLDER.search(answer or ""):
        quality_extra.append(f"{V2_QUALITY_PREFIX}placeholder_signal")
    if PII.search(question or "") or PII.search(answer or ""):
        quality_extra.append(f"{V2_QUALITY_PREFIX}sensitive_signal")
    if duplicate_of:
        quality_extra.append(f"{V2_POLICY_PREFIX}duplicate_of:{duplicate_of[:16]}")
    # High-risk (pesticide) QA: conservative quarantine unless label conditions
    # are complete; the baseline never supplies them, so these never release.
    risk_codes: list[str] = []
    if high_risk:
        evidence_fields = evidence_fields or {}
        complete = all((evidence_fields.get(s) or "").strip() for s in HIGH_RISK_SLOTS)
        risk_codes.append(f"{V2_QUALITY_PREFIX}high_risk_missing_conditions"
                          if not complete else f"{V2_QUALITY_PREFIX}high_risk_conditions_complete")
    quality_extra += risk_codes
    return purpose_decision_v2(
        rights_purposes=rights_purposes, state="content_candidate",
        benchmark=benchmark, risk=0, quality_extra=quality_extra, split=split,
        require_train_split=True)
