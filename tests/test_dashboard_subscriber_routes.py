from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import re
import unittest

from fastapi.testclient import TestClient

from market_briefing.dashboard_app import create_dashboard_app
from market_briefing.dashboard_iap import DashboardIapError, IapIdentity
from market_briefing.dashboard_repository import DashboardSnapshot
from market_briefing.dashboard_subscriber_client import OneTimeInvite, PublishPreview
from market_briefing.dashboard_subscriber_routes import DashboardSubscriberRouteContext


NOW = datetime(2026, 8, 2, 9, 0, tzinfo=UTC)


class EmptyReader:
    def load_date(self, _date):
        return DashboardSnapshot(date_kst=_date, runs=(), issues=())


class FakeVerifier:
    def __init__(self, *, fail: bool = False, identity: IapIdentity | None = None) -> None:
        self.fail = fail
        self.identity = identity or IapIdentity("operator-1", "operator@example.com")

    def verify(self, token: str, audience: str) -> IapIdentity:
        if self.fail or token != "verified-assertion" or audience != "dashboard-audience":
            raise DashboardIapError("invalid_iap_assertion")
        return self.identity


@dataclass(frozen=True)
class FakeRelease:
    issue_id: str
    public_version_id: str
    content_hash: str
    approval_id: str
    state: str
    published_at: datetime | None = None
    withdrawn_at: datetime | None = None
    replacement_version_id: str | None = None


class FakeCore:
    def __init__(self) -> None:
        self.invites: list[tuple[str, str, datetime, str]] = []
        self.publishes: list[tuple[str, str, IapIdentity]] = []
        self.published_by_idempotency_key: dict[tuple[str, str], FakeRelease] = {}
        self.withdrawals: list[tuple[str, str, IapIdentity]] = []
        self.withdrawn_versions: set[str] = set()
        self.fail = False
        self.audit_pending = False
        self.network_calls = self.gcp_calls = self.telegram_calls = 0
        self.email_calls = self.payment_calls = 0

    def get_publish_preview(self, *, approval_id: str, actor: IapIdentity) -> PublishPreview:
        if self.fail or approval_id != "approval-1":
            raise RuntimeError("core preview failure")
        return PublishPreview(approval_id, "weekly-2026-08-02", "weekly_strategy_report", "2026-08-02", "a" * 64, "b" * 64, "c" * 64)

    def create_subscriber_invite(self, *, label: str, expires_at: datetime, actor: IapIdentity) -> OneTimeInvite:
        if self.fail:
            raise RuntimeError("core raw-secret: should never render")
        invite = OneTimeInvite("invite-safe-id", label, expires_at, "https://subscriber.example/auth/invite#t=invite-safe-id.raw-secret")
        self.invites.append((invite.invite_id, label, expires_at, "redacted"))
        return invite

    def publish_release(self, *, approval_id: str, idempotency_key: str, actor: IapIdentity) -> FakeRelease:
        if self.fail:
            raise RuntimeError("core token failure")
        found = self.published_by_idempotency_key.get((approval_id, idempotency_key))
        if found is not None:
            return found
        self.publishes.append((approval_id, idempotency_key, actor))
        release = FakeRelease("weekly-2026-08-02", "release-v1", "a" * 64, approval_id, "AUDIT_PENDING" if self.audit_pending else "PUBLISHED", published_at=NOW)
        self.published_by_idempotency_key[(approval_id, idempotency_key)] = release
        return release

    def withdraw_release(self, *, public_version_id: str, reason_code: str, actor: IapIdentity) -> FakeRelease:
        if self.fail or public_version_id in self.withdrawn_versions:
            raise RuntimeError("core token failure")
        self.withdrawn_versions.add(public_version_id)
        self.withdrawals.append((public_version_id, reason_code, actor))
        return FakeRelease("weekly-2026-08-02", public_version_id, "a" * 64, "approval-1", "WITHDRAWN", withdrawn_at=NOW)


def _client(core: FakeCore, verifier: FakeVerifier | None = None) -> TestClient:
    context = DashboardSubscriberRouteContext(
        client=core,
        identity_verifier=verifier or FakeVerifier(),
        iap_audience="dashboard-audience",
        now=lambda: NOW,
    )
    return TestClient(create_dashboard_app(EmptyReader(), subscriber_routes=context))


