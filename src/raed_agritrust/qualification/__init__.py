"""Candidate data qualification: rights research, evidence, expert packages, eligibility.

This package turns the completed ``full-20261008-v3`` normalization snapshot into
auditable per-purpose qualification. It never modifies the baseline snapshot:
all new state lives in sidecars under a fresh ``qualification_run_id``.
"""

QUALIFICATION_VERSION = "qualification-v1"
REVIEW_LEDGER_SCHEMA = "qualification-rights-ledger-v1"
RESEARCH_SCHEMA = "rights-research-v1"
PACKAGE_SCHEMA = "expert-review-package-v1"
REVIEW_IMPORT_SCHEMA = "expert-review-import-v1"
ELIGIBILITY_SCHEMA = "eligibility-sidecar-v1"
EVIDENCE_SCHEMA = "evidence-sidecar-v1"

# Reasons derived purely from the rights ledger. Eligibility recomputation
# replaces these with the effective-ledger verdict and keeps every other
# reason (quality, evidence, benchmark, three-filters) from the baseline row.
RIGHTS_REASON_PREFIXES = (
    "status_not_approved",
    "source_unregistered",
    "source_unmapped",
    "rights_not_yes",
)
