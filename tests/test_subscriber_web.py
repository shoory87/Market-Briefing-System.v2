from __future__ import annotations

import base64
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
from types import SimpleNamespace
import unittest

from fastapi.testclient import TestClient

from market_briefing.subscriber_web_app import SubscriberWebServices, create_subscriber_web_app
from market_briefing.subscriber_web_routes import LibraryPage, PublicTeaser, ReaderPayload, SessionCookie
from market_briefing.subscriber_asset_contract import SubscriberAssetMetadata
from market_briefing.subscriber_core_client import PdfPayload
from market_briefing.subscriber_core_client import CoreClientError, SubscriberCoreHttpClient
from market_briefing.subscriber_core_app import create_subscriber_core_app
from market_briefing.subscriber_readiness import not_ready_readiness
from tests.test_subscriber_core import services as core_services


NOW = datetime(2026, 8, 1, tzinfo=timezone.utc)
PUBLIC = "briefings.example.com"
APP = "app.briefings.example.com"


def _identity(
    asset_id: str,
    payload: bytes,
    *,
    public_version_id: str = "release-1",
    title: str = "Approved title",
    disclosure: str = "Not investment advice",
) -> SubscriberAssetMetadata:
    return SubscriberAssetMetadata(
        issue_id="weekly-2026-08-01",
        public_version_id=public_version_id,
        release_state="PUBLISHED",
        asset_id=asset_id,
        mime_type="text/html; charset=utf-8" if asset_id == "html" else "application/pdf",
        checksum=hashlib.sha256(payload).hexdigest(),
        content_length=len(payload),
        filename=f"{public_version_id}.{asset_id}",
        title=title,
        disclosure=disclosure,
    )


class FakeCore:
    def __init__(self):
        self.calls: list[tuple[str, object]] = []
        self.network_calls = self.gcp_calls = self.telegram_calls = self.email_calls = self.payment_calls = 0

    def exchange_invite(self, *, token, consent_version):
        self.calls.append(("exchange", (token, consent_version)))
        if token != "invite-secret": raise ValueError("invalid")
        return SessionCookie("session-secret", NOW + timedelta(days=30))

    def load_public_teaser(self, *, issue_id):
        self.calls.append(("teaser", issue_id))
        return PublicTeaser(issue_id=issue_id, public_version_id="release-1", title="Approved title", summary="Approved summary", briefing_type="weekly_strategy_report", date_kst=date(2026, 8, 1), cover_url="/cover.svg")

    def load_public_sitemap(self):
        return (self.load_public_teaser(issue_id="weekly-2026-08-01"),)

    def load_library(self, *, session_cookie, filter):
        self.calls.append(("library", (session_cookie, filter)))
        if session_cookie != "session-secret": raise ValueError("unauthorized")
        return LibraryPage(items=(self.load_public_teaser(issue_id="weekly-2026-08-01"),), page=filter.page, has_next=False)

    def read_report(self, *, session_cookie, public_version_id):
        self.calls.append(("report", (session_cookie, public_version_id)))
        if session_cookie != "session-secret" or public_version_id != "release-1": raise ValueError("not_found")
        html = "<main>verified report</main>"
        return ReaderPayload(
            public_version_id="release-1",
            identity=_identity("html", html.encode("utf-8")),
            html=html,
        )

    def read_pdf(self, *, session_cookie, public_version_id):
        self.calls.append(("pdf", (session_cookie, public_version_id)))
        if session_cookie != "session-secret" or public_version_id != "release-1": raise ValueError("not_found")
        payload = b"%PDF-safe"
        return PdfPayload(
            public_version_id="release-1",
            identity=_identity("pdf", payload),
            payload=payload,
        )

    def load_sessions(self, *, session_cookie):
        if session_cookie != "session-secret": raise ValueError("unauthorized")
        return ({"session_id": "current", "created_at": "2026-08-01T00:00:00Z"},)

    def revoke_session(self, *, session_cookie, session_id):
        if session_cookie != "session-secret" or session_id != "current": raise ValueError("not_found")
        self.calls.append(("revoke", (session_cookie, session_id)))

    def revoke_current_session(self, *, session_cookie):
        if session_cookie != "session-secret": raise ValueError("not_found")
        self.calls.append(("revoke_current", session_cookie))

    def load_activity(self, *, session_cookie):
        if session_cookie != "session-secret": raise ValueError("unauthorized")
        return ({"action": "access_authorized"},)


