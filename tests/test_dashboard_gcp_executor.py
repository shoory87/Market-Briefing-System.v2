from __future__ import annotations

import unittest

from market_briefing.dashboard_gcp_executor import (
    GcpDashboardOperationExecutor,
    build_job_profile_patch,
)
from market_briefing.dashboard_operation_executor import (
    DashboardOperationExecutionError,
)
from market_briefing.dashboard_dry_run import BRIEFING_TYPES
from market_briefing.dashboard_operation_models import (
    DashboardOperationKind,
    DashboardOperationRequest,
)
from market_briefing.dashboard_operations import build_operation_plan

from tests.dashboard_gcp_test_support import (
    FakeGcpSession,
    FakeResponse,
    job_payload,
)


class DashboardGcpExecutorTests(unittest.TestCase):
    def _executor(
        self,
        session: FakeGcpSession,
    ) -> GcpDashboardOperationExecutor:
        return GcpDashboardOperationExecutor(
            session=session,
            project_id="marketsignalnote-v2",
            region="asia-northeast3",
        )

    def test_sample_execution_posts_only_fixed_dry_run_overrides(self) -> None:
        session = FakeGcpSession()
        payload = job_payload("closing_briefing")
        payload["template"]["template"]["containers"][0]["args"].append(
            "--due-only"
        )
        session.get_responses.append(FakeResponse(200, payload))
        session.post_responses.append(
            FakeResponse(200, {"name": "operations/sample-1"})
        )
        plan = build_operation_plan(
            DashboardOperationRequest(
                kind=DashboardOperationKind.RUN_SAMPLE,
                briefing_type="closing_briefing",
            )
        )

        result = self._executor(session).execute(plan)

        self.assertEqual(result.operation_name, "operations/sample-1")
        self.assertEqual(len(session.get_calls), 1)
        url, body = session.post_calls[0]
        self.assertTrue(url.endswith("market-briefing-closing-briefing:run"))
        serialized = repr(body)
        self.assertIn("'TELEGRAM_MODE', 'value': 'dry_run'", serialized)
        self.assertNotIn("confirm-live-send", serialized)
        self.assertNotIn("--due-only", serialized)
        self.assertIn("run-scheduled", serialized)

    def test_live_execution_reads_base_args_and_adds_confirmation_flag(
        self,
    ) -> None:
        session = FakeGcpSession()
        session.get_responses.append(
            FakeResponse(200, job_payload("closing_briefing"))
        )
        session.post_responses.append(
            FakeResponse(200, {"name": "operations/live-1"})
        )
        plan = build_operation_plan(
            DashboardOperationRequest(
                kind=DashboardOperationKind.RUN_LIVE_DUE,
                briefing_type="closing_briefing",
            )
        )

        self._executor(session).execute(plan)

        self.assertEqual(len(session.get_calls), 1)
        _, body = session.post_calls[0]
        self.assertIn("--confirm-live-send", repr(body))
        self.assertIn("'TELEGRAM_MODE', 'value': 'live'", repr(body))

    def test_safe_profile_patch_preserves_secret_ref_and_removes_live_flag(
        self,
    ) -> None:
        payload = job_payload("closing_briefing")
        container = payload["template"]["template"]["containers"][0]
        container["args"].append("--confirm-live-send")
        safe_target = build_operation_plan(
            DashboardOperationRequest(
                kind=DashboardOperationKind.APPLY_SAFE_PROFILE,
            )
        ).targets[4]

        patch = build_job_profile_patch(payload, safe_target)
        serialized = repr(patch)

        self.assertIn("TELEGRAM_BOT_TOKEN", serialized)
        self.assertIn("secretKeyRef", serialized)
        self.assertIn("'etag': 'etag-1'", serialized)
        self.assertNotIn("--confirm-live-send", serialized)
        self.assertIn("'TELEGRAM_MODE', 'value': 'dry_run'", serialized)

    def test_core_live_profile_patch_adds_live_flag(self) -> None:
        live_target = build_operation_plan(
            DashboardOperationRequest(
                kind=DashboardOperationKind.APPLY_CORE3_LIVE_PROFILE,
            )
        ).targets[4]

        patch = build_job_profile_patch(
            job_payload("closing_briefing"),
            live_target,
        )
        serialized = repr(patch)

        self.assertIn("--confirm-live-send", serialized)
        self.assertIn("'TELEGRAM_MODE', 'value': 'live'", serialized)
        self.assertIn("'LLM_RUN_CALL_BUDGET', 'value': '8'", serialized)

    def test_profile_patch_rejects_job_without_etag(self) -> None:
        payload = job_payload("closing_briefing")
        del payload["etag"]
        safe_target = build_operation_plan(
            DashboardOperationRequest(
                kind=DashboardOperationKind.APPLY_SAFE_PROFILE,
            )
        ).targets[4]

        with self.assertRaises(DashboardOperationExecutionError) as raised:
            build_job_profile_patch(payload, safe_target)

        self.assertEqual(str(raised.exception), "job_etag_missing")

    def test_scheduler_pause_uses_exact_action_endpoint(self) -> None:
        session = FakeGcpSession()
        session.post_responses.append(
            FakeResponse(
                200,
                {
                    "name": (
                        "projects/marketsignalnote-v2/locations/"
                        "asia-northeast3/jobs/"
                        "scheduler-market-briefing-closing-briefing"
                    )
                },
            )
        )
        plan = build_operation_plan(
            DashboardOperationRequest(
                kind=DashboardOperationKind.PAUSE_SCHEDULER,
                briefing_type="closing_briefing",
            )
        )

        result = self._executor(session).execute(plan)

        self.assertTrue(session.post_calls[0][0].endswith(":pause"))
        self.assertIn(
            "scheduler-market-briefing-closing-briefing",
            result.operation_name,
        )

    def test_partial_core_profile_failure_recovers_all_nine_to_safe_profile(
        self,
    ) -> None:
        session = FakeGcpSession()
        attempted = BRIEFING_TYPES[:2]
        recovery = BRIEFING_TYPES
        for briefing_type in (*attempted, *recovery):
            session.get_responses.append(
                FakeResponse(200, job_payload(briefing_type))
            )
        session.patch_responses.extend(
            [
                FakeResponse(
                    200,
                    {
                        "name": "operations/live-patch-1",
                        "done": True,
                    },
                ),
                FakeResponse(
                    500,
                    {"error": {"message": "must-not-survive"}},
                ),
                *[
                    FakeResponse(
                        200,
                        {
                            "name": f"operations/recovery-{index}",
                            "done": True,
                        },
                    )
                    for index in range(9)
                ],
            ]
        )
        plan = build_operation_plan(
            DashboardOperationRequest(
                kind=DashboardOperationKind.APPLY_CORE3_LIVE_PROFILE,
            )
        )

        with self.assertRaises(DashboardOperationExecutionError) as raised:
            self._executor(session).execute(plan)

        self.assertEqual(
            str(raised.exception),
            "profile_update_failed_recovered",
        )
        self.assertEqual(len(session.patch_calls), 11)
        recovery_payloads = [body for _, body in session.patch_calls[-9:]]
        self.assertTrue(
            all(
                "'TELEGRAM_MODE', 'value': 'dry_run'" in repr(body)
                and "--confirm-live-send" not in repr(body)
                for body in recovery_payloads
            )
        )

if __name__ == "__main__":
    unittest.main()
