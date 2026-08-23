from __future__ import annotations

import unittest

from market_briefing.dashboard_gcp_operation_client import GcpOperationClient
from market_briefing.dashboard_operation_errors import (
    DashboardOperationExecutionError,
)
from tests.dashboard_gcp_test_support import FakeGcpSession, FakeResponse


def _operation_name(suffix: str) -> str:
    return (
        "projects/marketsignalnote-v2/locations/"
        f"asia-northeast3/operations/{suffix}"
    )


class DashboardGcpOperationClientTests(unittest.TestCase):
    def test_profile_patch_waits_for_completion(self) -> None:
        operation_name = _operation_name("patch-1")
        session = FakeGcpSession()
        session.patch_responses.append(
            FakeResponse(200, {"name": operation_name})
        )
        session.get_responses.append(
            FakeResponse(
                200,
                {"name": operation_name, "done": True},
            )
        )
        sleeps: list[float] = []
        client = GcpOperationClient(
            session=session,
            project_id="marketsignalnote-v2",
            region="asia-northeast3",
            sleep=sleeps.append,
        )

        result = client.patch_job_profile(
            "closing_briefing",
            {"name": "job"},
        )

        self.assertEqual(result, operation_name)
        self.assertEqual(sleeps, [1.0])
        self.assertEqual(len(session.get_calls), 1)
        self.assertIn("/v2/projects/", session.get_calls[0])

    def test_profile_patch_reports_error_without_raw_body(self) -> None:
        operation_name = _operation_name("patch-2")
        session = FakeGcpSession()
        session.patch_responses.append(
            FakeResponse(200, {"name": operation_name})
        )
        session.get_responses.append(
            FakeResponse(
                200,
                {
                    "name": operation_name,
                    "done": True,
                    "error": {
                        "code": 13,
                        "message": "secret provider body",
                    },
                },
            )
        )
        client = GcpOperationClient(
            session=session,
            project_id="marketsignalnote-v2",
            region="asia-northeast3",
            sleep=lambda _: None,
        )

        with self.assertRaises(DashboardOperationExecutionError) as raised:
            client.patch_job_profile("closing_briefing", {"name": "job"})

        self.assertEqual(str(raised.exception), "job_profile_update_failed")
        self.assertNotIn("secret provider body", str(raised.exception))

    def test_profile_patch_times_out_after_bounded_polling(self) -> None:
        operation_name = _operation_name("patch-3")
        session = FakeGcpSession()
        session.patch_responses.append(
            FakeResponse(200, {"name": operation_name})
        )
        session.get_responses.extend(
            [
                FakeResponse(200, {"name": operation_name}),
                FakeResponse(200, {"name": operation_name}),
            ]
        )
        sleeps: list[float] = []
        client = GcpOperationClient(
            session=session,
            project_id="marketsignalnote-v2",
            region="asia-northeast3",
            sleep=sleeps.append,
            max_poll_attempts=2,
        )

        with self.assertRaises(DashboardOperationExecutionError) as raised:
            client.patch_job_profile("closing_briefing", {"name": "job"})

        self.assertEqual(str(raised.exception), "job_profile_update_timeout")
        self.assertEqual(sleeps, [1.0, 1.0])


if __name__ == "__main__":
    unittest.main()
