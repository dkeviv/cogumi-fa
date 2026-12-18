from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "fa-bug-fix"
sys.path.insert(0, str(SKILL / "scripts"))
import fa_core  # noqa: E402


REQUIRED_GUIDE_WORDS = {
    "omission",
    "wrong_value",
    "wrong_timing",
    "duplicate",
    "out_of_order",
    "stale",
    "partial_failure",
    "retry_storm",
    "race_condition",
    "resource_exhaustion",
    "malformed_input",
    "config_drift",
    "dependency_failure",
}


class ReferenceTests(unittest.TestCase):
    def test_generated_references_are_current(self) -> None:
        result = subprocess.run(
            [
                sys.executable,
                str(SKILL / "scripts" / "render_references.py"),
                "--check",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_risk_guide_uses_the_generated_table(self) -> None:
        text = (SKILL / "references" / "rating-guide.md").read_text(encoding="utf-8")
        self.assertIn("project-defined", text)
        self.assertIn("not an AIAG-VDA", text)
        self.assertIn("RPN (secondary only)", text)
        for score in range(1, 11):
            self.assertIn(f"| {score} |", text)
        self.assertIn("Silent-wrong rule", text)
        self.assertIn("Action Priority (AP)", text)
        self.assertNotIn("Table 5.4", text)

    def test_taxonomy_has_required_software_guide_words(self) -> None:
        taxonomy = fa_core.load_taxonomy()
        self.assertTrue(REQUIRED_GUIDE_WORDS <= set(taxonomy["guide_words"]))
        text = (SKILL / "references" / "failure-taxonomy.md").read_text(
            encoding="utf-8"
        )
        for guide_word in REQUIRED_GUIDE_WORDS:
            self.assertIn(f"`{guide_word}`", text)
        for key in ("fail_open", "fail_closed", "silent_wrong", "partial"):
            self.assertIn(f"`{key}`", text)

    def test_schema_enums_match_taxonomy_and_scale_data(self) -> None:
        schema = fa_core.load_schema()
        taxonomy = fa_core.load_taxonomy()
        table = fa_core.load_risk_table()
        self.assertEqual(
            set(schema["$defs"]["failurePath"]["properties"]["disposition"]["enum"]),
            set(taxonomy["failure_dispositions"]),
        )
        self.assertEqual(
            set(schema["$defs"]["failurePath"]["properties"]["blast_radius"]["enum"]),
            set(taxonomy["blast_radii"]),
        )
        self.assertEqual(
            set(schema["$defs"]["severityEvidence"]["properties"]["effect_class"]["enum"]),
            set(table["severity"]["assessment_fields"]["effect_class"]),
        )
        self.assertEqual(
            set(schema["$defs"]["severityEvidence"]["properties"]["users_affected"]["enum"]),
            set(table["severity"]["assessment_fields"]["users_affected"]),
        )
        self.assertEqual(
            set(schema["$defs"]["severityEvidence"]["properties"]["reversible"]["enum"]),
            set(table["severity"]["assessment_fields"]["reversible"]),
        )
        self.assertEqual(
            set(schema["$defs"]["occurrenceEvidence"]["properties"]["status"]["enum"]),
            {"measured", "derived", "assumed"},
        )

    def test_schema_and_table_have_no_test_ownership(self) -> None:
        schema = fa_core.load_schema()
        table = fa_core.load_risk_table()
        self.assertEqual(schema["properties"]["schema_version"]["const"], "2.0")
        self.assertEqual(table["version"], "1.1.0")
        self.assertNotIn("checks", schema["$defs"]["row"]["properties"])
        self.assertNotIn("checks", schema["$defs"])
        self.assertNotIn("closureEvidence", schema["$defs"])
        self.assertNotIn("ratingChangeEvidence", schema["$defs"])
        self.assertNotIn("initialRatings", schema["$defs"])
        self.assertNotIn("check_ids", schema["$defs"]["action"]["properties"])
        self.assertNotIn("closure_evidence", schema["$defs"]["action"]["properties"])
        self.assertNotIn(
            "rating_change_evidence", schema["$defs"]["row"]["properties"]
        )
        self.assertNotIn("high_risk_rule", table["detection"])

    def test_skill_declares_the_detection_tdd_boundary(self) -> None:
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        for phrase in (
            "Tests belong to the separate TDD workflow.",
            "Never mark a code or repository fact `assumed`.",
            "Batch independent",
            "export_scenarios.py",
            "The default behavior is analysis only",
        ):
            self.assertIn(phrase, text)
        self.assertNotIn("HIGH_NEEDS_FAULT_EVIDENCE", text)
        self.assertNotIn("closure_evidence", text)

    def test_manufacturing_material_is_not_part_of_the_skill(self) -> None:
        banned = ["APQP", "PPAP", "PFMEA", "DFMEA", "4M", "plant effects", "Table 5.4"]
        for path in (SKILL / "data").glob("*.json"):
            text = path.read_text(encoding="utf-8")
            for term in banned:
                self.assertNotIn(term, text, f"{term} found in {path.name}")
        for path in (SKILL / "references").glob("*.md"):
            text = path.read_text(encoding="utf-8")
            for term in banned:
                self.assertNotIn(term, text, f"{term} found in {path.name}")
        for path in [SKILL / "SKILL.md", SKILL / "agents" / "fa-skeptic.md"]:
            text = path.read_text(encoding="utf-8")
            for term in banned:
                self.assertNotIn(term, text, f"{term} found in {path.name}")

    def test_skill_frontmatter_has_required_fields(self) -> None:
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\n"))
        frontmatter = text.split("---\n", 2)[1]
        self.assertIn("name: fa-bug-fix", frontmatter)
        self.assertIn("description: Use when", frontmatter)
        self.assertLessEqual(len(frontmatter), 1024)

    def test_plugin_and_marketplace_metadata_are_valid_json(self) -> None:
        for path in (
            SKILL / ".claude-plugin" / "plugin.json",
            ROOT / ".claude-plugin" / "marketplace.json",
        ):
            with self.subTest(path=path):
                json.loads(path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
