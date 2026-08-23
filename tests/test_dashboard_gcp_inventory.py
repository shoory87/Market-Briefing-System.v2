from __future__ import annotations

import unittest

from market_briefing.dashboard_dry_run import BRIEFING_TYPES
from market_briefing.dashboard_gcp_inventory import (
    DashboardGcpInventoryError,
    GcpDashboardRuntimeInventory,
)
from tests.test_dashboard_runtime_inventory import (
    _job_payload,
    _scheduler_payload,
)


class _Response:
    def __init__(
        self,
        status_code: int,
        payload: dict[str, object],
    ) -> None:
        self.status_code = status_code
        self._payload = payload

    def json(self) -> object:
        return self._payload


class _Session:
    def __init__(self, responses: list[_Response]) -> None:
        self.responses = responses
        self.urls: list[str] = []

    def get(self, url: str, *, timeout: int) -> _Response:
        self.urls.append(url)
        self.assert_timeout = timeout
        return self.responses.pop(0)


class DashboardGcpInventoryTests(unittest.TestCase):
    def test_load_uses_two_list_calls_and_returns_all_nine_states(self) -> None:
        session = _Session(
            [
                _Response(
                    200,
                    {
                        "jobs": [
                            _job_payload(briefing_type=briefing_type)
                            for briefing_type in BRIEFING_TYPES
                        ]
                    },
                ),
                _Response(
                    200,
                    {
                        "jobs": [
                            _scheduler_payload(briefing_type=briefing_type)
                            for briefing_type in BRIEFING_TYPES
                        ]
                    },
                ),
            ]
        )
        inventory = GcpDashboardRuntimeInventory(
            session=session,
            project_id="marketsignalnote-v2",
            region="asia-northeast3",
        )

        snapshot = inventory.load()

        self.assertEqual(len(snapshot.states), 9)
        self.assertEqual(len(session.urls), 2)
        self.assertIn("run.googleapis.com/v2/", session.urls[0])
        self.assertIn("cloudscheduler.googleapis.com/v1/", session.urls[1])
        self.assertFalse(snapshot.has_safety_violation)

    def test_non_success_response_uses_safe_error_without_body(self) -> None:
        session = _Session(
            [
                _Response(
                    403,
                    {"error": {"message": "credential-value-must-not-survive"}},
                )
            ]
        )
        inventory = GcpDashboardRuntimeInventory(
            session=session,
            project_id="marketsignalnote-v2",
            region="asia-northeast3",
        )

        with self.assertRaises(DashboardGcpInventoryError) as raised:
            inventory.load()

        self.assertEqual(str(raised.exception), "cloud_run_jobs_list_rejected")
        self.assertNotIn(
            "credential-value-must-not-survive",
            str(raised.exception),
        )

    def test_missing_expected_resource_is_reported_without_partial_snapshot(
        self,
    ) -> None:
        session = _Session(
            [
                _Response(200, {"jobs": []}),
                _Response(200, {"jobs": []}),
            ]
        )
        inventory = GcpDashboardRuntimeInventory(
            session=session,
            project_id="marketsignalnote-v2",
            region="asia-northeast3",
        )

        with self.assertRaises(DashboardGcpInventoryError) as raised:
            inventory.load()

        self.assertEqual(str(raised.exception), "runtime_resource_missing")

    def test_paginated_response_is_rejected_instead_of_returning_partial_data(
        self,
    ) -> None:
        session = _Session(
            [
                _Response(
                    200,
                    {
                        "jobs": [],
                        "nextPageToken": "must-not-be-ignored",
                    },
                )
            ]
        )
        inventory = GcpDashboardRuntimeInventory(
            session=session,
            project_id="marketsignalnote-v2",
            region="asia-northeast3",
        )

        with self.assertRaises(DashboardGcpInventoryError) as raised:
            inventory.load()

        self.assertEqual(
            str(raised.exception),
            "runtime_inventory_pagination_unexpected",
        )


if __name__ == "__main__":
    unittest.main()
