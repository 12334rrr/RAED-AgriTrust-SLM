"""Source ledger validation: per-purpose rights, review evidence, use gating.

This module encodes the data-rights policy documented in
``docs/research/2026-10-05-data-compliance.md`` (sections 2 and 3):

- Rights are recorded per purpose (download, index, train, distill,
  redistribute, external_teacher), never as a single boolean. A missing
  right is never treated as "yes" and "unknown" is never approval.
- Records move through ``discovered -> rights_review -> approved ->
  ingested -> validated`` with the side/terminal states ``quarantine``,
  ``rejected`` and ``expired``. Rejected and expired records must keep a
  written reason and never silently become usable again: :func:`gate` only
  lets records in the approved/ingested/validated states through.
- Any claimed "yes" must point at ``permission_evidence_ref``; personal
  data requires an explicit ``retention_rule`` before the record may be
  approved for any purpose. ``contains_personal_data`` is itself mandatory and
  must be a real boolean: an absent or non-boolean flag fails closed instead of
  defaulting to "no personal data".

Standard library only and deterministic: the module never reads the clock.
Callers pass ``as_of`` (an ISO date string such as "2026-10-05") to enable
time-based warnings; ``None`` skips time-based checks entirely.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from urllib.parse import urlsplit

PURPOSES: tuple[str, ...] = (
    "download",
    "index",
    "train",
    "distill",
    "redistribute",
    "external_teacher",
)
RIGHTS_VALUES: tuple[str, ...] = ("yes", "no", "unknown")
STATUSES: tuple[str, ...] = (
    "discovered",
    "rights_review",
    "approved",
    "ingested",
    "validated",
    "quarantine",
    "rejected",
    "expired",
)

# Statuses from which gate() may allow a purpose.
_USABLE_STATUSES: tuple[str, ...] = ("approved", "ingested", "validated")
# Statuses where rights are still under review; all-"unknown" is expected
# there (and warned about) instead of being an error.
_REVIEW_PENDING_STATUSES: tuple[str, ...] = ("discovered", "rights_review")
# Entering the pipeline means obtaining a copy and building retrieval
# structures; downstream purposes stay gated separately at their own step.
_INGESTION_RIGHTS: tuple[str, ...] = ("download", "index")

_SOURCE_ID_PATTERN = re.compile(r"[a-z0-9][a-z0-9._-]*")
_LOCALHOST_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


@dataclass(frozen=True)
class Issue:
    """One policy finding; ``message`` is Chinese and human readable."""

    severity: str  # "error" or "warning"
    code: str  # short stable machine code
    field: str
    message: str


def _error(code: str, field: str, message: str) -> Issue:
    return Issue("error", code, field, message)


def _warning(code: str, field: str, message: str) -> Issue:
    return Issue("warning", code, field, message)


def _nonempty_str(value: object) -> bool:
    """True only for strings with non-whitespace content."""
    return isinstance(value, str) and value.strip() != ""


def _url_host(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


def _check_rights(record: dict, issues: list[Issue]) -> bool:
    """Validate the ``rights`` mapping; return True when all values are "unknown"."""
    rights = record.get("rights")
    if not isinstance(rights, dict):
        issues.append(_error(
            "missing_rights", "rights",
            "缺少 rights 字段，或它不是对象；权限必须逐用途登记为 yes/no/unknown。",
        ))
        return False
    present_and_unknown = True
    for purpose in PURPOSES:
        if purpose not in rights:
            issues.append(_error(
                "missing_rights", f"rights.{purpose}",
                f"rights 缺少用途 {purpose} 的取值；缺失一律不视为 yes。",
            ))
            present_and_unknown = False
        elif rights[purpose] not in RIGHTS_VALUES:
            issues.append(_error(
                "invalid_rights_value", f"rights.{purpose}",
                f"rights.{purpose} 的取值必须是 yes、no 或 unknown。",
            ))
            present_and_unknown = False
        elif rights[purpose] != "unknown":
            present_and_unknown = False
    return present_and_unknown


def validate_record(record: dict, *, as_of: str | None = None) -> list[Issue]:
    """Validate one source record and return every finding.

    Findings come back in a stable order; warnings never make a record
    invalid. ``as_of`` is an ISO date string supplied by the caller; when it
    is None, time-based warnings are skipped and the clock is never read.
    """
    issues: list[Issue] = []
    if not isinstance(record, dict):
        return [_error("invalid_record", "record", "来源记录必须是 JSON 对象。")]

    source_id = record.get("source_id")
    if not isinstance(source_id, str) or source_id == "":
        issues.append(_error(
            "missing_source_id", "source_id",
            "缺少 source_id，或该字段不是非空字符串。",
        ))
    elif not _SOURCE_ID_PATTERN.fullmatch(source_id):
        issues.append(_error(
            "invalid_source_id", "source_id",
            "source_id 必须以小写字母或数字开头，且只能包含小写字母、数字、点、下划线和连字符。",
        ))

    status = record.get("status")
    if status not in STATUSES:
        issues.append(_error(
            "invalid_status", "status",
            f"status 取值 {status!r} 不在允许的状态列表中。",
        ))

    all_unknown = _check_rights(record, issues)

    url = record.get("canonical_url")
    if url is not None:
        if isinstance(url, str) and url.startswith("https://"):
            pass
        elif isinstance(url, str) and url.startswith("http://"):
            if _url_host(url) not in _LOCALHOST_HOSTS:
                issues.append(_warning(
                    "insecure_url", "canonical_url",
                    "canonical_url 使用明文 http；只有本机地址允许豁免，请改用 https。",
                ))
        else:
            issues.append(_error(
                "invalid_url", "canonical_url",
                "canonical_url 一旦填写就必须以 https:// 开头。",
            ))

    if status in _USABLE_STATUSES:
        if not _nonempty_str(record.get("reviewer")):
            issues.append(_error(
                "missing_review_evidence", "reviewer",
                "状态已进入 approved/ingested/validated，但缺少审核人 reviewer。",
            ))
        if not _nonempty_str(record.get("reviewed_at")):
            issues.append(_error(
                "missing_review_evidence", "reviewed_at",
                "状态已进入 approved/ingested/validated，但缺少审核时间 reviewed_at。",
            ))

    if isinstance(record.get("rights"), dict) and any(
        record["rights"].get(purpose) == "yes" for purpose in PURPOSES
    ):
        if not _nonempty_str(record.get("permission_evidence_ref")):
            issues.append(_error(
                "rights_claimed_without_evidence", "permission_evidence_ref",
                "存在权限为 yes 的用途，但缺少 permission_evidence_ref 授权证据；不得声称未留证的权利。",
            ))

    # contains_personal_data must be declared explicitly. An absent, null or
    # non-boolean value used to be treated as "no personal data", which let a
    # hand-written or ETL-generated record skip the retention interlock
    # entirely. The field is mandatory, and anything that is not a clean
    # boolean fails closed.
    flag = record.get("contains_personal_data")
    if isinstance(flag, bool):
        personal_data = flag
    else:
        personal_data = True
        issues.append(_error(
            "missing_personal_data_flag", "contains_personal_data",
            "contains_personal_data 必须显式填写为布尔值 true/false；缺失或非布尔一律拒绝放行，"
            "不得默认为不含个人信息。",
        ))

    if personal_data and not _nonempty_str(record.get("retention_rule")):
        issues.append(_error(
            "personal_data_without_retention", "retention_rule",
            "contains_personal_data 为真，但缺少非空 retention_rule 保留期限规则。",
        ))

    if status in ("rejected", "expired") and not _nonempty_str(
        record.get("rejection_reason")
    ):
        issues.append(_error(
            "missing_reason", "rejection_reason",
            "状态为 rejected 或 expired 时必须填写 rejection_reason，禁止无理由拒绝或过期。",
        ))

    if status in _USABLE_STATUSES and _nonempty_str(record.get("rejection_reason")):
        issues.append(_warning(
            "stale_rejection_reason", "rejection_reason",
            "状态已是 approved/ingested/validated，但仍保留 rejection_reason；"
            "曾被拒绝或过期的来源重新启用必须重新审核，不得只改动 status 字段复活记录。",
        ))

    if all_unknown and status in _USABLE_STATUSES:
        issues.append(_error(
            "approved_without_rights", "rights",
            "状态已进入 approved/ingested/validated，但全部用途权限均为 unknown；unknown 不是授权。",
        ))

    if all_unknown and status in _REVIEW_PENDING_STATUSES:
        issues.append(_warning(
            "rights_all_unknown", "rights",
            "全部用途权限均为 unknown，材料应保持隔离等待权利复核。",
        ))

    review_due_at = record.get("review_due_at")
    if (
        as_of is not None
        and isinstance(review_due_at, str)
        and review_due_at != ""
        and review_due_at < as_of
    ):
        issues.append(_warning(
            "review_overdue", "review_due_at",
            f"review_due_at（{review_due_at}）早于 as_of（{as_of}），审核已到期，需要重新复核。",
        ))

    return issues


def validate_ledger(payload: dict, *, as_of: str | None = None) -> list[Issue]:
    """Validate a whole ledger: structure, per-record rules, uniqueness.

    Structurally invalid payloads yield exactly one ``invalid_payload``
    error and no per-record findings. Per-record issue fields are prefixed
    with their position (``records[0].reviewer``) so they stay locatable.
    """
    if not isinstance(payload, dict):
        return [_error("invalid_payload", "payload", "台账 payload 必须是 JSON 对象。")]
    if not _nonempty_str(payload.get("schema_version")):
        return [_error(
            "invalid_payload", "schema_version",
            "台账必须提供非空的 schema_version 字段。",
        )]
    records = payload.get("records")
    if not isinstance(records, list):
        return [_error(
            "invalid_payload", "records",
            "台账必须提供 records 列表字段。",
        )]

    issues: list[Issue] = []
    first_seen: dict[str, int] = {}
    for index, entry in enumerate(records):
        prefix = f"records[{index}]"
        if not isinstance(entry, dict):
            issues.append(_error(
                "invalid_record", prefix, f"{prefix} 不是 JSON 对象。",
            ))
            continue
        issues.extend(
            replace(issue, field=f"{prefix}.{issue.field}")
            for issue in validate_record(entry, as_of=as_of)
        )
        source_id = entry.get("source_id")
        if isinstance(source_id, str) and source_id != "":
            if source_id in first_seen:
                issues.append(_error(
                    "duplicate_source_id", f"{prefix}.source_id",
                    f"source_id {source_id} 在台账中重复，首次出现在 records[{first_seen[source_id]}]。",
                ))
            else:
                first_seen[source_id] = index
    return issues


def gate(record: dict, purpose: str) -> Issue | None:
    """Decide whether ``record`` may be used for ``purpose`` right now.

    Returns None when allowed, otherwise the refusing Issue. Raises
    ValueError for a purpose outside PURPOSES. Validation errors refuse the
    record first, so a missing personal-data flag, personal data without a
    retention rule, an unreviewed status and unknown rights all surface as
    validation refusals before the purpose is even considered. Warnings alone
    never block a request.
    """
    if purpose not in PURPOSES:
        raise ValueError(f"Unknown purpose {purpose!r}; expected one of {PURPOSES}")
    blocking = [issue for issue in validate_record(record) if issue.severity == "error"]
    if blocking:
        return blocking[0]
    status = record.get("status")
    if status not in _USABLE_STATUSES:
        return _error(
            "status_not_approved", "status",
            f"状态 {status!r} 不属于 approved/ingested/validated，拒绝用于用途 {purpose}。",
        )
    rights = record.get("rights")
    if not isinstance(rights, dict) or rights.get(purpose) != "yes":
        return _error(
            "rights_not_yes", f"rights.{purpose}",
            f"用途 {purpose} 的权限不是明确的 yes；unknown、no 或缺失均不放行。",
        )
    # The personal-data interlock lives in validate_record, not here: a record
    # with contains_personal_data true and an empty retention_rule already
    # carries the personal_data_without_retention error and was refused above.
    # Keeping a second copy of that rule here would be unreachable code that
    # only makes the policy look like it has two enforcement points.
    return None


def required_rights_for_ingestion() -> tuple[str, ...]:
    """Purposes that must all be "yes" before a document enters the pipeline.

    Entering the pipeline means obtaining a copy (``download``) and building
    retrieval structures including vectorisation (``index``). Downstream
    purposes such as train, distill, redistribute and external_teacher are
    gated separately when that step actually runs.
    """
    return _INGESTION_RIGHTS


def summarize_ledger(payload: dict) -> dict:
    """Summarize a ledger without judging it.

    Returns counts by status (including an ``invalid`` bucket for records
    with an unknown status or a non-object entry), counts by rights value
    per purpose (with a ``missing`` bucket so an absent right is never
    silently counted as "yes"; non-object entries are not counted here),
    and the source_ids currently in quarantine. Malformed payloads are
    tolerated and summarized as far as possible.
    """
    records = payload.get("records") if isinstance(payload, dict) else None
    if not isinstance(records, list):
        records = []
    counts_by_status: dict[str, int] = {status: 0 for status in STATUSES}
    counts_by_status["invalid"] = 0
    rights_by_purpose: dict[str, dict[str, int]] = {
        purpose: {value: 0 for value in RIGHTS_VALUES} for purpose in PURPOSES
    }
    for purpose in PURPOSES:
        rights_by_purpose[purpose]["missing"] = 0
    quarantined: list[str] = []
    for entry in records:
        if not isinstance(entry, dict):
            counts_by_status["invalid"] += 1
            continue
        status = entry.get("status")
        if status in counts_by_status:
            counts_by_status[status] += 1
        else:
            counts_by_status["invalid"] += 1
        rights = entry.get("rights")
        for purpose in PURPOSES:
            value = rights.get(purpose) if isinstance(rights, dict) else None
            if value in RIGHTS_VALUES:
                rights_by_purpose[purpose][value] += 1
            else:
                rights_by_purpose[purpose]["missing"] += 1
        if status == "quarantine" and _nonempty_str(entry.get("source_id")):
            quarantined.append(entry["source_id"])
    return {
        "total_records": len(records),
        "counts_by_status": counts_by_status,
        "rights_by_purpose": rights_by_purpose,
        "quarantined_source_ids": quarantined,
    }
