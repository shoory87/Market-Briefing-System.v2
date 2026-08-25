from __future__ import annotations

import unittest
from typing import final

from typing_extensions import override

from market_briefing.dashboard_telegram_recovery_views import (
    build_recovery_case_view,
)
from tests.dashboard_telegram_recovery_dashboard_fixture import (
    app,
    backend,
    prefeature_app,
)
from tests.dashboard_telegram_recovery_http_types import recovery_test_client
from tests.dashboard_telegram_recovery_route_support import IAP_HEADERS
from tests.telegram_recovery_dashboard_status_fixtures import (
    ACTION_CASE,
    initial_statuses,
)

UI_PREFIX = "/operations/telegram-recovery-console"


@final
class DashboardTelegramRecoveryViewTests(unittest.TestCase):
    @override
    def setUp(self) -> None:
        backend.reset()

    def test_list_renders_every_machine_state_and_navigation_contract(self) -> None:
        # Given
        client = recovery_test_client(app)

        # When
        response = client.get(UI_PREFIX, headers=IAP_HEADERS)

        # Then
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.headers["content-type"].startswith("text/html"))
        for state in (
            "ACTION_REQUIRED",
            "EXECUTING",
            "RETRY_WAIT",
            "RECONCILIATION_REQUIRED",
            "RECOVERED",
            "CLOSED",
            "INTEGRITY_UNAVAILABLE",
        ):
            self.assertIn(f'data-state="{state}"', response.text)
        self.assertIn('aria-current="page"', response.text)
        self.assertIn('data-recovery-semantic-group="true"', response.text)

    def test_action_detail_exposes_accessible_controls_without_sensitive_values(
        self,
    ) -> None:
        # Given
        client = recovery_test_client(app)

        # When
        response = client.get(f"{UI_PREFIX}/{ACTION_CASE}", headers=IAP_HEADERS)

        # Then
        self.assertEqual(response.status_code, 200)
        self.assertIn('data-recovery-action="preview"', response.text)
        self.assertIn('aria-live="polite"', response.text)
        self.assertIn('role="alert"', response.text)
        self.assertIn('data-recovery-semantic-group="true"', response.text)
        self.assertNotIn("fixture-preview-token", response.text)
        self.assertNotIn("operator@example.test", response.text)

    def test_reconciliation_uses_only_authoritative_evidence_candidate(self) -> None:
        # Given
        client = recovery_test_client(app)

        # When
        response = client.get(
            UI_PREFIX + "/case-reconciliation-required",
            headers=IAP_HEADERS,
        )

        # Then
        self.assertEqual(response.status_code, 200)
        self.assertIn('data-recovery-action="load-evidence"', response.text)
        self.assertIn("data-reconciliation-candidate", response.text)
        self.assertIn("data-candidate-part", response.text)
        self.assertIn("data-candidate-message-id", response.text)
        self.assertIn("data-candidate-integrity", response.text)
        self.assertIn("data-candidate-freshness", response.text)
        self.assertNotIn('name="telegram_message_id"', response.text)
        self.assertNotIn('inputmode="numeric"', response.text)

    def test_prefeature_is_read_only(self) -> None:
        # Given
        read_only = recovery_test_client(prefeature_app)

        # When
        prefeature = read_only.get(UI_PREFIX, headers=IAP_HEADERS)
        prefeature_detail = read_only.get(
            f"{UI_PREFIX}/{ACTION_CASE}",
            headers=IAP_HEADERS,
        )

        # Then
        self.assertIn('data-recovery-mode="PREFEATURE_READ_ONLY"', prefeature.text)
        self.assertIn('data-recovery-readonly="true"', prefeature.text)
        self.assertIn('data-state="PREFEATURE_READ_ONLY"', prefeature_detail.text)
        self.assertIn('data-recovery-readonly="true"', prefeature_detail.text)
        self.assertNotIn("data-recovery-action", prefeature.text)
        self.assertNotIn("data-recovery-action", prefeature_detail.text)

    def test_prefeature_view_model_disables_all_recovery_controls(self) -> None:
        # Given
        status = initial_statuses()[ACTION_CASE]

        # When
        view = build_recovery_case_view(status, controls_enabled=False)

        # Then
        self.assertTrue(view.read_only)
        self.assertEqual(view.state_code, "PREFEATURE_READ_ONLY")
        self.assertFalse(view.state.allows_preview)
        self.assertFalse(view.state.allows_reconciliation)

    def test_storage_outage_is_safe_read_only(self) -> None:
        # Given
        client = recovery_test_client(app)
        backend.outage = True

        # When
        response = client.get(UI_PREFIX, headers=IAP_HEADERS)

        # Then
        self.assertEqual(response.status_code, 503)
        self.assertIn('data-recovery-outage="503"', response.text)
        self.assertNotIn("data-recovery-action", response.text)


if __name__ == "__main__":
    _ = unittest.main()
