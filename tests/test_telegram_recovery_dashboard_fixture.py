from __future__ import annotations

import unittest
from collections.abc import Mapping
from types import MappingProxyType
from typing import ClassVar, final

from httpx import Response
from typing_extensions import override

from market_briefing.dashboard_telegram_recovery_api import (
    ReconciliationEvidenceResponse,
    ReconciliationPreviewResponse,
    RecoveryPreviewResponse,
)
from tests.dashboard_telegram_recovery_dashboard_fixture import app, backend
from tests.dashboard_telegram_recovery_http_types import (
    RecoveryHttpTestClient,
    recovery_test_client,
)
from tests.dashboard_telegram_recovery_route_support import IAP_HEADERS
from tests.telegram_recovery_dashboard_fixture_support import FIXTURE_CSRF
from tests.telegram_recovery_dashboard_status_fixtures import (
    ACTION_CASE,
    RECONCILIATION_CASE,
)

API_PREFIX = "/operations/telegram-recovery"
UI_PREFIX = "/operations/telegram-recovery-console"


@final
class TelegramRecoveryDashboardFixtureTests(unittest.TestCase):
    """Shared TestClient intentionally preserves the CSRF cookie within each flow."""

    client: ClassVar[RecoveryHttpTestClient] = recovery_test_client(app)
    headers: ClassVar[Mapping[str, str]] = MappingProxyType(
        {
            **IAP_HEADERS,
            "Content-Type": "application/json",
            "X-CSRF-Token": FIXTURE_CSRF,
        }
    )

    @override
    def setUp(self) -> None:
        backend.reset()
        authorized = self.client.get(UI_PREFIX, headers=IAP_HEADERS)
        self.assertEqual(authorized.status_code, 200)

    def post_json(self, path: str, body: str) -> Response:
        return self.client.post(path, content=body, headers=self.headers)

    def test_stale_duplicate_and_success_have_one_exact_transport_call(self) -> None:
        # Given
        preview = self.post_json(f"{API_PREFIX}/{ACTION_CASE}/request", "{}")
        token = RecoveryPreviewResponse.model_validate_json(
            preview.content
        ).confirmation_token
        backend.stale_next = True

        # When
        stale = self.post_json(
            f"{API_PREFIX}/{ACTION_CASE}/confirm",
            '{"confirmation_token":"' + token + '"}',
        )
        fresh_preview = self.post_json(
            f"{API_PREFIX}/{ACTION_CASE}/request",
            "{}",
        )
        fresh_token = RecoveryPreviewResponse.model_validate_json(
            fresh_preview.content
        ).confirmation_token
        recovered = self.post_json(
            f"{API_PREFIX}/{ACTION_CASE}/confirm",
            '{"confirmation_token":"' + fresh_token + '"}',
        )
        duplicate = self.post_json(
            f"{API_PREFIX}/{ACTION_CASE}/confirm",
            '{"confirmation_token":"' + fresh_token + '"}',
        )

        # Then
        self.assertEqual(
            (stale.status_code, recovered.status_code, duplicate.status_code),
            (410, 200, 410),
        )
        self.assertEqual(backend.ledger.telegram, 1)
        self.assertEqual(backend.ledger.confirm, 3)

    def test_reconciliation_is_positive_only_and_never_calls_transport(self) -> None:
        # Given
        evidence_response = self.client.get(
            f"{API_PREFIX}/{RECONCILIATION_CASE}/reconciliation/evidence",
            headers=IAP_HEADERS,
        )
        evidence = ReconciliationEvidenceResponse.model_validate_json(
            evidence_response.content
        ).evidence_reference
        if evidence is None:
            raise AssertionError("fixture must expose evidence")
        reference = evidence.model_dump_json()
        preview = self.post_json(
            f"{API_PREFIX}/{RECONCILIATION_CASE}/reconciliation/preview",
            '{"evidence_reference":' + reference + "}",
        )
        token = ReconciliationPreviewResponse.model_validate_json(
            preview.content
        ).confirmation_token

        # When
        invalid = self.post_json(
            f"{API_PREFIX}/{RECONCILIATION_CASE}/reconciliation/confirm",
            '{"confirmation_token":"' + token + '","telegram_message_id":0}',
        )
        valid = self.post_json(
            f"{API_PREFIX}/{RECONCILIATION_CASE}/reconciliation/confirm",
            '{"confirmation_token":"'
            + token
            + '","evidence_reference":'
            + reference
            + "}",
        )

        # Then
        self.assertEqual((invalid.status_code, valid.status_code), (422, 200))
        self.assertEqual(backend.ledger.telegram, 0)
        self.assertEqual(backend.ledger.reconciliation_confirm, 1)

    def test_outage_fails_without_preview_confirm_or_transport_calls(self) -> None:
        # Given
        backend.outage = True

        # When
        response = self.client.get(UI_PREFIX, headers=IAP_HEADERS)

        # Then
        self.assertEqual(response.status_code, 503)
        self.assertEqual(backend.ledger.preview, 0)
        self.assertEqual(backend.ledger.confirm, 0)
        self.assertEqual(backend.ledger.telegram, 0)


if __name__ == "__main__":
    _ = unittest.main()
