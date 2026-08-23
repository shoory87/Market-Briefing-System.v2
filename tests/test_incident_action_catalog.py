from __future__ import annotations

from pathlib import Path
import unittest

from market_briefing.jsonio import load_json_file


class IncidentActionCatalogTests(unittest.TestCase):
    def test_catalog_covers_required_operational_incidents(self) -> None:
        root = Path(__file__).resolve().parents[1]
        catalog = load_json_file(root / "configs" / "incident_action_catalog.example.json")
        actions = {item["action_id"]: item for item in catalog["actions"]}

        self.assertEqual(len(catalog["actions"]), 12)
        self.assertEqual(len(actions), len(catalog["actions"]))
        self.assertTrue(
            {
                "scheduled_job_failed",
                "source_required_gap",
                "provider_limit",
                "prompt_too_large",
                "llm_budget_exceeded",
                "quality_below_threshold",
                "telegram_dispatch_failed",
                "duplicate_send_blocked",
                "durable_output_failed",
                "manifest_mismatch",
                "unexpected_not_due",
                "temporary_iam_cleanup_pending",
            }.issubset(actions)
        )
        self.assertTrue(actions["telegram_dispatch_failed"]["user_approval_required"])
        self.assertEqual(
            actions["telegram_dispatch_failed"]["automation_policy"],
            "operator_approval",
        )
        self.assertIn(
            "자동 재발송 금지",
            actions["telegram_dispatch_failed"]["forbidden_actions"],
        )
        for action in catalog["actions"]:
            if action["automation_policy"] == "operator_approval":
                self.assertTrue(action["user_approval_required"])

    def test_catalog_contains_no_executable_or_secret_material(self) -> None:
        root = Path(__file__).resolve().parents[1]
        text = (
            root / "configs" / "incident_action_catalog.example.json"
        ).read_text(encoding="utf-8")

        self.assertNotIn("TELEGRAM_BOT_TOKEN=", text)
        self.assertNotIn("GEMINI_API_KEY=", text)
        self.assertNotIn("gcloud run jobs update", text)
        self.assertNotIn("gcloud storage buckets update", text)


if __name__ == "__main__":
    unittest.main()
