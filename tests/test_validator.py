from __future__ import annotations

import copy
import tempfile
import unittest
from datetime import date
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "skills" / "fa-bug-fix" / "scripts"))
import helpers  # noqa: E402
from validate_analysis import Validation  # noqa: E402


class ValidatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp.name)
        self.analysis = helpers.valid_analysis(self.repo)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def validate(self, analysis: dict | None = None, draft: bool = False) -> dict:
        return Validation(
            analysis if analysis is not None else self.analysis,
            self.repo,
            draft=draft,
            today=date(2026, 1, 16),
        ).run()

    def error_codes(self, result: dict) -> set:
        return {item["code"] for item in result["errors"]}

    def warning_codes(self, result: dict) -> set:
        return {item["code"] for item in result["warnings"]}

    def test_valid_analysis_passes_strict_gate(self) -> None:
        result = self.validate()
        self.assertTrue(result["valid"], result)
        self.assertEqual(result["summary"]["action_priority"], {"H": 1, "M": 0, "L": 0})

    def test_medium_risk_acceptance_is_valid_and_expiry_is_checked(self) -> None:
        helpers.add_medium_acceptance_row(self.analysis)
        result = self.validate()
        self.assertTrue(result["valid"], result)
        self.assertEqual(result["summary"]["action_priority"], {"H": 1, "M": 1, "L": 0})

        self.analysis["rows"][1]["risk_acceptance"]["expires_at"] = "2025-12-31"
        result = self.validate()
        self.assertIn("ACCEPTANCE_EXPIRED", self.error_codes(result))

    def test_medium_without_action_or_acceptance_is_a_gate(self) -> None:
        helpers.add_medium_acceptance_row(self.analysis)
        self.analysis["rows"][1]["risk_acceptance"] = None
        strict = self.validate()
        self.assertIn("MEDIUM_NEEDS_ACTION_OR_ACCEPTANCE", self.error_codes(strict))
        draft = self.validate(draft=True)
        self.assertTrue(draft["valid"], draft)
        self.assertIn("MEDIUM_NEEDS_ACTION_OR_ACCEPTANCE", self.warning_codes(draft))

    def test_high_without_action_fails_strict_and_warns_in_draft(self) -> None:
        self.analysis["rows"][0]["actions"] = []
        strict = self.validate()
        self.assertIn("HIGH_NEEDS_ACTION", self.error_codes(strict))
        draft = self.validate(draft=True)
        self.assertTrue(draft["valid"], draft)
        self.assertIn("HIGH_NEEDS_ACTION", self.warning_codes(draft))

    def test_high_without_verified_fault_evidence_fails(self) -> None:
        self.analysis["rows"][0]["controls"][0]["evidence"]["status"] = "declared"
        self.analysis["rows"][0]["controls"][0]["evidence"]["method"] = "manual_review"
        strict = self.validate()
        self.assertIn("HIGH_NEEDS_FAULT_EVIDENCE", self.error_codes(strict))
        draft = self.validate(draft=True)
        self.assertTrue(draft["valid"], draft)
        self.assertIn("HIGH_NEEDS_FAULT_EVIDENCE", self.warning_codes(draft))

    def test_high_fault_evidence_must_map_to_an_existing_named_check(self) -> None:
        row = self.analysis["rows"][0]
        row["checks"] = [check for check in row["checks"] if check["status"] == "planned"]
        strict = self.validate()
        self.assertIn("HIGH_FAULT_EVIDENCE_UNMAPPED", self.error_codes(strict))
        draft = self.validate(draft=True)
        self.assertTrue(draft["valid"], draft)
        self.assertIn("HIGH_FAULT_EVIDENCE_UNMAPPED", self.warning_codes(draft))

    def test_pre_harm_detection_needs_a_real_control(self) -> None:
        self.analysis["rows"][0]["controls"] = []
        result = self.validate(draft=True)
        self.assertIn("DETECTION_CONTROL_MISSING", self.error_codes(result))

    def test_late_discovery_can_be_rated_without_a_pre_harm_control(self) -> None:
        self.analysis["rows"][0]["controls"] = []
        self.analysis["rows"][0]["detection"] = 9
        self.analysis["rows"][0]["initial_ratings"]["detection"] = 9
        result = self.validate(draft=True)
        self.assertNotIn("DETECTION_CONTROL_MISSING", self.error_codes(result))
        self.assertIn("HIGH_NEEDS_FAULT_EVIDENCE", self.warning_codes(result))

    def test_code_refs_must_resolve_the_excerpt_and_symbol(self) -> None:
        self.analysis["rows"][0]["code_refs"][0]["excerpt"] = "not present in the file"
        result = self.validate()
        self.assertIn("CODE_REF", self.error_codes(result))

        self.analysis = helpers.valid_analysis(self.repo)
        self.analysis["rows"][0]["code_refs"][0]["symbol"] = "NoSuchService"
        result = self.validate()
        self.assertIn("CODE_REF", self.error_codes(result))

    def test_control_refs_must_resolve_the_named_test_or_alert(self) -> None:
        self.analysis["rows"][0]["controls"][0]["ref"]["symbol"] = "not_a_real_test"
        result = self.validate()
        self.assertIn("CONTROL_REF", self.error_codes(result))

    def test_stale_row_when_cited_code_changes(self) -> None:
        path = self.repo / "app" / "refund.py"
        path.write_text(path.read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8")
        result = self.validate()
        self.assertIn("STALE_CODE_CHANGED", self.error_codes(result))

    def test_unrecorded_citation_is_not_a_completed_review(self) -> None:
        self.analysis["review"]["reviewed_blobs"].pop("tests/test_refund.py")
        result = self.validate()
        self.assertIn("STALE_UNRECORDED", self.error_codes(result))

    def test_assumed_occurrence_requires_named_human_confirmation(self) -> None:
        evidence = self.analysis["rows"][0]["occurrence_evidence"]
        evidence["status"] = "assumed"
        evidence["human_confirmed"] = False
        evidence["confirmed_by"] = None
        strict = self.validate()
        self.assertIn("OCCURRENCE_ASSUMPTION_UNCONFIRMED", self.error_codes(strict))
        draft = self.validate(draft=True)
        self.assertTrue(draft["valid"], draft)
        self.assertIn("OCCURRENCE_ASSUMPTION_UNCONFIRMED", self.warning_codes(draft))

    def test_silent_wrong_must_not_be_below_its_visible_equivalent(self) -> None:
        self.analysis["rows"][0]["severity"] = 9
        self.analysis["rows"][0]["severity_evidence"][
            "equivalent_visible_failure_severity"
        ] = 10
        result = self.validate()
        self.assertIn("SILENT_WRONG_TOO_LOW", self.error_codes(result))

    def test_silent_wrong_floor_is_enforced(self) -> None:
        row = self.analysis["rows"][0]
        row["severity"] = 7
        row["severity_evidence"]["equivalent_visible_failure_severity"] = 6
        result = self.validate(draft=True)
        self.assertIn("SILENT_WRONG_FLOOR", self.error_codes(result))

    def test_rerating_requires_closure_evidence(self) -> None:
        self.analysis["rows"][0]["occurrence"] = 6
        result = self.validate()
        self.assertIn("RERATING_WITHOUT_EVIDENCE", self.error_codes(result))

    def test_rerating_with_valid_closure_evidence_is_allowed(self) -> None:
        row = self.analysis["rows"][0]
        row["checks"] = [row["checks"][0]]
        row["initial_ratings"]["severity"] = 8
        action = row["actions"][0]
        action["check_ids"] = ["CHK-001"]
        action["status"] = "closed"
        action["closure_evidence"] = {
            "check_id": "CHK-001",
            "run": "python -m unittest tests.test_refund",
            "failed_before_fix": True,
            "passed_after_fix": True,
            "recorded_at": "2026-01-15T00:00:00Z",
        }
        row["rating_change_evidence"] = {
            "action_id": "ACT-001",
            "check_id": "CHK-001",
            "run": "python -m unittest tests.test_refund",
            "failed_before_fix": True,
            "passed_after_fix": True,
            "recorded_at": "2026-01-15T00:00:00Z",
        }
        result = self.validate()
        self.assertTrue(result["valid"], result)

    def test_closed_action_without_evidence_is_rejected_by_schema(self) -> None:
        action = self.analysis["rows"][0]["actions"][0]
        action["status"] = "closed"
        action["closure_evidence"] = None
        result = self.validate()
        self.assertIn("SCHEMA", self.error_codes(result))

    def test_threat_model_reference_must_resolve(self) -> None:
        self.analysis["rows"][0]["threat_refs"] = ["TM-999"]
        result = self.validate()
        self.assertIn("THREAT_REF_NOT_LISTED", self.error_codes(result))
        self.assertIn("THREAT_REF_MISSING", self.error_codes(result))

    def test_risk_table_must_match_the_skill_table(self) -> None:
        self.analysis["risk_table"]["id"] = "some-other-table"
        result = self.validate()
        self.assertIn("RISK_TABLE_ID", self.error_codes(result))

    def test_schema_rejects_unknown_fields(self) -> None:
        self.analysis["surprise"] = "not allowed"
        result = self.validate()
        self.assertIn("SCHEMA", self.error_codes(result))

    def test_facts_are_not_downgraded_in_draft_mode(self) -> None:
        self.analysis["rows"][0]["code_refs"][0]["excerpt"] = "not present"
        result = self.validate(draft=True)
        self.assertFalse(result["valid"])
        self.assertIn("CODE_REF", self.error_codes(result))

    def test_high_action_needs_named_check_mapping(self) -> None:
        row = self.analysis["rows"][0]
        row["checks"] = []
        result = self.validate()
        self.assertIn("HIGH_MEDIUM_NEEDS_CHECK", self.error_codes(result))


if __name__ == "__main__":
    unittest.main()
