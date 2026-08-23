from __future__ import annotations

import unittest

from market_briefing.dashboard_runtime_inventory import parse_runtime_state


def _job_payload(
    *,
    briefing_type: str,
    llm_mode: str = "sample",
    budget: str = "2",
    retries: str = "0",
    telegram_mode: str = "dry_run",
) -> dict[str, object]:
    return {
        "name": (
            "projects/marketsignalnote-v2/locations/asia-northeast3/jobs/"
            f"market-briefing-{briefing_type.replace('_', '-')}"
        ),
        "template": {
            "template": {
                "containers": [
                    {
                        "env": [
                            {"name": "LLM_MODE", "value": llm_mode},
                            {"name": "LLM_RUN_CALL_BUDGET", "value": budget},
                            {"name": "LLM_MAX_RETRIES", "value": retries},
                            {"name": "TELEGRAM_MODE", "value": telegram_mode},
                            {
                                "name": "TELEGRAM_BOT_TOKEN",
                                "valueSource": {
                                    "secretKeyRef": {
                                        "secret": "TELEGRAM_BOT_TOKEN"
                                    }
                                },
                            },
                        ]
                    }
                ]
            }
        },
    }


def _scheduler_payload(
    *,
    briefing_type: str,
    state: str = "ENABLED",
) -> dict[str, object]:
    return {
        "name": (
            "projects/marketsignalnote-v2/locations/asia-northeast3/jobs/"
            f"scheduler-market-briefing-{briefing_type.replace('_', '-')}"
        ),
        "state": state,
        "scheduleTime": "2026-07-27T01:40:00Z",
    }


class DashboardRuntimeInventoryParserTests(unittest.TestCase):
    def test_non_core_live_mode_is_marked_unsafe(self) -> None:
        state = parse_runtime_state(
            briefing_type="morning_briefing",
            job_payload=_job_payload(
                briefing_type="morning_briefing",
                llm_mode="live",
                budget="8",
                telegram_mode="live",
            ),
            scheduler_payload=_scheduler_payload(
                briefing_type="morning_briefing"
            ),
        )

        self.assertTrue(state.safety_violation)
        self.assertIn("non_core_live", state.safety_issue_codes)

    def test_safe_core_live_profile_is_recognized(self) -> None:
        state = parse_runtime_state(
            briefing_type="closing_briefing",
            job_payload=_job_payload(
                briefing_type="closing_briefing",
                llm_mode="live",
                budget="8",
                telegram_mode="live",
            ),
            scheduler_payload=_scheduler_payload(
                briefing_type="closing_briefing"
            ),
        )

        self.assertFalse(state.safety_violation)
        self.assertEqual(state.llm_mode, "live")
        self.assertEqual(state.llm_run_call_budget, 8)
        self.assertEqual(state.scheduler_state, "enabled")

    def test_inventory_does_not_keep_secret_references(self) -> None:
        state = parse_runtime_state(
            briefing_type="closing_briefing",
            job_payload=_job_payload(briefing_type="closing_briefing"),
            scheduler_payload=_scheduler_payload(
                briefing_type="closing_briefing"
            ),
        )

        serialized = state.model_dump_json()
        self.assertNotIn("secretKeyRef", serialized)
        self.assertNotIn("TELEGRAM_BOT_TOKEN", serialized)

    def test_unknown_or_invalid_runtime_values_are_marked_unsafe(self) -> None:
        state = parse_runtime_state(
            briefing_type="closing_briefing",
            job_payload=_job_payload(
                briefing_type="closing_briefing",
                llm_mode="unexpected",
                budget="-1",
                retries="not-an-int",
                telegram_mode="unexpected",
            ),
            scheduler_payload=_scheduler_payload(
                briefing_type="closing_briefing",
                state="STATE_UNSPECIFIED",
            ),
        )

        self.assertTrue(state.safety_violation)
        self.assertEqual(state.llm_mode, "unknown")
        self.assertIsNone(state.llm_run_call_budget)
        self.assertIsNone(state.llm_max_retries)
        self.assertEqual(state.telegram_mode, "unknown")
        self.assertEqual(state.scheduler_state, "unknown")


if __name__ == "__main__":
    unittest.main()
