from __future__ import annotations

from datetime import date
import json
import unittest

from market_briefing.dashboard_repository import DashboardRunRepository


class FakeDashboardArtifactStore:
    def __init__(self, objects: dict[str, str]) -> None:
        self._objects = objects

    def list_keys(self, prefix: str) -> tuple[str, ...]:
        return tuple(key for key in self._objects if key.startswith(prefix))

    def read_text(self, key: str) -> str:
        return self._objects[key]


def _run_objects(namespace: str, completed_at: str) -> dict[str, str]:
    prefix = f"scheduled_outputs/2026-07-21/closing_briefing/{namespace}"
    payloads = {
        "scheduled_job_run_manifest.json": {
            "briefing_type": "closing_briefing",
            "date_kst": "2026-07-21",
            "as_of_kst": "2026-07-21 16:10",
            "status": "completed",
            "completed_at_utc": completed_at,
        },
        "quality_review.json": {
            "quality_score": 98,
            "professional_quality": {"score": 98, "issue_codes": []},
            "status": "auto_send_possible",
            "delivery_decision": "send",
            "block_issues": [],
            "warn_issues": [],
        },
        "analyst_review.json": {
            "professional_quality_score": 98,
            "issue_codes": [],
            "passed": True,
        },
        "telegram_send_manifest.json": {
            "dispatch_decision": "ready_to_send",
            "dispatch_status": "ready",
            "api_call_performed": False,
            "live_send_confirmed": False,
        },
        "durable_output_manifest.json": {"status": "completed", "file_count": 36},
    }
    return {
        f"{prefix}/{filename}": json.dumps(payload)
        for filename, payload in payloads.items()
    }


class DashboardRepositoryTests(unittest.TestCase):
    def test_load_date_groups_artifacts_and_orders_newest_run_first(self) -> None:
        objects = {
            **_run_objects("older", "2026-07-21T14:00:00Z"),
            **_run_objects("newer", "2026-07-21T14:08:44Z"),
        }
        repository = DashboardRunRepository(
            FakeDashboardArtifactStore(objects),
            "scheduled_outputs",
        )

        snapshot = repository.load_date(date(2026, 7, 21))

        self.assertEqual([run.namespace for run in snapshot.runs], ["newer", "older"])
        self.assertEqual(snapshot.issues, ())

    def test_load_date_reports_invalid_json_without_exposing_raw_content(self) -> None:
        key = (
            "scheduled_outputs/2026-07-21/closing_briefing/broken/"
            "scheduled_job_run_manifest.json"
        )
        repository = DashboardRunRepository(
            FakeDashboardArtifactStore({key: '{"token":"secret"'}),
            "scheduled_outputs",
        )

        snapshot = repository.load_date(date(2026, 7, 21))

        self.assertEqual(snapshot.runs, ())
        self.assertEqual(len(snapshot.issues), 1)
        self.assertEqual(snapshot.issues[0].namespace, "broken")
        self.assertEqual(snapshot.issues[0].code, "invalid_artifact_json")
        self.assertNotIn("secret", repr(snapshot.issues[0]))


if __name__ == "__main__":
    unittest.main()
