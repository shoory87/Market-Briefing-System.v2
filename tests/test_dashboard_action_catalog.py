from __future__ import annotations

from pathlib import Path
import unittest

from market_briefing.dashboard_action_catalog import IncidentActionCatalog


class DashboardActionCatalogTests(unittest.TestCase):
    def setUp(self) -> None:
        root = Path(__file__).resolve().parents[1]
        self.catalog = IncidentActionCatalog.from_file(
            root / "configs" / "incident_action_catalog.example.json"
        )

    def test_catalog_maps_issue_code_to_korean_operator_guidance(self) -> None:
        actions = self.catalog.for_issue_codes(("quota_exhausted",))

        self.assertEqual(len(actions), 1)
        self.assertEqual(actions[0].action_id, "provider_limit")
        self.assertIn("LLM 제공자", actions[0].title_ko)
        self.assertEqual(actions[0].automation_policy, "dry_run_only")

    def test_catalog_deduplicates_actions_and_ignores_unknown_codes(self) -> None:
        actions = self.catalog.for_issue_codes(
            ("quota_exhausted", "rate_limited", "unknown_internal_code")
        )

        self.assertEqual(tuple(action.action_id for action in actions), ("provider_limit",))


if __name__ == "__main__":
    unittest.main()
