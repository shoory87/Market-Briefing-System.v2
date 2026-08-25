from __future__ import annotations

import unittest
from typing import final

from typing_extensions import override

from tests.dashboard_telegram_recovery_dashboard_fixture import app, backend
from tests.dashboard_telegram_recovery_http_types import recovery_test_client
from tests.dashboard_telegram_recovery_route_support import IAP_HEADERS
from tests.telegram_recovery_dashboard_status_fixtures import (
    ACTION_CASE,
    AUDIT_REPAIR_CASE,
)

_UI_PREFIX = "/operations/telegram-recovery-console"
_AUDIT_CASE = str(AUDIT_REPAIR_CASE)


@final
class DashboardAuditRepairViewTests(unittest.TestCase):
    @override
    def setUp(self) -> None:
        backend.reset()

    def test_exact_integrity_candidate_surface_is_shipped_without_editable_ids(
        self,
    ) -> None:
        # Given
        client = recovery_test_client(app)

        # When
        response = client.get(f"{_UI_PREFIX}/{_AUDIT_CASE}", headers=IAP_HEADERS)

        # Then
        self.assertEqual(response.status_code, 200)
        self.assertIn("data-audit-repair-root", response.text)
        self.assertIn('data-audit-repair-action="load-candidate"', response.text)
        self.assertIn("data-audit-repair-candidate", response.text)
        self.assertIn("data-audit-repair-preview", response.text)
        self.assertIn("data-audit-repair-confirm", response.text)
        self.assertIn("/static/telegram_audit_repair_projection.js", response.text)
        self.assertIn("/static/telegram_audit_repair.js", response.text)
        for name in (
            "case_id",
            "source_audit_event_id",
            "failure_id",
            "repair_audit_event_id",
            "receipt_id",
        ):
            self.assertNotIn(f'name="{name}"', response.text)

    def test_normal_recovery_case_has_no_audit_repair_control(self) -> None:
        # Given
        client = recovery_test_client(app)

        # When
        response = client.get(f"{_UI_PREFIX}/{ACTION_CASE}", headers=IAP_HEADERS)

        # Then
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("data-audit-repair-root", response.text)
        self.assertNotIn('data-audit-repair-action="load-candidate"', response.text)


if __name__ == "__main__":
    _ = unittest.main()
