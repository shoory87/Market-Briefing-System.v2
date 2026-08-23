from __future__ import annotations

from datetime import datetime, timedelta, timezone
from http.cookies import SimpleCookie
import re
import unittest

from tests.test_subscriber_web import APP, PUBLIC, client


class SubscriberSecurityHeadersTests(unittest.TestCase):
    def request(self, web, path, host, **kwargs):
        return web.get(path, headers={"host": host}, **kwargs)

    def test_public_and_protected_cache_robots_and_security_headers(self):
        web, _ = client()
        public = self.request(web, "/briefings/weekly/2026-08-01", PUBLIC)
        protected = self.request(web, "/app", APP, cookies={"__Host-msn_subscriber_session": "session-secret"})
        self.assertEqual(public.headers["cache-control"], "public, max-age=0, must-revalidate")
        self.assertEqual(protected.headers["cache-control"], "private, no-store")
        self.assertEqual(protected.headers["x-robots-tag"], "noindex, nofollow, noarchive")
        for response in (public, protected):
            self.assertIn("default-src 'none'", response.headers["content-security-policy"])
            self.assertEqual(response.headers["referrer-policy"], "no-referrer")
            self.assertEqual(response.headers["x-frame-options"], "DENY")
            self.assertEqual(response.headers["x-content-type-options"], "nosniff")
            self.assertIn("max-age=", response.headers["strict-transport-security"])

    def test_protected_pdf_is_no_store_noindex(self):
        web, _ = client()
        response = self.request(web, "/reports/release-1/pdf", APP, cookies={"__Host-msn_subscriber_session": "session-secret"})
        self.assertEqual(response.headers["cache-control"], "private, no-store")
        self.assertEqual(response.headers["x-robots-tag"], "noindex, nofollow, noarchive")

    def test_fragment_exchange_page_allows_only_its_first_party_script(self):
        web, _ = client()
        response = self.request(web, "/auth/invite", APP)
        csp = response.headers["content-security-policy"]
        self.assertIn("script-src 'self'", csp)
        self.assertIn("connect-src 'self'", csp)
        self.assertNotIn("sha256-", csp)
        self.assertNotRegex(csp, r"connect-src[^;]*(https?:|\*)")

    def test_cookie_authenticated_posts_require_same_origin_matching_csrf(self):
        web, core = client()
        session_cookie = {"__Host-msn_subscriber_session": "session-secret"}
        page = web.get("/sessions", headers={"host": APP}, cookies=session_cookie)
        csrf = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)
        parsed = SimpleCookie()
        parsed.load(page.headers["set-cookie"])
        csrf_cookie = parsed["__Host-msn_subscriber_csrf"]
        self.assertEqual(csrf_cookie.value, csrf)
        for attribute in ("secure", "httponly"):
            self.assertTrue(csrf_cookie[attribute])
        self.assertEqual(csrf_cookie["samesite"].lower(), "strict")
        self.assertEqual(csrf_cookie["path"], "/")
        cookies = {
            **session_cookie,
            "__Host-msn_subscriber_csrf": csrf,
        }
        same_origin = {"host": APP, "origin": f"https://{APP}"}

        missing = web.post(
            "/sessions/current/revoke",
            headers=same_origin,
            cookies=session_cookie,
            data={},
        )
        wrong = web.post(
            "/sessions/current/revoke",
            headers=same_origin,
            cookies=cookies,
            data={"csrf_token": "wrong"},
        )
        cross_origin = web.post(
            "/sessions/current/revoke",
            headers={"host": APP, "origin": "https://evil.example"},
            cookies=cookies,
            data={"csrf_token": csrf},
        )
        self.assertEqual(
            (missing.status_code, wrong.status_code, cross_origin.status_code),
            (403, 403, 403),
        )
        self.assertFalse(any(name == "revoke" for name, _value in core.calls))

        revoked = web.post(
            "/sessions/current/revoke",
            headers=same_origin,
            cookies=cookies,
            data={"csrf_token": csrf},
        )
        self.assertEqual(revoked.status_code, 204)
        self.assertEqual(core.calls[-1], ("revoke", ("session-secret", "current")))

        self.assertEqual(
            web.post("/logout", headers=same_origin, cookies=session_cookie).status_code,
            403,
        )
        logged_out = web.post(
            "/logout",
            headers=same_origin,
            cookies=cookies,
            data={"csrf_token": csrf},
        )
        self.assertEqual(logged_out.status_code, 204)
        self.assertIn("__Host-msn_subscriber_session=", logged_out.headers["set-cookie"])
        self.assertIn("Max-Age=0", logged_out.headers["set-cookie"])

    def test_typed_rate_limits_enforce_approved_windows_without_retaining_raw_keys(self):
        from market_briefing.subscriber_rate_limit import (
            APPROVED_RATE_LIMITS,
            InMemorySubscriberRateLimiter,
            RateLimitRule,
        )

        now = datetime(2026, 8, 2, tzinfo=timezone.utc)
        expected = {
            "public": (120, 60),
            "invite_exchange": (10, 600),
            "protected_html": (120, 600),
            "search": (30, 60),
            "pdf": (10, 3600),
        }
        for bucket, (maximum, window) in expected.items():
            limiter = InMemorySubscriberRateLimiter()
            rule = APPROVED_RATE_LIMITS[bucket]
            self.assertEqual((rule.max_requests, rule.window_seconds), (maximum, window))
            for _ in range(maximum):
                self.assertTrue(
                    limiter.check(
                        rule=rule,
                        subject_key="raw-session-or-ip-subject",
                        now=now,
                    ).allowed
                )
            denied = limiter.check(
                rule=rule,
                subject_key="raw-session-or-ip-subject",
                now=now,
            )
            self.assertFalse(denied.allowed)
            self.assertEqual(denied.retry_after, window)
            self.assertTrue(
                limiter.check(
                    rule=rule,
                    subject_key="raw-session-or-ip-subject",
                    now=now + timedelta(seconds=window),
                ).allowed
            )
            self.assertNotIn("raw-session-or-ip-subject", repr(limiter.__dict__))
        with self.assertRaises(ValueError):
            RateLimitRule(name="pdf", max_requests=0, window_seconds=3600)

    def test_web_public_and_invite_limits_return_bounded_429_before_core(self):
        from market_briefing.subscriber_rate_limit import RateLimitDecision

        class DenyLimiter:
            def __init__(self): self.calls = []
            def check(self, *, rule, subject_key, now):
                self.calls.append((rule.name, subject_key, now))
                return RateLimitDecision(allowed=False, retry_after=23)
        limiter = DenyLimiter()
        web, core = client(rate_limiter=limiter)
        public = web.get(
            "/briefings/weekly/2026-08-01", headers={"host": PUBLIC}
        )
        invite = web.post(
            "/auth/exchange",
            headers={"host": APP},
            data={"token": "invite-secret", "consent_version": "v1"},
        )
        self.assertEqual((public.status_code, invite.status_code), (429, 429))
        self.assertEqual((public.headers["retry-after"], invite.headers["retry-after"]), ("23", "23"))
        self.assertEqual([call[0] for call in limiter.calls], ["public", "invite_exchange"])
        self.assertEqual(core.calls, [])
