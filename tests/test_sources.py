"""Tests for raed_agritrust.sources: the source ledger data-rights policy."""

from __future__ import annotations

import unittest

from raed_agritrust.sources import (
    PURPOSES,
    RIGHTS_VALUES,
    STATUSES,
    Issue,
    gate,
    required_rights_for_ingestion,
    summarize_ledger,
    validate_ledger,
    validate_record,
)


def _rights(**overrides: str) -> dict[str, str]:
    values = {purpose: "no" for purpose in PURPOSES}
    values.update(overrides)
    return values


def _all_unknown() -> dict[str, str]:
    return _rights(**dict.fromkeys(PURPOSES, "unknown"))


def _valid_record(**overrides) -> dict:
    record = {
        "source_id": "example-agri-doc-001",
        "status": "approved",
        "rights": _rights(download="yes", index="yes"),
        "canonical_url": "https://www.moa.gov.cn/",
        "reviewer": "reviewer-a",
        "reviewed_at": "2026-10-01",
        "permission_evidence_ref": "evidence/permission-001.md",
        "contains_personal_data": False,
        "retention_rule": None,
        "rejection_reason": None,
    }
    record.update(overrides)
    return record


def _codes(issues: list[Issue]) -> list[str]:
    return [issue.code for issue in issues]


def _errors(issues: list[Issue]) -> list[Issue]:
    return [issue for issue in issues if issue.severity == "error"]


def _warnings(issues: list[Issue]) -> list[Issue]:
    return [issue for issue in issues if issue.severity == "warning"]


class PersonalDataFlagTests(unittest.TestCase):
    """contains_personal_data is mandatory and must be a real boolean.

    An absent or non-boolean flag used to be read as "no personal data", which
    let a hand-written or ETL-generated record skip the retention interlock
    entirely while still validating cleanly.
    """

    def test_absent_flag_is_an_error_and_blocks_every_purpose(self):
        record = _valid_record()
        del record["contains_personal_data"]
        codes = _codes(validate_record(record))
        self.assertIn("missing_personal_data_flag", codes)
        self.assertIn("personal_data_without_retention", codes)
        refusal = gate(record, "train")
        self.assertIsNotNone(refusal)
        self.assertEqual(refusal.code, "missing_personal_data_flag")

    def test_null_zero_and_string_flags_fail_closed(self):
        for bad in (None, 0, [], "", "false", "no", "0"):
            with self.subTest(value=bad):
                codes = _codes(validate_record(_valid_record(contains_personal_data=bad)))
                self.assertIn("missing_personal_data_flag", codes)
                self.assertIsNotNone(gate(_valid_record(contains_personal_data=bad), "train"))

    def test_declared_personal_data_without_retention_is_still_refused(self):
        record = _valid_record(contains_personal_data=True, retention_rule=None)
        codes = _codes(validate_record(record))
        self.assertIn("personal_data_without_retention", codes)
        self.assertIsNotNone(gate(record, "download"))

    def test_declared_personal_data_with_retention_passes_validation(self):
        record = _valid_record(
            contains_personal_data=True, retention_rule="自采集之日起12个月，到期删除"
        )
        self.assertEqual(_errors(validate_record(record)), [])


class RevivalTests(unittest.TestCase):
    """A rejected or expired source must not come back to life silently."""

    def _rejected(self) -> dict:
        return _valid_record(
            status="rejected",
            rights=_rights(),
            permission_evidence_ref=None,
            rejection_reason="许可未覆盖训练用途",
        )

    def test_rejected_record_is_refused_by_the_gate(self):
        refusal = gate(self._rejected(), "train")
        self.assertIsNotNone(refusal)
        self.assertEqual(refusal.code, "status_not_approved")

    def test_changing_only_the_status_raises_a_stale_reason_warning(self):
        revived = self._rejected()
        revived["status"] = "approved"
        revived["reviewer"] = "reviewer-b"
        revived["reviewed_at"] = "2026-10-06"
        revived["permission_evidence_ref"] = "evidence/permission-002.md"
        revived["rights"] = _rights(train="yes")
        issues = validate_record(revived)
        self.assertEqual(_errors(issues), [])
        self.assertIn("stale_rejection_reason", _codes(issues))

    def test_clearing_the_reason_removes_the_warning(self):
        revived = self._rejected()
        revived.update(status="approved", reviewer="reviewer-b",
                       reviewed_at="2026-10-06", rejection_reason=None)
        self.assertEqual(validate_record(revived), [])