def _headers() -> dict[str, str]:
    return {"X-Goog-IAP-JWT-Assertion": "verified-assertion", "X-Goog-Authenticated-User-Email": "accounts.google.com:operator@example.com"}


def _csrf(client: TestClient, path: str) -> str:
    page = client.get(path, headers=_headers())
    return re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)


class DashboardSubscriberRouteTests(unittest.TestCase):
    def test_controls_are_unavailable_without_injected_core(self) -> None:
        app = create_dashboard_app(EmptyReader())
        self.assertNotIn("/subscribers", {route.path for route in app.routes})
        self.assertNotIn("/releases", {route.path for route in app.routes})

    def test_invite_displays_raw_link_once_and_does_not_persist_it(self) -> None:
        core = FakeCore(); client = _client(core)
        csrf = _csrf(client, "/subscribers")
        response = client.post("/subscribers/invites", data={"csrf_token": csrf, "label": "Pilot subscriber", "expires_at": (NOW + timedelta(hours=24)).isoformat()}, headers=_headers())
        self.assertEqual(response.status_code, 200)
        self.assertIn("invite-safe-id.raw-secret", response.text)
        self.assertIn('data-copy-target="invite-link-value"', response.text)
        self.assertEqual(core.invites[0][3], "redacted")
        self.assertNotIn("raw-secret", repr(core.invites))
        later = client.get("/subscribers", headers=_headers())
        self.assertNotIn("raw-secret", later.text)

    def test_invite_rejects_missing_or_out_of_window_expiry(self) -> None:
        core = FakeCore(); client = _client(core)
        csrf = _csrf(client, "/subscribers")
        for expiry in (NOW + timedelta(hours=24, seconds=1), NOW - timedelta(seconds=1)):
            response = client.post("/subscribers/invites", data={"csrf_token": csrf, "label": "Pilot", "expires_at": expiry.isoformat()}, headers=_headers())
            self.assertEqual(response.status_code, 400)
        self.assertEqual(core.invites, [])

    def test_invite_accepts_dashboard_datetime_local_as_kst(self) -> None:
        core = FakeCore(); client = _client(core)
        csrf = _csrf(client, "/subscribers")
        response = client.post("/subscribers/invites", data={"csrf_token": csrf, "label": "Pilot", "expires_at": "2026-08-03T09:00"}, headers=_headers())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(core.invites[0][2].utcoffset(), timedelta(hours=9))

    def test_iap_missing_invalid_and_mismatched_actors_are_rejected(self) -> None:
        core = FakeCore(); client = _client(core)
        self.assertEqual(client.get("/subscribers").status_code, 401)
        self.assertEqual(_client(core, FakeVerifier(fail=True)).get("/subscribers", headers=_headers()).status_code, 403)
        bad = client.get("/subscribers", headers={**_headers(), "X-Goog-Authenticated-User-Email": "accounts.google.com:other@example.com"})
        self.assertEqual(bad.status_code, 403)
        self.assertNotIn("operator@example.com", bad.text)

    def test_publish_requires_exact_hash_confirmation_and_single_explicit_action(self) -> None:
        core = FakeCore(); client = _client(core)
        csrf = _csrf(client, "/releases?approval_id=approval-1")
        rejected = client.post("/releases/publish", data={"csrf_token": csrf, "approval_id": "approval-1", "confirm_hash": "d" * 64, "idempotency_key": "idempotency-1", "confirm_publish": "yes"}, headers=_headers())
        self.assertEqual(rejected.status_code, 400)
        accepted = client.post("/releases/publish", data={"csrf_token": csrf, "approval_id": "approval-1", "confirm_hash": "a" * 64, "idempotency_key": "idempotency-1", "confirm_publish": "yes"}, headers=_headers())
        self.assertEqual(accepted.status_code, 200)
        self.assertEqual(len(core.publishes), 1)
        self.assertEqual(core.publishes[0][2].email, "operator@example.com")
        replay = client.post("/releases/publish", data={"csrf_token": csrf, "approval_id": "approval-1", "confirm_hash": "a" * 64, "idempotency_key": "idempotency-1", "confirm_publish": "yes"}, headers=_headers())
        self.assertEqual(replay.status_code, 403)
        self.assertEqual(len(core.publishes), 1)
        retry_csrf = _csrf(client, "/releases?approval_id=approval-1")
        idempotent_retry = client.post("/releases/publish", data={"csrf_token": retry_csrf, "approval_id": "approval-1", "confirm_hash": "a" * 64, "idempotency_key": "idempotency-1", "confirm_publish": "yes"}, headers=_headers())
        self.assertEqual(idempotent_retry.status_code, 200)
        self.assertIn("PUBLISHED", idempotent_retry.text)
        self.assertEqual(len(core.publishes), 1)

    def test_withdrawal_requires_reason_confirmation_and_core_failure_is_safe(self) -> None:
        core = FakeCore(); client = _client(core)
        csrf = _csrf(client, "/releases")
        rejected = client.post("/releases/withdraw", data={"csrf_token": csrf, "public_version_id": "release-v1", "reason_code": "", "confirm_withdraw": "yes"}, headers=_headers())
        self.assertEqual(rejected.status_code, 400)
        malformed_csrf = _csrf(client, "/releases")
        malformed = client.post("/releases/withdraw", data={"csrf_token": malformed_csrf, "public_version_id": "release-v1", "reason_code": "bad reason!", "confirm_withdraw": "yes"}, headers=_headers())
        self.assertEqual(malformed.status_code, 400)
        accepted = client.post("/releases/withdraw", data={"csrf_token": malformed_csrf, "public_version_id": "release-v1", "reason_code": "CORRECTION", "confirm_withdraw": "yes"}, headers=_headers())
        self.assertEqual(accepted.status_code, 200)
        self.assertEqual(len(core.withdrawals), 1)
        repeat_csrf = _csrf(client, "/releases")
        repeat = client.post("/releases/withdraw", data={"csrf_token": repeat_csrf, "public_version_id": "release-v1", "reason_code": "CORRECTION", "confirm_withdraw": "yes"}, headers=_headers())
        self.assertEqual(repeat.status_code, 503)
        core.fail = True
        failure_csrf = _csrf(client, "/releases")
        failure = client.post("/releases/withdraw", data={"csrf_token": failure_csrf, "public_version_id": "release-v2", "reason_code": "CORRECTION", "confirm_withdraw": "yes"}, headers=_headers())
        self.assertEqual(failure.status_code, 503)
        self.assertNotIn("token failure", failure.text)
        self.assertEqual((core.network_calls, core.gcp_calls, core.telegram_calls, core.email_calls, core.payment_calls), (0, 0, 0, 0, 0))

    def test_csrf_is_per_page_and_rotates_after_mutation(self) -> None:
        core = FakeCore(); client = _client(core)
        first = _csrf(client, "/subscribers")
        second = _csrf(client, "/subscribers")
        self.assertNotEqual(first, second)
        mismatch = client.post("/subscribers/invites", data={"csrf_token": first, "label": "Pilot", "expires_at": (NOW + timedelta(hours=1)).isoformat()}, headers=_headers())
        self.assertEqual(mismatch.status_code, 403)
        created = client.post("/subscribers/invites", data={"csrf_token": second, "label": "Pilot", "expires_at": (NOW + timedelta(hours=1)).isoformat()}, headers=_headers())
        self.assertEqual(created.status_code, 200)
        replay = client.post("/subscribers/invites", data={"csrf_token": second, "label": "Pilot", "expires_at": (NOW + timedelta(hours=1)).isoformat()}, headers=_headers())
        self.assertEqual(replay.status_code, 403)

    def test_publish_renders_core_audit_pending_without_exception_detail(self) -> None:
        core = FakeCore(); core.audit_pending = True; client = _client(core)
        csrf = _csrf(client, "/releases?approval_id=approval-1")
        response = client.post("/releases/publish", data={"csrf_token": csrf, "approval_id": "approval-1", "confirm_hash": "a" * 64, "idempotency_key": "idempotency-pending", "confirm_publish": "yes"}, headers=_headers())
        self.assertEqual(response.status_code, 200)
        self.assertIn("AUDIT_PENDING", response.text)
        self.assertNotIn("core preview failure", response.text)


if __name__ == "__main__":
    unittest.main()
