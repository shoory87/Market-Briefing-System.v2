from __future__ import annotations

from http.cookies import SimpleCookie
import re
import unittest

from fastapi.testclient import TestClient

from market_briefing.subscriber_core_app import create_subscriber_core_app
from market_briefing.subscriber_core_client import CoreClientError, SubscriberCoreHttpClient
from market_briefing.subscriber_web_app import SubscriberWebServices, create_subscriber_web_app
from tests.test_subscriber_core import services as core_services
from tests.test_subscriber_web import APP, FakeCore


_INVITE_CSRF_COOKIE = "__Host-msn_subscriber_invite_csrf"
_SESSION_COOKIE = "__Host-msn_subscriber_session"
_SESSION_CSRF_COOKIE = "__Host-msn_subscriber_csrf"
_ORIGIN = f"https://{APP}"


def _web(core: FakeCore) -> TestClient:
    return TestClient(
        create_subscriber_web_app(
            SubscriberWebServices(core=core, app_host=APP, https_enabled=True)
        ),
        base_url=_ORIGIN,
    )


def _csrf_from_page(web: TestClient, path: str, cookie_name: str) -> str:
    page = web.get(path)
    match = re.search(r'name="csrf_token" value="([^"]+)"', page.text)
    if match is None:
        raise AssertionError("CSRF token was not rendered")
    parsed = SimpleCookie()
    parsed.load(page.headers["set-cookie"])
    csrf_cookie = parsed[cookie_name]
    assert csrf_cookie["secure"]
    assert csrf_cookie["httponly"]
    assert csrf_cookie["samesite"].lower() == "strict"
    assert csrf_cookie["path"] == "/"
    assert csrf_cookie.value == match.group(1)
    return match.group(1)


def _exchange(web: TestClient, csrf: str, *, origin: str = _ORIGIN):
    return web.post(
        "/auth/exchange",
        headers={"origin": origin},
        data={
            "csrf_token": csrf,
            "token": "invite-secret",
            "consent_version": "v1",
        },
        follow_redirects=False,
    )


class CurrentSessionCore(FakeCore):
    def __init__(self, *, available: bool = True) -> None:
        super().__init__()
        self.available = available
        self.active = True

    def revoke_current_session(self, *, session_cookie: str) -> None:
        self.calls.append(("revoke_current", session_cookie))
        if not self.available:
            raise CoreClientError("core_unavailable")
        if session_cookie != "session-secret":
            raise CoreClientError("core_unavailable")
        self.active = False