class SourcePolicyTests(unittest.TestCase):
    def test_module_constants_are_exact(self):
        self.assertEqual(
            PURPOSES,
            ("download", "index", "train", "distill", "redistribute", "external_teacher"),
        )
        self.assertEqual(RIGHTS_VALUES, ("yes", "no", "unknown"))
        self.assertEqual(
            STATUSES,
            (
                "discovered",
                "rights_review",
                "approved",
                "ingested",
                "validated",
                "quarantine",
                "rejected",
                "expired",
            ),
        )
        self.assertEqual(required_rights_for_ingestion(), ("download", "index"))

    def test_happy_path_record_ledger_and_gate(self):
        record = _valid_record()
        self.assertEqual(validate_record(record), [])
        self.assertEqual(validate_ledger({"schema_version": "1.0", "records": [record]}), [])
        self.assertIsNone(gate(record, "download"))
        self.assertIsNone(gate(record, "index"))

    def test_unknown_right_is_never_treated_as_yes(self):
        record = _valid_record(rights=_rights(download="yes", train="unknown"))
        self.assertEqual(_errors(validate_record(record)), [])
        refusal = gate(record, "train")
        self.assertIsNotNone(refusal)
        self.assertEqual(refusal.code, "rights_not_yes")
        self.assertEqual(refusal.field, "rights.train")
        self.assertIsNone(gate(record, "download"))

    def test_missing_single_purpose_is_an_error_and_blocks_gate(self):
        rights = _rights(download="yes", index="yes")
        del rights["distill"]
        record = _valid_record(rights=rights)
        issues = validate_record(record)
        self.assertIn("missing_rights", _codes(issues))
        self.assertIn("rights.distill", [issue.field for issue in issues])
        refusal = gate(record, "distill")
        self.assertEqual(refusal.code, "missing_rights")

    def test_missing_rights_object_is_an_error(self):
        record = _valid_record()
        del record["rights"]
        issues = validate_record(record)
        self.assertIn("missing_rights", _codes(issues))
        self.assertIn("rights", [issue.field for issue in issues])

    def test_invalid_rights_value_is_case_sensitive(self):
        record = _valid_record(rights=_rights(download="yes", index="yes", train="YES"))
        matches = [
            issue for issue in validate_record(record)
            if issue.code == "invalid_rights_value"
        ]
        self.assertEqual([issue.field for issue in matches], ["rights.train"])

    def test_source_id_rules(self):
        record = _valid_record()
        del record["source_id"]
        self.assertIn("missing_source_id", _codes(validate_record(record)))
        self.assertIn("missing_source_id", _codes(validate_record(_valid_record(source_id=""))))
        for bad in ("Example_001", "文档-001", "-leading", "has space", "a/b"):
            self.assertIn(
                "invalid_source_id", _codes(validate_record(_valid_record(source_id=bad)))
            )
        self.assertEqual(validate_record(_valid_record(source_id="a.b-c_d9")), [])

    def test_duplicate_source_id_in_ledger(self):
        payload = {"schema_version": "1.0", "records": [_valid_record(), _valid_record()]}
        issues = validate_ledger(payload)
        duplicates = [issue for issue in issues if issue.code == "duplicate_source_id"]
        self.assertEqual(len(duplicates), 1)
        self.assertIn("example-agri-doc-001", duplicates[0].message)
        self.assertEqual(duplicates[0].field, "records[1].source_id")
        self.assertEqual(duplicates[0].severity, "error")

    def test_invalid_status_value(self):
        record = _valid_record(status="candidate_not_ingested")
        issues = validate_record(record)
        self.assertIn("invalid_status", _codes(issues))
        # A non-status value must not trip the usable-status rules.
        self.assertNotIn("missing_review_evidence", _codes(issues))

    def test_review_evidence_required_once_usable(self):
        for status in ("approved", "ingested", "validated"):
            record = _valid_record(status=status)
            del record["reviewer"]
            self.assertIn("missing_review_evidence", _codes(validate_record(record)))
        record = _valid_record()
        del record["reviewed_at"]
        issues = validate_record(record)
        self.assertEqual(
            [issue.field for issue in issues if issue.code == "missing_review_evidence"],
            ["reviewed_at"],
        )
        record = _valid_record(reviewer=123)
        self.assertIn("missing_review_evidence", _codes(validate_record(record)))
        record = _valid_record(reviewer="   ")
        self.assertIn("missing_review_evidence", _codes(validate_record(record)))
        pending = _valid_record(status="discovered")
        del pending["reviewer"]
        del pending["reviewed_at"]
        self.assertEqual(_errors(validate_record(pending)), [])

    def test_rights_claimed_without_evidence(self):
        record = _valid_record()
        del record["permission_evidence_ref"]
        issues = validate_record(record)
        self.assertIn("rights_claimed_without_evidence", _codes(issues))
        refusal = gate(record, "download")
        self.assertEqual(refusal.code, "rights_claimed_without_evidence")
        blank = _valid_record(permission_evidence_ref="   ")
        self.assertIn("rights_claimed_without_evidence", _codes(validate_record(blank)))
        # No purpose claims "yes", so no evidence is required.
        unclaimed = _valid_record(rights=_rights(), permission_evidence_ref=None)
        self.assertEqual(validate_record(unclaimed), [])

    def test_personal_data_requires_retention_rule(self):
        flagged = _valid_record(
            contains_personal_data=True,
            rights=_rights(download="yes", index="yes", train="yes"),
        )
        issues = validate_record(flagged)
        self.assertIn("personal_data_without_retention", _codes(issues))
        refusal = gate(flagged, "train")
        self.assertIsNotNone(refusal)
        self.assertEqual(refusal.code, "personal_data_without_retention")
        allowed = _valid_record(
            contains_personal_data=True,
            retention_rule="项目结束后保留3年，仅限受控环境",
            rights=_rights(download="yes", index="yes", train="yes"),
        )
        self.assertEqual(validate_record(allowed), [])
        self.assertIsNone(gate(allowed, "train"))
        teacher = _valid_record(
            contains_personal_data=True,
            retention_rule="脱敏后外发，原始数据本地保留1年",
            rights=_rights(download="yes", index="yes", external_teacher="yes"),
        )
        self.assertEqual(validate_record(teacher), [])
        self.assertIsNone(gate(teacher, "external_teacher"))

    def test_personal_data_flag_is_fail_closed(self):
        record = _valid_record(
            contains_personal_data="true",
            rights=_rights(download="yes", index="yes"),
        )
        self.assertIn(
            "personal_data_without_retention", _codes(validate_record(record))
        )

    def test_rejected_and_expired_need_reason_and_stay_unusable(self):
        for status in ("rejected", "expired"):
            record = _valid_record(status=status)
            self.assertIn("missing_reason", _codes(validate_record(record)))
        reasons = {
            "rejected": "授权未覆盖训练用途，权利人已撤回",
            "expired": "授权期限已过，需重新取得书面许可",
        }
        for status, reason in reasons.items():
            record = _valid_record(
                status=status,
                rejection_reason=reason,
                rights=_rights(download="yes", index="yes"),
            )
            self.assertEqual(_errors(validate_record(record)), [])
            refusal = gate(record, "download")
            self.assertEqual(refusal.code, "status_not_approved")

    def test_approved_record_with_all_unknown_rights_is_an_error(self):
        record = _valid_record(rights=_all_unknown(), permission_evidence_ref=None)
        issues = validate_record(record)
        self.assertEqual(len(_errors(issues)), 1)
        self.assertEqual(_errors(issues)[0].code, "approved_without_rights")

    def test_pending_review_with_all_unknown_rights_is_warning_only(self):
        for status in ("discovered", "rights_review"):
            record = _valid_record(
                status=status, rights=_all_unknown(), permission_evidence_ref=None
            )
            issues = validate_record(record)
            self.assertEqual(_errors(issues), [])
            self.assertEqual(
                [issue.code for issue in _warnings(issues)], ["rights_all_unknown"]
            )
            refusal = gate(record, "download")
            self.assertEqual(refusal.code, "status_not_approved")

    def test_url_rules(self):
        self.assertEqual(validate_record(_valid_record(canonical_url=None)), [])
        self.assertEqual(validate_record(_valid_record(canonical_url="http://localhost/doc")), [])
        self.assertEqual(
            validate_record(_valid_record(canonical_url="http://127.0.0.1:8000/doc")), []
        )
        issues = validate_record(_valid_record(canonical_url="http://www.agri.cn/doc"))
        self.assertEqual(_errors(issues), [])
        self.assertEqual([issue.code for issue in _warnings(issues)], ["insecure_url"])
        for bad in ("ftp://www.agri.cn/doc", "www.agri.cn/doc", ""):
            issues = validate_record(_valid_record(canonical_url=bad))
            self.assertIn("invalid_url", _codes(issues))

    def test_review_due_at_warning_uses_provided_as_of_only(self):
        record = _valid_record(review_due_at="2026-10-04")
        self.assertEqual(validate_record(record), [])
        issues = validate_record(record, as_of="2026-10-05")
        self.assertEqual(_errors(issues), [])
        self.assertEqual([issue.code for issue in _warnings(issues)], ["review_overdue"])
        self.assertEqual(validate_record(record, as_of="2026-10-04"), [])
        self.assertEqual(validate_record(record, as_of="2026-10-03"), [])
        future = _valid_record(review_due_at="2027-01-01")
        self.assertEqual(validate_record(future, as_of="2026-10-05"), [])

    def test_ledger_structure_rules(self):
        self.assertEqual([issue.code for issue in validate_ledger({})], ["invalid_payload"])
        self.assertEqual([issue.code for issue in validate_ledger("not a dict")], ["invalid_payload"])
        self.assertEqual(
            [issue.code for issue in validate_ledger({"schema_version": "1.0"})],
            ["invalid_payload"],
        )
        self.assertEqual(
            [issue.code for issue in validate_ledger({"schema_version": "1.0", "records": "nope"})],
            ["invalid_payload"],
        )
        self.assertEqual(validate_ledger({"schema_version": "1.0", "records": []}), [])

    def test_ledger_prefixes_record_issues_and_flags_non_dict_entries(self):
        record = _valid_record()
        del record["reviewer"]
        payload = {"schema_version": "1.0", "records": [record, "not-a-dict"]}
        issues = validate_ledger(payload)
        codes = _codes(issues)
        self.assertIn("missing_review_evidence", codes)
        self.assertIn("invalid_record", codes)
        self.assertTrue(all(issue.field.startswith("records[") for issue in issues))
        review = [issue for issue in issues if issue.code == "missing_review_evidence"][0]
        self.assertEqual(review.field, "records[0].reviewer")

    def test_ledger_passes_as_of_through_to_records(self):
        record = _valid_record(review_due_at="2026-10-04")
        payload = {"schema_version": "1.0", "records": [record]}
        issues = validate_ledger(payload, as_of="2026-10-05")
        self.assertEqual([issue.code for issue in issues], ["review_overdue"])
        self.assertEqual(issues[0].field, "records[0].review_due_at")

    def test_gate_rejects_unknown_purpose(self):
        for purpose in ("publish", "", "rag", "training"):
            with self.assertRaises(ValueError):
                gate(_valid_record(), purpose)

    def test_gate_refuses_unapproved_status(self):
        for status in ("discovered", "rights_review", "quarantine"):
            record = _valid_record(status=status)
            refusal = gate(record, "download")
            self.assertEqual(refusal.severity, "error")
            self.assertEqual(refusal.code, "status_not_approved")

    def test_gate_refuses_rights_not_yes(self):
        record = _valid_record(rights=_rights(download="yes", index="yes", redistribute="no"))
        refusal = gate(record, "redistribute")
        self.assertEqual(refusal.code, "rights_not_yes")
        self.assertEqual(refusal.field, "rights.redistribute")

    def test_gate_validates_record_before_status_check(self):
        record = _valid_record(status="discovered", source_id="BAD ID")
        refusal = gate(record, "download")
        self.assertEqual(refusal.code, "invalid_source_id")

    def test_gate_ignores_warnings(self):
        record = _valid_record(canonical_url="http://www.agri.cn/doc")
        self.assertIsNone(gate(record, "download"))

    def test_validate_record_rejects_non_dict(self):
        issues = validate_record("nope")  # type: ignore[arg-type]
        self.assertEqual([issue.code for issue in issues], ["invalid_record"])
        refusal = gate("nope", "download")  # type: ignore[arg-type]
        self.assertEqual(refusal.code, "invalid_record")

    def test_summarize_ledger_counts(self):
        payload = {
            "schema_version": "1.0",
            "records": [
                _valid_record(),
                {
                    "source_id": "ledger-quarantine-001",
                    "status": "quarantine",
                    "rights": _all_unknown(),
                },
                {
                    "source_id": "ledger-rejected-001",
                    "status": "rejected",
                    "rejection_reason": "许可未覆盖训练用途",
                    "rights": _rights(train="unknown"),
                },
                {"source_id": "ledger-discovered-001", "status": "discovered"},
                "not-a-dict",
            ],
        }
        summary = summarize_ledger(payload)
        self.assertEqual(summary["total_records"], 5)
        self.assertEqual(
            summary["counts_by_status"],
            {
                "discovered": 1,
                "rights_review": 0,
                "approved": 1,
                "ingested": 0,
                "validated": 0,
                "quarantine": 1,
                "rejected": 1,
                "expired": 0,
                "invalid": 1,
            },
        )
        self.assertEqual(
            summary["rights_by_purpose"]["download"],
            {"yes": 1, "no": 1, "unknown": 1, "missing": 1},
        )
        self.assertEqual(
            summary["rights_by_purpose"]["train"],
            {"yes": 0, "no": 1, "unknown": 2, "missing": 1},
        )
        self.assertEqual(summary["quarantined_source_ids"], ["ledger-quarantine-001"])

    def test_summarize_ledger_tolerates_malformed_payload(self):
        empty = summarize_ledger({})
        self.assertEqual(empty["total_records"], 0)
        self.assertEqual(empty["quarantined_source_ids"], [])
        self.assertEqual(sum(empty["counts_by_status"].values()), 0)
        self.assertEqual(summarize_ledger(None)["total_records"], 0)  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
