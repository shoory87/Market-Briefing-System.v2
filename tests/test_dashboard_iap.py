from __future__ import annotations

from datetime import date
import re
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from market_briefing.dashboard_app import DashboardActionServices, create_dashboard_app
from market_briefing.dashboard_dry_run import DashboardDryRunCoordinator
from market_briefing.dashboard_iap import (
    DashboardIapError,
    GoogleIapIdentityVerifier,
    IapIdentity,
)
from market_briefing.dashboard_repository import DashboardSnapshot
from tests.test_dashboard_app import FakeDashboardReader
from tests.test_dashboard_app_actions import FakeAuditStore, FakeLauncher, _catalog


class FakeIapVerifier:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.calls: list[tuple[str, str]] = []

    def verify(self, token: str, audience: str) -> IapIdentity:
        self.calls.append((token, audience))
        if self.fail:
            raise DashboardIapError(code="invalid_iap_assertion")
        return IapIdentity(subject="user-123", email="operator@example.com")


def _client(verifier: FakeIapVerifier) -> tuple[TestClient, FakeLauncher]:
    launcher = FakeLauncher()
    services = DashboardActionServices(
        catalog=_catalog(),
        coordinator=DashboardDryRunCoordinator(FakeAuditStore(), launcher),
        identity_verifier=verifier,
    )
    reader = FakeDashboardReader(
        DashboardSnapshot(date_kst=date(2026, 7, 21), runs=(), issues=())
    )
    return TestClient(create_dashboard_app(reader, services)), launcher


class DashboardIapTests(unittest.TestCase):
    def test_google_verifier_parses_signed_claims_for_expected_audience(self) -> None:
        audience = (
            "/projects/492797937833/locations/asia-northeast3/"
            "services/market-briefing-dashboard"
        )
        claims = {
            "sub": "user-123",
            "email": "operator@example.com",
            "iss": "https://cloud.google.com/iap",
            "aud": audience,
        }
        with patch(
            "market_briefing.dashboard_iap.id_token.verify_token",
            return_value=claims,
        ) as verify_token:
            identity = GoogleIapIdentityVerifier().verify("signed-token", audience)

        self.assertEqual(identity.email, "operator@example.com")
        self.assertEqual(identity.subject, "user-123")
        self.assertEqual(verify_token.call_args.kwargs["audience"], audience)

    def test_google_verifier_rejects_unexpected_issuer(self) -> None:
        claims = {
            "sub": "user-123",
            "email": "operator@example.com",
            "iss": "https://issuer.example",
            "aud": "expected-audience",
        }
        with patch(
            "market_briefing.dashboard_iap.id_token.verify_token",
            return_value=claims,
        ):
            with self.assertRaisesRegex(DashboardIapError, "invalid_iap_assertion"):
                GoogleIapIdentityVerifier().verify(
                    "signed-token",
                    "expected-audience",
                )

    def test_cloud_post_accepts_verified_signed_iap_assertion(self) -> None:
        verifier = FakeIapVerifier()
        with patch.dict(
            "os.environ",
            {
                "APP_ENV": "cloud",
                "DASHBOARD_IAP_AUDIENCE": (
                    "/projects/492797937833/locations/asia-northeast3/"
                    "services/market-briefing-dashboard"
                ),
            },
        ):
            client, launcher = _client(verifier)
            page = client.get("/actions?date_kst=2026-07-21")
            csrf = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)

            response = client.post(
                "/actions/dry-run",
                data={
                    "csrf_token": csrf,
                    "date_kst": "2026-07-21",
                    "briefing_type": "closing_briefing",
                    "mode": "sample",
                },
                headers={
                    "Cookie": f"msn_dashboard_csrf={csrf}",
                    "X-Goog-IAP-JWT-Assertion": "signed-token",
                    "X-Goog-Authenticated-User-Email": (
                        "accounts.google.com:operator@example.com"
                    ),
                },
                follow_redirects=False,
            )

        self.assertEqual(response.status_code, 303)
        self.assertEqual(len(launcher.plans), 1)
        self.assertEqual(len(verifier.calls), 1)

    def test_cloud_post_rejects_unsigned_email_header(self) -> None:
        verifier = FakeIapVerifier()
        with patch.dict(
            "os.environ",
            {"APP_ENV": "cloud", "DASHBOARD_IAP_AUDIENCE": "expected-audience"},
        ):
            client, launcher = _client(verifier)
            page = client.get("/actions?date_kst=2026-07-21")
            csrf = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)

            response = client.post(
                "/actions/dry-run",
                data={
                    "csrf_token": csrf,
                    "date_kst": "2026-07-21",
                    "briefing_type": "closing_briefing",
                    "mode": "sample",
                },
                headers={
                    "Cookie": f"msn_dashboard_csrf={csrf}",
                    "X-Goog-Authenticated-User-Email": (
                        "accounts.google.com:operator@example.com"
                    ),
                },
            )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(launcher.plans, [])
        self.assertEqual(verifier.calls, [])

    def test_cloud_post_rejects_invalid_signed_assertion(self) -> None:
        verifier = FakeIapVerifier(fail=True)
        with patch.dict(
            "os.environ",
            {"APP_ENV": "cloud", "DASHBOARD_IAP_AUDIENCE": "expected-audience"},
        ):
            client, launcher = _client(verifier)
            page = client.get("/actions?date_kst=2026-07-21")
            csrf = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)

            response = client.post(
                "/actions/dry-run",
                data={
                    "csrf_token": csrf,
                    "date_kst": "2026-07-21",
                    "briefing_type": "closing_briefing",
                    "mode": "sample",
                },
                headers={
                    "Cookie": f"msn_dashboard_csrf={csrf}",
                    "X-Goog-IAP-JWT-Assertion": "invalid-token",
                },
            )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(launcher.plans, [])


if __name__ == "__main__":
    unittest.main()
