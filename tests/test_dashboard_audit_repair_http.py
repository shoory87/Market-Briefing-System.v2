from __future__ import annotations

import unittest
from collections.abc import Mapping
from typing import Protocol

from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response

from market_briefing.dashboard_telegram_recovery_audit_repair_routes import (
    AuditRepairCandidateResponse,
    AuditRepairConfirmResponse,
    AuditRepairPreviewResponse,
)
from market_briefing.dashboard_telegram_recovery_routes import (
    DashboardTelegramRecoveryRouteContext,
    register_dashboard_telegram_recovery_routes,
)
from market_briefing.telegram_recovery_audit_repair_candidate import (
    TelegramRecoveryAuditRepairCandidateService,
)
from market_briefing.telegram_recovery_audit_repair_models import AuditRepairControls
from market_briefing.telegram_recovery_audit_repair_service import (
    TelegramRecoveryAuditRepairService,
)
from tests.dashboard_telegram_recovery_candidate_support import (
    FakeReconciliationCandidate,
)
from tests.dashboard_telegram_recovery_route_support import IAP_HEADERS
from tests.telegram_recovery_audit_repair_support import (
    CASE_ID,
    NOW,
    TOKEN,
    MemoryAuditRepairBackend,
    MemoryEventStore,
    MemoryIntentStore,
    MemoryReceiptStore,
)
from tests.telegram_recovery_dashboard_fixture_support import (
    FIXTURE_CSRF,
    FixtureCoordinator,
    FixtureIdentityVerifier,
    FixtureReconciliation,
    FixtureRecoveryBackend,
)

_PREFIX = f"/operations/telegram-recovery/{CASE_ID}/audit-repair"


class _HttpClient(Protocol):
    def get(self, url: str, *, headers: Mapping[str, str]) -> Response: ...
    def post(
        self,
        url: str,
        *,
        headers: Mapping[str, str],
        json: Mapping[str, str],
    ) -> Response: ...


def _get(client: _HttpClient, url: str, headers: Mapping[str, str]) -> Response:
    return client.get(url, headers=headers)


def _post(
    client: _HttpClient,
    url: str,
    headers: Mapping[str, str],
    body: Mapping[str, str],
) -> Response:
    return client.post(url, headers=headers, json=body)


class DashboardAuditRepairHttpTests(unittest.TestCase):
    def test_iap_csrf_preview_confirm_and_zero_send_flow(self) -> None:
        # Given
        repair_backend = MemoryAuditRepairBackend()
        recovery_backend = FixtureRecoveryBackend()
        candidates = TelegramRecoveryAuditRepairCandidateService(repair_backend)
        service = TelegramRecoveryAuditRepairService(
            candidates,
            MemoryIntentStore(repair_backend),
            MemoryEventStore(repair_backend),
            MemoryReceiptStore(repair_backend),
            AuditRepairControls(lambda: NOW, lambda: TOKEN),
        )
        app = FastAPI()
        register_dashboard_telegram_recovery_routes(
            app,
            DashboardTelegramRecoveryRouteContext(
                enabled=True,
                iap_audience="fixture-audience",
                identity_verifier=FixtureIdentityVerifier(recovery_backend.ledger),
                status_reader=recovery_backend,
                preview_authority=recovery_backend,
                coordinator=FixtureCoordinator(recovery_backend),
                reconciliation_candidate=FakeReconciliationCandidate(),
                reconciliation_preview=recovery_backend,
                reconciliation=FixtureReconciliation(recovery_backend),
                audit_repair_candidates=candidates,
                audit_repair=service,
                clock=lambda: NOW,
                csrf_token=FIXTURE_CSRF,
                secure_cookies=False,
            ),
        )
        client = TestClient(app)

        # When
        unauthorized = _get(client, _PREFIX, {"Accept": "application/json"})
        candidate_response = _get(client, _PREFIX, IAP_HEADERS)
        candidate = AuditRepairCandidateResponse.model_validate_json(
            candidate_response.content
        )
        forbidden = _post(
            client,
            _PREFIX + "/preview",
            IAP_HEADERS,
            {"candidate_reference": candidate.candidate_reference},
        )
        headers = {**IAP_HEADERS, "X-CSRF-Token": FIXTURE_CSRF}
        stale = _post(
            client,
            _PREFIX + "/preview",
            headers,
            {"candidate_reference": "f" * 64},
        )
        preview_response = _post(
            client,
            _PREFIX + "/preview",
            headers,
            {"candidate_reference": candidate.candidate_reference},
        )
        preview = AuditRepairPreviewResponse.model_validate_json(
            preview_response.content
        )
        confirm_response = _post(
            client,
            _PREFIX + "/confirm",
            headers,
            {
                "candidate_reference": candidate.candidate_reference,
                "confirmation_token": preview.confirmation_token,
            },
        )
        confirmed = AuditRepairConfirmResponse.model_validate_json(
            confirm_response.content
        )

        # Then
        self.assertEqual(unauthorized.status_code, 401)
        self.assertEqual(candidate_response.status_code, 200)
        self.assertEqual(forbidden.status_code, 403)
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(preview_response.status_code, 200)
        self.assertEqual(confirm_response.status_code, 200)
        self.assertEqual(confirmed.status, "REPAIRED")
        self.assertFalse(confirmed.telegram_call_performed)
        self.assertEqual(recovery_backend.ledger.telegram, 0)
        self.assertEqual(len(repair_backend.receipts), 1)
