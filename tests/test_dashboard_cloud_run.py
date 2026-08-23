from __future__ import annotations

import unittest

from market_briefing.dashboard_cloud_run import CloudRunDryRunLauncher
from market_briefing.dashboard_dry_run import (
    DashboardLaunchError,
    DryRunMode,
    DryRunRequest,
    build_dry_run_plan,
)


class FakeResponse:
    def __init__(self, status_code: int, payload: dict[str, object]) -> None:
        self.status_code = status_code
        self._payload = payload

    def json(self) -> dict[str, object]:
        return self._payload


class FakeSession:
    def __init__(self, response: FakeResponse) -> None:
        self.response = response
        self.calls: list[tuple[str, object, int]] = []

    def post(self, url: str, *, json: object, timeout: int) -> FakeResponse:
        self.calls.append((url, json, timeout))
        return self.response


class DashboardCloudRunTests(unittest.TestCase):
    def test_launcher_uses_execution_only_safe_overrides(self) -> None:
        session = FakeSession(FakeResponse(200, {"name": "operations/safe-1"}))
        launcher = CloudRunDryRunLauncher(
            session,
            project_id="marketsignalnote-v2",
            region="asia-northeast3",
        )
        plan = build_dry_run_plan(
            DryRunRequest(
                briefing_type="closing_briefing",
                mode=DryRunMode.PROVIDER,
            )
        )

        operation_name = launcher.launch(plan)

        self.assertEqual(operation_name, "operations/safe-1")
        url, body, timeout = session.calls[0]
        self.assertIn("market-briefing-closing-briefing:run", url)
        self.assertEqual(timeout, 20)
        self.assertNotIn("args", str(body))
        self.assertIn("'name': 'TELEGRAM_MODE', 'value': 'dry_run'", str(body))
        self.assertNotIn("confirm-live-send", str(body))

    def test_launcher_rejects_provider_failure(self) -> None:
        launcher = CloudRunDryRunLauncher(
            FakeSession(FakeResponse(403, {})),
            project_id="marketsignalnote-v2",
            region="asia-northeast3",
        )
        plan = build_dry_run_plan(
            DryRunRequest(
                briefing_type="morning_briefing",
                mode=DryRunMode.SAMPLE,
            )
        )

        with self.assertRaises(DashboardLaunchError):
            launcher.launch(plan)


if __name__ == "__main__":
    unittest.main()