class SubscriberAuthSecurityTests(unittest.TestCase):
    def test_exchange_rejects_malicious_origin_before_core_when_page_csrf_is_valid(self) -> None:
        # Given
        core = FakeCore()
        web = _web(core)
        csrf = _csrf_from_page(web, "/auth/invite", _INVITE_CSRF_COOKIE)

        # When
        response = _exchange(web, csrf, origin="https://evil.example")

        # Then
        self.assertEqual(response.status_code, 403)
        self.assertEqual(core.calls, [])
        self.assertNotIn(_SESSION_COOKIE, response.headers.get("set-cookie", ""))

    def test_exchange_rejects_missing_page_csrf_before_core(self) -> None:
        # Given
        core = FakeCore()
        web = _web(core)
        web.get("/auth/invite")

        # When
        response = web.post(
            "/auth/exchange",
            headers={"origin": _ORIGIN},
            data={"token": "invite-secret", "consent_version": "v1"},
            follow_redirects=False,
        )

        # Then
        self.assertEqual(response.status_code, 403)
        self.assertEqual(core.calls, [])
        self.assertNotIn(_SESSION_COOKIE, response.headers.get("set-cookie", ""))

    def test_exchange_rejects_invalid_page_csrf_before_core(self) -> None:
        # Given
        core = FakeCore()
        web = _web(core)
        _csrf_from_page(web, "/auth/invite", _INVITE_CSRF_COOKIE)

        # When
        response = _exchange(web, "invalid-csrf-token-with-sufficient-length")

        # Then
        self.assertEqual(response.status_code, 403)
        self.assertEqual(core.calls, [])
        self.assertNotIn(_SESSION_COOKIE, response.headers.get("set-cookie", ""))

    def test_exchange_installs_session_once_for_same_origin_page_bound_csrf(self) -> None:
        # Given
        core = FakeCore()
        web = _web(core)
        csrf = _csrf_from_page(web, "/auth/invite", _INVITE_CSRF_COOKIE)

        # When
        response = _exchange(web, csrf)

        # Then
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["location"], "/app")
        self.assertEqual(core.calls, [("exchange", ("invite-secret", "v1"))])
        self.assertEqual(web.cookies.get(_SESSION_COOKIE), "session-secret")
        self.assertIsNone(web.cookies.get(_INVITE_CSRF_COOKIE))
        self.assertNotIn("invite-secret", response.headers["location"])

    def test_exchange_rejects_replayed_page_csrf_before_second_core_call(self) -> None:
        # Given
        core = FakeCore()
        web = _web(core)
        csrf = _csrf_from_page(web, "/auth/invite", _INVITE_CSRF_COOKIE)
        first = _exchange(web, csrf)
        self.assertEqual(first.status_code, 303)

        # When
        replay = _exchange(web, csrf)

        # Then
        self.assertEqual(replay.status_code, 403)
        self.assertEqual(core.calls, [("exchange", ("invite-secret", "v1"))])
        self.assertNotIn(_SESSION_COOKIE, replay.headers.get("set-cookie", ""))

    def test_logout_revokes_current_core_session_before_deleting_cookie(self) -> None:
        # Given
        core = CurrentSessionCore()
        web = _web(core)
        web.cookies.set(_SESSION_COOKIE, "session-secret", domain=APP)
        csrf = _csrf_from_page(web, "/sessions", _SESSION_CSRF_COOKIE)

        # When
        response = web.post(
            "/logout",
            headers={"origin": _ORIGIN},
            data={"csrf_token": csrf},
        )

        # Then
        self.assertEqual(response.status_code, 204)
        self.assertEqual(core.calls, [("revoke_current", "session-secret")])
        self.assertFalse(core.active)
        self.assertIsNone(web.cookies.get(_SESSION_COOKIE))

    def test_logout_preserves_cookie_and_returns_expected_error_when_core_is_unavailable(self) -> None:
        # Given
        core = CurrentSessionCore(available=False)
        web = _web(core)
        web.cookies.set(_SESSION_COOKIE, "session-secret", domain=APP)
        csrf = _csrf_from_page(web, "/sessions", _SESSION_CSRF_COOKIE)

        # When
        response = web.post(
            "/logout",
            headers={"origin": _ORIGIN},
            data={"csrf_token": csrf},
        )

        # Then
        self.assertEqual(response.status_code, 404)
        self.assertEqual(core.calls, [("revoke_current", "session-secret")])
        self.assertEqual(web.cookies.get(_SESSION_COOKIE), "session-secret")
        self.assertNotIn("Max-Age=0", response.headers.get("set-cookie", ""))

    def test_logout_rejects_old_token_immediately_through_real_core_surface(self) -> None:
        # Given
        core_app = TestClient(create_subscriber_core_app(core_services()))

        class Provider:
            def id_token(self, *, audience: str) -> str:
                return "web"

        class Transport:
            def __init__(self) -> None:
                self.paths: list[tuple[str, str]] = []

            def request(self, *, method, url, headers, json=None):
                path = url.removeprefix("https://core.internal")
                self.paths.append((method, path))
                return core_app.request(method, path, headers=headers, json=json)

        transport = Transport()
        core = SubscriberCoreHttpClient(
            base_url="https://core.internal",
            audience="core-audience",
            token_provider=Provider(),
            transport=transport,
        )
        web = TestClient(
            create_subscriber_web_app(
                SubscriberWebServices(core=core, app_host=APP, https_enabled=True)
            ),
            base_url=_ORIGIN,
        )
        admin = {"X-Core-Caller": "admin"}
        core_app.post(
            "/core/subscribers",
            headers=admin,
            json={
                "subscriber_id": "sub-1",
                "display_label": "A",
                "access_expires_at": "2026-08-06T00:00:00+00:00",
            },
        )
        invite_token = core_app.post(
            "/core/subscribers/sub-1/invites",
            headers=admin,
            json={"idempotency_key": "logout-security"},
        ).json()["invite_token"]
        invite_csrf = _csrf_from_page(web, "/auth/invite", _INVITE_CSRF_COOKIE)
        exchanged = web.post(
            "/auth/exchange",
            headers={"origin": _ORIGIN},
            data={
                "csrf_token": invite_csrf,
                "token": invite_token,
                "consent_version": "v1",
            },
            follow_redirects=False,
        )
        self.assertEqual(exchanged.status_code, 303)
        old_token = web.cookies.get(_SESSION_COOKIE)
        session_csrf = _csrf_from_page(web, "/sessions", _SESSION_CSRF_COOKIE)

        # When
        logged_out = web.post(
            "/logout",
            headers={"origin": _ORIGIN},
            data={"csrf_token": session_csrf},
        )

        # Then
        self.assertEqual(logged_out.status_code, 204)
        self.assertIn(("POST", "/core/sessions/revoke"), transport.paths)
        rejected = core_app.get(
            "/core/reports/release-1",
            headers={"X-Core-Caller": "web", "X-Core-Session": old_token},
        )
        self.assertEqual(rejected.status_code, 404)
        self.assertIsNone(web.cookies.get(_SESSION_COOKIE))


if __name__ == "__main__":
    unittest.main()