def client(core: FakeCore | None = None, *, rate_limiter=None, readiness=None):
    core = core or FakeCore()
    services = {"core": core, "public_host": PUBLIC, "app_host": APP, "https_enabled": True}
    if rate_limiter is not None:
        services["rate_limiter"] = rate_limiter
    if readiness is not None:
        services["readiness"] = readiness
    return TestClient(create_subscriber_web_app(SubscriberWebServices(**services))), core


class SubscriberWebTests(unittest.TestCase):
    def request(self, client, method, path, host=PUBLIC, **kwargs):
        return client.request(method, path, headers={"host": host}, **kwargs)

    def test_public_host_exposes_teaser_but_not_app(self):
        web, _ = client()
        teaser = self.request(web, "GET", "/briefings/weekly/2026-08-01")
        self.assertEqual(teaser.status_code, 200)
        self.assertIn("Approved title", teaser.text)
        self.assertNotIn("verified report", teaser.text)
        self.assertEqual(self.request(web, "GET", "/app").status_code, 404)

    def test_readyz_returns_503_without_exposing_dependency_details(self):
        web, _ = client(readiness=lambda: not_ready_readiness("firestore", "secret_manager"))

        response = self.request(web, "GET", "/readyz")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.json(),
            {"status": "not_ready", "failed_checks": ["firestore", "secret_manager"]},
        )

    def test_app_host_rejects_teaser_and_unexpected_host_is_safe(self):
        web, _ = client()
        self.assertEqual(self.request(web, "GET", "/briefings", APP).status_code, 404)
        response = self.request(web, "GET", "/", "evil.example")
        self.assertEqual(response.status_code, 400)
        self.assertNotIn("evil.example", response.text)

    def test_fragment_invite_and_clean_cookie_exchange(self):
        web, core = client()
        invite = self.request(web, "GET", "/auth/invite", APP)
        self.assertEqual(invite.status_code, 200)
        self.assertIn("subscriber_auth.js", invite.text)
        self.assertNotIn("invite-secret", invite.text)
        csrf = re.search(r'name="csrf_token" value="([^"]+)"', invite.text).group(1)
        exchanged = web.post("/auth/exchange", headers={"host": APP, "origin": f"https://{APP}"}, cookies={"__Host-msn_subscriber_invite_csrf": csrf}, data={"csrf_token": csrf, "token": "invite-secret", "consent_version": "v1"}, follow_redirects=False)
        self.assertEqual(exchanged.status_code, 303)
        self.assertEqual(exchanged.headers["location"], "/app")
        self.assertNotIn("invite-secret", exchanged.headers["location"])
        cookie = exchanged.headers["set-cookie"]
        for value in ("__Host-msn_subscriber_session=", "Secure", "HttpOnly", "SameSite=strict", "Path=/", "Max-Age="):
            self.assertIn(value, cookie)
        self.assertEqual(core.calls[0], ("exchange", ("invite-secret", "v1")))

    def test_dashboard_generated_invite_url_executes_shipped_fragment_exchange(self):
        from tests.test_dashboard_subscriber_routes import (
            FakeCore as DashboardFakeCore,
            NOW as DASHBOARD_NOW,
            _client as dashboard_client,
            _csrf as dashboard_csrf,
            _headers as dashboard_headers,
        )

        dashboard = dashboard_client(DashboardFakeCore())
        csrf = dashboard_csrf(dashboard, "/subscribers")
        rendered = dashboard.post(
            "/subscribers/invites",
            data={
                "csrf_token": csrf,
                "label": "Pilot subscriber",
                "expires_at": (DASHBOARD_NOW + timedelta(hours=1)).isoformat(),
            },
            headers=dashboard_headers(),
        )
        invite_url = re.search(
            r'id="invite-link-value" value="([^"]+)"', rendered.text
        ).group(1)
        self.assertEqual(
            invite_url,
            "https://subscriber.example/auth/invite#t=invite-safe-id.raw-secret",
        )

        node = shutil.which("node")
        if node is None:
            # Explicit non-browser fallback: exercise the documented fragment and
            # Web exchange route without claiming that JavaScript executed.
            from urllib.parse import parse_qs, urlsplit

            token = parse_qs(urlsplit(invite_url).fragment, strict_parsing=True)["t"][0]
            class ExactInviteCore(FakeCore):
                def exchange_invite(self, *, token, consent_version):
                    self.calls.append(("exchange", (token, consent_version)))
                    if token != "invite-safe-id.raw-secret":
                        raise ValueError("invalid")
                    return SessionCookie("session-secret", NOW + timedelta(days=30))
            web, core = client(ExactInviteCore())
            invite_page = self.request(web, "GET", "/auth/invite", APP)
            invite_csrf = re.search(
                r'name="csrf_token" value="([^"]+)"', invite_page.text
            ).group(1)
            response = web.post(
                "/auth/exchange",
                headers={"host": APP, "origin": f"https://{APP}"},
                cookies={"__Host-msn_subscriber_invite_csrf": invite_csrf},
                data={
                    "csrf_token": invite_csrf,
                    "token": token,
                    "consent_version": "v1",
                },
                follow_redirects=False,
            )
            self.assertEqual(response.status_code, 303)
            self.assertEqual(core.calls, [("exchange", (token, "v1"))])
            return

        script_path = (
            Path(__file__).resolve().parent.parent
            / "market_briefing"
            / "subscriber_static"
            / "subscriber_auth.js"
        )
        harness = r"""
const [scriptPath, inviteUrl] = process.argv.slice(1);
const parsed = new URL(inviteUrl);
const events = [];
let submitHandler;
const form = {
  action: '/auth/exchange',
  addEventListener(type, handler) {
    if (type === 'submit') submitHandler = handler;
  },
};
global.document = { querySelector: selector => selector === '#invite' ? form : null };
global.location = {
  hash: parsed.hash,
  pathname: parsed.pathname,
  search: parsed.search,
  href: parsed.href,
  origin: parsed.origin,
  replace: value => events.push(['replace', value]),
};
global.history = {
  replaceState(_state, _title, value) {
    events.push(['replaceState', value]);
    global.location.hash = '';
  },
};
global.FormData = class {
  constructor(_form) { this.values = {}; }
  set(key, value) { this.values[key] = value; }
};
global.fetch = async (url, options) => {
  events.push(['fetch', url, options.body.values.token, options.credentials, options.redirect ?? null]);
  if (options.redirect === 'manual') {
    return { type: 'opaqueredirect', status: 0, redirected: false, url: '' };
  }
  return { type: 'basic', status: 200, ok: true, redirected: true, url: 'https://subscriber.example/app' };
};
require(scriptPath);
if (!submitHandler) throw new Error('submit handler missing');
const immediate = { hash: global.location.hash, events: [...events] };
(async () => {
  await submitHandler({ preventDefault() {} });
  await submitHandler({ preventDefault() {} });
  process.stdout.write(JSON.stringify({ immediate, events }));
})().catch(error => { process.stderr.write(String(error)); process.exit(1); });
"""
        completed = subprocess.run(
            [node, "-e", harness, str(script_path), invite_url],
            check=True,
            capture_output=True,
            text=True,
        )
        observed = json.loads(completed.stdout)
        self.assertEqual(observed["immediate"]["hash"], "")
        self.assertEqual(
            observed["immediate"]["events"],
            [["replaceState", "/auth/invite"]],
        )
        fetches = [event for event in observed["events"] if event[0] == "fetch"]
        self.assertEqual(
            fetches[0],
            [
                "fetch",
                "/auth/exchange",
                "invite-safe-id.raw-secret",
                "same-origin",
                None,
            ],
        )
        self.assertIsNone(fetches[1][2])
        self.assertEqual(observed["events"][-1], ["replace", "/app"])

    def test_protected_reads_need_app_host_cookie_and_generic_failures(self):
        web, core = client()
        self.assertEqual(self.request(web, "GET", "/reports/release-1", APP).status_code, 404)
        response = self.request(web, "GET", "/reports/missing", APP, cookies={"__Host-msn_subscriber_session": "session-secret"})
        self.assertEqual(response.status_code, 404)
        self.assertNotIn("missing", response.text)
        report = self.request(web, "GET", "/reports/release-1", APP, cookies={"__Host-msn_subscriber_session": "session-secret"})
        self.assertEqual(report.status_code, 200)
        self.assertIn("verified report", report.text)
        self.assertTrue(any(name == "report" for name, _ in core.calls))

    def test_pdf_filename_is_safe_and_exact_core_bytes_are_returned(self):
        web, _ = client()
        response = self.request(web, "GET", "/reports/release-1/pdf", APP, cookies={"__Host-msn_subscriber_session": "session-secret"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"%PDF-safe")
        self.assertEqual(response.headers["content-type"], "application/pdf")
        self.assertIn('filename="release-1.pdf"', response.headers["content-disposition"])
        self.assertNotIn("..", response.headers["content-disposition"])

    def test_library_validation_and_fake_has_no_external_calls(self):
        web, core = client()
        bad = self.request(web, "GET", "/app?page=0", APP, cookies={"__Host-msn_subscriber_session": "session-secret"})
        self.assertEqual(bad.status_code, 400)
        good = self.request(web, "GET", "/app?kind=weekly&page=1&query=market", APP, cookies={"__Host-msn_subscriber_session": "session-secret"})
        self.assertEqual(good.status_code, 200)
        self.assertEqual((core.network_calls, core.gcp_calls, core.telegram_calls, core.email_calls, core.payment_calls), (0, 0, 0, 0, 0))

    def test_core_service_token_is_distinct_from_browser_session(self):
        class Provider:
            def id_token(self, *, audience):
                self.audience = audience
                return "service-id-token"
        class Response:
            status_code = 200
            content = b"%PDF"
            headers = {
                "content-type": "application/pdf",
                "X-Subscriber-Asset-Metadata": _asset_metadata_header(
                    asset_id="pdf",
                    public_version_id="release-1",
                    payload=b"%PDF",
                ),
            }
            def json(self): return {}
        class Transport:
            def request(self, **kwargs):
                self.kwargs = kwargs
                return Response()
        provider, transport = Provider(), Transport()
        core = SubscriberCoreHttpClient(base_url="https://core.internal", audience="core-audience", token_provider=provider, transport=transport)
        result = core.read_pdf(session_cookie="browser-session", public_version_id="release-1")
        self.assertEqual(result.payload, b"%PDF")
        self.assertEqual(provider.audience, "core-audience")
        self.assertEqual(transport.kwargs["headers"]["X-Core-Caller"], "service-id-token")
        self.assertEqual(transport.kwargs["headers"]["Authorization"], "Bearer service-id-token")
        self.assertEqual(transport.kwargs["headers"]["X-Core-Session"], "browser-session")
        self.assertNotEqual(transport.kwargs["headers"]["X-Core-Caller"], transport.kwargs["headers"]["X-Core-Session"])

    def test_core_client_readiness_parses_only_bounded_status(self):
        class Provider:
            def id_token(self, *, audience):
                return "service-id-token"

        class Response:
            status_code = 200
            content = b""
            headers = {}

            def json(self):
                return {"status": "ok", "failed_checks": []}

        class Transport:
            def request(self, **kwargs):
                return Response()

        core = SubscriberCoreHttpClient(
            base_url="https://core.internal",
            audience="core-audience",
            token_provider=Provider(),
            transport=Transport(),
        )

        readiness = core.check_readiness()

        self.assertTrue(readiness.ready)
        self.assertEqual(readiness.failed_checks, ())

    def test_core_client_readiness_maps_core_failure_categories(self):
        class Provider:
            def id_token(self, *, audience):
                return "service-id-token"

        class Response:
            status_code = 503
            content = b""
            headers = {}

            def json(self):
                return {"status": "not_ready", "failed_checks": ["secret_manager", "secret_manager"]}

        class Transport:
            def request(self, **kwargs):
                return Response()

        core = SubscriberCoreHttpClient(
            base_url="https://core.internal",
            audience="core-audience",
            token_provider=Provider(),
            transport=Transport(),
        )

        readiness = core.check_readiness()

        self.assertFalse(readiness.ready)
        self.assertEqual(readiness.failed_checks, ("secret_manager",))

    def test_in_process_core_transport_exchanges_cookie_and_parses_typed_payloads(self):
        core_app = TestClient(create_subscriber_core_app(core_services()))
        class Provider:
            def id_token(self, *, audience): return "web"
        class Transport:
            def request(self, *, method, url, headers, json=None):
                self.last_url = url
                path = url.removeprefix("https://core.internal")
                return core_app.request(method, path, headers=headers, json=json)
        admin_headers = {"X-Core-Caller": "admin"}
        self.assertEqual(core_app.post("/core/subscribers", headers=admin_headers, json={"subscriber_id": "sub-1", "display_label": "A", "access_expires_at": "2026-08-06T00:00:00+00:00"}).status_code, 201)
        invite = core_app.post("/core/subscribers/sub-1/invites", headers=admin_headers, json={"idempotency_key": "wire-invite"}).json()["invite_token"]
        transport = Transport()
        http_core = SubscriberCoreHttpClient(base_url="https://core.internal", audience="core-audience", token_provider=Provider(), transport=transport)
        session = http_core.exchange_invite(token=invite, consent_version="v1")
        self.assertTrue(session.value)
        self.assertGreater(session.expires_at, NOW)
        teaser = http_core.load_public_teaser(issue_id="weekly-2026-08-01")
        self.assertEqual(teaser.public_version_id, "release-1")
        filters = __import__("market_briefing.subscriber_web_routes", fromlist=["LibraryFilter"]).LibraryFilter
        library = http_core.load_library(session_cookie=session.value, filter=filters(kind="weekly", page=1, query="Approved"))
        self.assertEqual(library.page, 1)
        self.assertEqual(library.items[0].briefing_type, "weekly_strategy_report")
        reader = http_core.read_report(
            session_cookie=session.value, public_version_id="release-1"
        )
        self.assertEqual(reader.title, "Approved")
        self.assertEqual(reader.disclosure, "Disclosure")
        self.assertEqual(
            reader.identity.checksum,
            hashlib.sha256(reader.html.encode("utf-8")).hexdigest(),
        )
        pdf = http_core.read_pdf(
            session_cookie=session.value, public_version_id="release-1"
        )
        self.assertEqual(pdf.filename, "release-1.pdf")
        self.assertEqual(
            pdf.checksum,
            hashlib.sha256(pdf.payload).hexdigest(),
        )
        http_core.load_library(session_cookie=session.value, filter=filters(kind="weekly", page=1, query="Approved & value"))
        self.assertIn("query=Approved+%26+value", transport.last_url)
        second_invite = core_app.post("/core/subscribers/sub-1/invites", headers=admin_headers, json={"idempotency_key": "wire-invite-2"}).json()["invite_token"]
        second_session = http_core.exchange_invite(token=second_invite, consent_version="v1")
        sessions = http_core.load_sessions(session_cookie=session.value)
        self.assertEqual(len(sessions), 2)
        http_core.revoke_session(session_cookie=session.value, session_id=second_session.value.split(".", 1)[0])
        self.assertEqual(len(http_core.load_sessions(session_cookie=session.value)), 1)
        self.assertEqual(core_app.post("/core/subscribers", headers=admin_headers, json={"subscriber_id": "sub-2", "display_label": "B", "access_expires_at": "2026-08-06T00:00:00+00:00"}).status_code, 201)
        foreign_invite = core_app.post("/core/subscribers/sub-2/invites", headers=admin_headers, json={"idempotency_key": "wire-invite-3"}).json()["invite_token"]
        foreign_session = http_core.exchange_invite(token=foreign_invite, consent_version="v1")
        with self.assertRaises(CoreClientError):
            http_core.revoke_session(session_cookie=session.value, session_id=foreign_session.value.split(".", 1)[0])

    def test_malformed_core_payload_becomes_generic_web_safe_failure(self):
        class Provider:
            def id_token(self, *, audience): return "service-id-token"
        class Response:
            status_code = 200
            content = b"{}"
            headers = {}
            def json(self): return {"title": "incomplete"}
        class Transport:
            def request(self, **kwargs): return Response()
        core = SubscriberCoreHttpClient(base_url="https://core.internal", audience="core-audience", token_provider=Provider(), transport=Transport())
        with self.assertRaises(CoreClientError) as raised:
            core.load_public_teaser(issue_id="weekly-2026-08-01")
        self.assertNotIn("incomplete", str(raised.exception))

    def test_http_client_rejects_cross_version_and_digest_mismatches_for_html_and_pdf(self):
        class Provider:
            def id_token(self, *, audience): return "service-id-token"
        class Response:
            status_code = 200
            def __init__(self, *, content, asset_id, metadata_version, declared_payload):
                self.content = content
                mime = "text/html; charset=utf-8" if asset_id == "html" else "application/pdf"
                self.headers = {
                    "content-type": mime,
                    "x-subscriber-asset-metadata": _asset_metadata_header(
                        asset_id=asset_id,
                        public_version_id=metadata_version,
                        payload=declared_payload,
                    ),
                }
            def json(self): return {}
        class Transport:
            def __init__(self, response): self.response = response
            def request(self, **_kwargs): return self.response

        cases = (
            (
                "html",
                Response(
                    content=b"<p>tampered</p>",
                    asset_id="html",
                    metadata_version="release-1",
                    declared_payload=b"<p>approved</p>",
                ),
            ),
            (
                "pdf",
                Response(
                    content=b"%PDF-approved",
                    asset_id="pdf",
                    metadata_version="other-release",
                    declared_payload=b"%PDF-approved",
                ),
            ),
        )
        for asset_id, response in cases:
            core = SubscriberCoreHttpClient(
                base_url="https://core.internal",
                audience="core-audience",
                token_provider=Provider(),
                transport=Transport(response),
            )
            with self.assertRaises(CoreClientError):
                if asset_id == "html":
                    core.read_report(session_cookie="browser-session", public_version_id="release-1")
                else:
                    core.read_pdf(session_cookie="browser-session", public_version_id="release-1")

    def test_web_handoff_recomputes_html_and_pdf_payload_digests(self):
        approved_html = b"<main>approved</main>"
        approved_pdf = b"%PDF-approved"
        class MismatchCore(FakeCore):
            def read_report(self, *, session_cookie, public_version_id):
                return SimpleNamespace(
                    issue_id="weekly-2026-08-01",
                    public_version_id="release-1",
                    release_state="PUBLISHED",
                    asset_id="html",
                    mime_type="text/html; charset=utf-8",
                    checksum=hashlib.sha256(approved_html).hexdigest(),
                    content_length=len(approved_html),
                    filename="release-1.html",
                    title="Approved title",
                    html="<main>tampered</main>",
                    disclosure="Not investment advice",
                    withdrawn=False,
                )
            def read_pdf(self, *, session_cookie, public_version_id):
                return SimpleNamespace(
                    issue_id="weekly-2026-08-01",
                    public_version_id="release-1",
                    release_state="PUBLISHED",
                    asset_id="pdf",
                    mime_type="application/pdf",
                    checksum=hashlib.sha256(approved_pdf).hexdigest(),
                    content_length=len(approved_pdf),
                    filename="release-1.pdf",
                    payload=b"%PDF-tampered",
                    disclosure="Not investment advice",
                    withdrawn=False,
                )
        web, _ = client(MismatchCore())
        cookie = {"__Host-msn_subscriber_session": "session-secret"}
        for path in ("/reports/release-1", "/reports/release-1/pdf"):
            response = self.request(web, "GET", path, APP, cookies=cookie)
            self.assertEqual(response.status_code, 404)
            self.assertNotIn(b"tampered", response.content)

    def test_web_preserves_bounded_core_rate_limit_response(self):
        class LimitedCore(FakeCore):
            def read_pdf(self, *, session_cookie, public_version_id):
                raise CoreClientError("rate_limited", status_code=429, retry_after=17)
        web, _ = client(LimitedCore())
        response = self.request(
            web,
            "GET",
            "/reports/release-1/pdf",
            APP,
            cookies={"__Host-msn_subscriber_session": "session-secret"},
        )
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.headers["retry-after"], "17")
        self.assertNotIn("release-1", response.text)

    def test_exchange_rejects_invalid_past_and_over_limit_expiry_metadata(self):
        class Provider:
            def id_token(self, *, audience): return "service-id-token"
        class Response:
            status_code = 200
            content = b"{}"
            headers = {"set-cookie": "__Host-msn_subscriber_session=raw-session-opaque-secret; Secure; HttpOnly; Path=/"}
            def __init__(self, expires): self._expires = expires
            def json(self): return {"session_expires_at": self._expires}
        class Transport:
            def __init__(self, expires): self.expires = expires
            def request(self, **kwargs): return Response(self.expires)
        for expiry in ("not-a-date", "2026-08-31T00:00:00", (NOW - timedelta(seconds=1)).isoformat(), (NOW + timedelta(days=30, seconds=1)).isoformat()):
            core = SubscriberCoreHttpClient(base_url="https://core.internal", audience="core-audience", token_provider=Provider(), transport=Transport(expiry), clock=lambda: NOW)
            with self.assertRaises(CoreClientError) as raised: core.exchange_invite(token="invite-secret", consent_version="v1")
            self.assertNotIn("raw-session-opaque-secret", str(raised.exception))


def _asset_metadata_header(
    *, asset_id: str, public_version_id: str, payload: bytes
) -> str:
    mime = "text/html; charset=utf-8" if asset_id == "html" else "application/pdf"
    metadata = {
        "asset_id": asset_id,
        "checksum": hashlib.sha256(payload).hexdigest(),
        "content_length": len(payload),
        "disclosure": "Disclosure",
        "filename": f"{public_version_id}.{asset_id}",
        "issue_id": "weekly-2026-08-01",
        "mime_type": mime,
        "public_version_id": public_version_id,
        "release_state": "PUBLISHED",
        "title": "Approved",
    }
    raw = json.dumps(
        metadata,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
