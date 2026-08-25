from __future__ import annotations

import unittest
from collections.abc import Mapping
from typing import Protocol

from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response

from market_briefing.dashboard_telegram_recovery_routes import (
    DashboardTelegramRecoveryRouteContext,
    register_dashboard_telegram_recovery_routes,
)


class _HttpGetter(Protocol):
    def get(self, url: str, *, headers: Mapping[str, str]) -> Response: ...


def _get(client: _HttpGetter, url: str) -> Response:
    return client.get(url, headers={"Accept": "application/json"})


class DashboardAuditRepairRouteTests(unittest.TestCase):
    def test_candidate_route_is_shipped_when_repair_authority_is_unavailable(
        self,
    ) -> None:
        # Given
        app = FastAPI()
        register_dashboard_telegram_recovery_routes(
            app,
            DashboardTelegramRecoveryRouteContext.disabled(),
        )

        # When
        response = _get(
            TestClient(app),
            "/operations/telegram-recovery/case-1/audit-repair",
        )

        # Then
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"error": "recovery_unavailable"})
