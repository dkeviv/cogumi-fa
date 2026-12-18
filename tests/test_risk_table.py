from __future__ import annotations

import unittest
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills" / "fa-bug-fix" / "scripts"))
import fa_core  # noqa: E402


class RiskTableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.table = fa_core.load_risk_table()
        cls.ranks = fa_core.priority_rank_map(cls.table)

    def test_provenance_is_project_defined(self) -> None:
        provenance = self.table["provenance"]
        self.assertEqual(provenance["status"], "project-defined")
        self.assertIn("not an AIAG-VDA", provenance["statement"])
        self.assertEqual(self.table["rpn"]["role"], "secondary_only")
        self.assertEqual(self.table["table_id"], "cogumi-software-ap-v1")

    def test_all_one_thousand_combinations_are_evaluated(self) -> None:
        seen = set()
        for severity in range(1, 11):
            for occurrence in range(1, 11):
                for detection in range(1, 11):
                    ratings = {
                        "severity": severity,
                        "occurrence": occurrence,
                        "detection": detection,
                    }
                    self.assertIn(
                        fa_core.action_priority(ratings, self.table), {"H", "M", "L"}
                    )
                    seen.add((severity, occurrence, detection))
        self.assertEqual(len(seen), 1000)

    def test_ap_never_drops_when_any_score_rises(self) -> None:
        for severity in range(1, 11):
            for occurrence in range(1, 11):
                for detection in range(1, 11):
                    base = fa_core.action_priority(
                        {
                            "severity": severity,
                            "occurrence": occurrence,
                            "detection": detection,
                        },
                        self.table,
                    )
                    for next_ratings in (
                        (severity + 1, occurrence, detection),
                        (severity, occurrence + 1, detection),
                        (severity, occurrence, detection + 1),
                    ):
                        next_s, next_o, next_d = next_ratings
                        if next_s > 10 or next_o > 10 or next_d > 10:
                            continue
                        higher = fa_core.action_priority(
                            {
                                "severity": next_s,
                                "occurrence": next_o,
                                "detection": next_d,
                            },
                            self.table,
                        )
                        self.assertGreaterEqual(
                            self.ranks[higher],
                            self.ranks[base],
                            msg=f"{base} -> {higher} at {ratings_view(severity, occurrence, detection)}",
                        )

    def test_severity_nine_or_ten_is_never_low(self) -> None:
        for severity in (9, 10):
            for occurrence in range(1, 11):
                for detection in range(1, 11):
                    self.assertNotEqual(
                        fa_core.action_priority(
                            {
                                "severity": severity,
                                "occurrence": occurrence,
                                "detection": detection,
                            },
                            self.table,
                        ),
                        "L",
                    )

    def test_silent_wrong_floor_is_eight(self) -> None:
        self.assertEqual(self.table["severity"]["silent_wrong_rule"]["floor"], 8)
        self.assertEqual(
            self.table["severity"]["silent_wrong_rule"]["field"],
            "equivalent_visible_failure_severity",
        )

    def test_severity_nine_and_ten_are_high(self) -> None:
        for severity in (9, 10):
            for occurrence in (1, 10):
                for detection in (1, 10):
                    self.assertEqual(
                        fa_core.action_priority(
                            {
                                "severity": severity,
                                "occurrence": occurrence,
                                "detection": detection,
                            },
                            self.table,
                        ),
                        "H",
                    )


def ratings_view(severity: int, occurrence: int, detection: int) -> str:
    return f"S={severity}, O={occurrence}, D={detection}"


if __name__ == "__main__":
    unittest.main()
