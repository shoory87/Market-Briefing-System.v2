from __future__ import annotations

from html.parser import HTMLParser
import re
import unittest

from tests.test_subscriber_web import APP, PUBLIC, FakeCore, ReaderPayload, _identity, client


class _DocumentParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tags: list[tuple[str, dict[str, str]]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append((tag, {key: value or "" for key, value in attrs}))


class SubscriberSeoAccessibilityTests(unittest.TestCase):
    def request(self, web, path, host, **kwargs):
        return web.get(path, headers={"host": host}, **kwargs)

    def test_public_teaser_has_approved_seo_metadata_and_landmarks_only(self):
        web, core = client()
        response = self.request(web, "/briefings/weekly/2026-08-01", PUBLIC)
        self.assertEqual(response.status_code, 200)
        document = _DocumentParser()
        document.feed(response.text)
        tags = {tag for tag, _attrs in document.tags}
        self.assertIn(("html", {"lang": "ko"}), document.tags)
        self.assertTrue(any(tag == "title" for tag, _attrs in document.tags))
        self.assertTrue({"header", "nav", "main", "footer"}.issubset(tags))
        self.assertTrue(any(attrs.get("rel") == "canonical" for tag, attrs in document.tags if tag == "link"))
        self.assertIn('"@type":"Article"', response.text)
        for expected in ("Approved title", "Approved summary", "2026-08-01", "투자 조언이 아닙니다"):
            self.assertIn(expected, response.text)
        for forbidden in ("content_hash", "QA_PASS", "manifest", "object_path", "session_id", "buy now", "target price"):
            self.assertNotIn(forbidden, response.text)
        self.assertEqual((core.network_calls, core.gcp_calls, core.telegram_calls, core.email_calls, core.payment_calls), (0, 0, 0, 0, 0))

    def test_protected_views_are_private_accessibly_labeled_and_do_not_leak_public_metadata(self):
        web, _ = client()
        cookie = {"__Host-msn_subscriber_session": "session-secret"}
        for path in ("/app", "/reports/release-1", "/sessions", "/activity", "/auth/invite"):
            response = self.request(web, path, APP, cookies=cookie)
            self.assertEqual(response.status_code, 200, path)
            self.assertEqual(response.headers["cache-control"], "private, no-store")
            self.assertEqual(response.headers["x-robots-tag"], "noindex, nofollow, noarchive")
            self.assertNotIn('rel="canonical"', response.text)
            self.assertIn('href="#main-content"', response.text)
            self.assertIn('aria-live=', response.text)
        reader = self.request(web, "/reports/release-1", APP, cookies=cookie)
        self.assertIn("HTML로 읽기", reader.text)
        self.assertIn("PDF 다운로드", reader.text)
        self.assertNotIn("content_hash", reader.text)

    def test_public_robots_sitemap_and_accessibility_assets_are_present(self):
        web, _ = client()
        robots = self.request(web, "/robots.txt", PUBLIC)
        sitemap = self.request(web, "/sitemap.xml", PUBLIC)
        css = self.request(web, "/static/subscriber.css", PUBLIC)
        cover = self.request(web, "/static/brand-cover.svg", PUBLIC)
        self.assertIn("Allow: /briefings", robots.text)
        self.assertIn("briefings/weekly/2026-08-01", sitemap.text)
        self.assertIn(":focus-visible", css.text)
        self.assertIn("@media (prefers-reduced-motion: reduce)", css.text)
        self.assertIn("min-height: 44px", css.text)
        self.assertIn("<svg", cover.text)

    def test_invite_script_uses_fragment_then_clears_it(self):
        web, _ = client()
        response = self.request(web, "/auth/invite", APP)
        script = self.request(web, "/static/subscriber_auth.js", APP)
        self.assertIn("subscriber_auth.js", response.text)
        self.assertIn("history.replaceState", script.text)
        self.assertIn("location.hash", script.text)
        self.assertNotIn("invite-secret", response.text)

    def test_reader_sanitizes_hostile_core_markup_before_rendering(self):
        class HostileCore(FakeCore):
            def read_report(self, *, session_cookie, public_version_id):
                html = '<script>alert(1)</script><p onclick="steal()">safe</p><a href="javascript:steal()">bad</a><img src="data:text/html,boom">'
                return ReaderPayload(
                    public_version_id=public_version_id,
                    identity=_identity("html", html.encode("utf-8")),
                    html=html,
                )
        web, _ = client(HostileCore())
        response = self.request(web, "/reports/release-1", APP, cookies={"__Host-msn_subscriber_session": "session-secret"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("safe", response.text)
        for unsafe in ("<script", "onclick", "javascript:", "data:text/html"):
            self.assertNotIn(unsafe, response.text)

    def test_sitemap_uses_only_typed_recent_public_entries_and_escapes_xml(self):
        core = FakeCore()
        weekly = core.load_public_teaser(issue_id="weekly-2026-08-01")
        monthly = weekly.model_copy(update={"issue_id": "monthly-2026-08", "briefing_type": "monthly_strategy_report"})
        core.load_public_sitemap = lambda: (weekly, monthly)
        web, _ = client(core)
        response = self.request(web, "/sitemap.xml", PUBLIC)
        self.assertEqual(response.status_code, 200)
        self.assertIn("/briefings/weekly/2026-08-01", response.text)
        self.assertIn("/briefings/monthly/2026-08", response.text)
        self.assertNotIn("withdrawn", response.text)

    def test_invite_page_has_no_token_form_control_after_script_initialization_contract(self):
        web, _ = client()
        response = self.request(web, "/auth/invite", APP)
        script = self.request(web, "/static/subscriber_auth.js", APP)
        self.assertNotIn('name="token"', response.text)
        self.assertIn("fetch", script.text)
        self.assertIn("FormData", script.text)
        self.assertIn("token = null", script.text)

    def test_generic_web_failures_use_safe_semantic_error_document(self):
        web, _ = client()
        response = self.request(web, "/reports/missing", APP, cookies={"__Host-msn_subscriber_session": "session-secret"})
        self.assertEqual(response.status_code, 404)
        self.assertIn('lang="ko"', response.text)
        self.assertIn('href="#main-content"', response.text)
        self.assertIn('aria-live=', response.text)
        self.assertNotIn("missing", response.text)

    def test_typed_withdrawn_reader_outcome_uses_410_withdrawn_shell(self):
        class WithdrawnCore(FakeCore):
            def read_report(self, *, session_cookie, public_version_id):
                return ReaderPayload(public_version_id=public_version_id, withdrawn=True)
        web, _ = client(WithdrawnCore())
        response = self.request(web, "/reports/release-1", APP, cookies={"__Host-msn_subscriber_session": "session-secret"})
        self.assertEqual(response.status_code, 410)
        self.assertIn('lang="ko"', response.text)
        self.assertIn('href="#main-content"', response.text)
        self.assertNotIn("release-1", response.text)

    def test_malformed_app_query_uses_semantic_error_shell_without_reflection(self):
        web, _ = client()
        response = self.request(web, "/app?page=not-an-int", APP, cookies={"__Host-msn_subscriber_session": "session-secret"})
        self.assertEqual(response.status_code, 400)
        self.assertIn('lang="ko"', response.text)
        self.assertIn('href="#main-content"', response.text)
        self.assertNotIn("not-an-int", response.text)

    def test_cover_metadata_is_present_only_for_approved_cover_url(self):
        web, _ = client()
        response = self.request(web, "/briefings/weekly/2026-08-01", PUBLIC)
        self.assertIn('property="og:image" content="/cover.svg"', response.text)
        self.assertIn('name="twitter:image" content="/cover.svg"', response.text)

    def test_css_declares_measurable_focus_contrast_and_44px_targets(self):
        web, _ = client()
        css = self.request(web, "/static/subscriber.css", PUBLIC).text
        self.assertRegex(css, r"a, button, input, select \{ min-height: 44px")
        light = re.search(r":focus-visible \{ outline: 3px solid (#[0-9a-f]{6})", css)
        dark = re.search(r"outline-color: (#[0-9a-f]{6})", css)
        self.assertIsNotNone(light); self.assertIsNotNone(dark)
        self.assertGreaterEqual(_contrast(light.group(1), "#ffffff"), 3)
        self.assertGreaterEqual(_contrast(dark.group(1), "#0f172a"), 3)


def _contrast(first: str, second: str) -> float:
    def luminance(value: str) -> float:
        channels = [int(value[index:index + 2], 16) / 255 for index in (1, 3, 5)]
        linear = [channel / 12.92 if channel <= .04045 else ((channel + .055) / 1.055) ** 2.4 for channel in channels]
        return .2126 * linear[0] + .7152 * linear[1] + .0722 * linear[2]
    left, right = luminance(first), luminance(second)
    return (max(left, right) + .05) / (min(left, right) + .05)
