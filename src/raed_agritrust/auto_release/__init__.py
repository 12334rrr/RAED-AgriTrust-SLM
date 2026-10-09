"""Autonomous (no-new-human-review) data qualification and release, v2 protocol.

The v1 qualification pipeline (``raed_agritrust.qualification``) required one
human rights confirmation per source plus expert sign-off per fragment before
any purpose became eligible, and its export stage only touched empty formal
files. The user chose a fully autonomous route for this round: materials that
cannot be auto-confirmed are quarantined and the rest keeps flowing; no human
queue may become a run dependency.

This package implements the replacement protocol:

- ``auto-agri-qualification-v2``: per-purpose eligibility computed from the
  effective ledger (v2 auto-verified mode), rule-based quality re-checks,
  exact-span evidence checks and split/benchmark exclusion.
- ``auto-agri-evidence-v2``: span/claim verification with declared coordinate
  systems; machine bases never masquerade as ``expert_verified``.
- ``auto-agri-release-v2``: real non-empty streaming exports, retrieval index,
  automatic evaluation and consumer checks.

Every result row carries its protocol version and ``review_basis``; automatic
verdicts also carry ``human_review_performed: false``. Frozen v1 objects
(ledgers, sidecars, protocols, snapshot) stay read-only.
"""

AUTO_QUALIFICATION_VERSION = "auto-agri-qualification-v2"
AUTO_EVIDENCE_VERSION = "auto-agri-evidence-v2"
AUTO_RELEASE_VERSION = "auto-agri-release-v2"

REVIEW_LEDGER_SCHEMA = "auto-agri-rights-ledger-v2"
REVIEW_MODE = "auto_verified"
ELIGIBILITY_SCHEMA = "auto-agri-eligibility-sidecar-v2"
EVIDENCE_SCHEMA = "auto-agri-evidence-sidecar-v2"
RELEASE_MANIFEST_SCHEMA = "auto-agri-release-manifest-v2"
RUN_CONFIG_SCHEMA = "auto-agri-run-config-v2"
AUTOMATIC_EVAL_SCHEMA = "auto-agri-automatic-eval-v2"

# Review bases defined by the protocol. The first five are machine bases and
# must never be recorded as ``expert_verified``; automatic rows additionally
# set ``human_review_performed`` false.
REVIEW_BASES = (
    "official_source_checked",
    "exact_span_checked",
    "structured_rule_checked",
    "published_gold_reused",
    "model_assisted_uncalibrated",
    "expert_verified",
    "unresolved",
)

# Whole-object terminal states for one record/chunk/QA under the v2 protocol.
OBJECT_TERMINAL_STATES = (
    "accepted_auto",
    "quarantine",
    "metadata_only",
    "rejected",
    "duplicate_linked",
)

# Reason-code namespaces emitted by this protocol. Rights codes are inherited
# from sources.gate/validate_record; the rest are v2-specific.
V2_QUALITY_PREFIX = "quality_v2_"
V2_EVIDENCE_PREFIX = "evidence_v2_"
V2_POLICY_PREFIX = "policy_v2_"
