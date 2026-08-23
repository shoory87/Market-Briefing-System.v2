"""Deterministic in-process Subscriber Web/Core smoke with fake-only state."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any

from fastapi.testclient import TestClient

from .subscriber_core_app import create_subscriber_core_app
from .subscriber_core_app import InMemoryLifecycleOutcomeStore, SubscriberCoreServices, VerifiedAsset, VerifiedCaller, VerifiedRelease
from .subscriber_local_store import LocalSubscriberStateStore
from .subscriber_web_app import SubscriberWebServices, create_subscriber_web_app
from .subscriber_web_routes import LibraryPage, PublicTeaser, ReaderPayload, SessionCookie
from .subscriber_core_client import PdfPayload
from .subscriber_asset_contract import SubscriberAssetMetadata


PUBLIC_HOST = "briefings.example.com"
APP_HOST = "app.briefings.example.com"
NOW = datetime(2026, 8, 1, tzinfo=timezone.utc)


@dataclass
class SmokeCounters:
    gcp_mutation_count: int = 0
    external_publication_count: int = 0
    telegram_api_call_count: int = 0
    email_api_call_count: int = 0
    payment_api_call_count: int = 0


class FakeCoreClient:
    """Local Core facade: no credential, socket, or external transport exists."""

    def __init__(self, counters: SmokeCounters) -> None:
        self.counters = counters

    @staticmethod
    def teaser() -> PublicTeaser:
        return PublicTeaser(issue_id="weekly-2026-08-01", public_version_id="release-1", title="Approved briefing", summary="Approved public summary", briefing_type="weekly_strategy_report", date_kst=date(2026, 8, 1), cover_url="/static/brand-cover.svg")

    def exchange_invite(self, *, token: str, consent_version: str) -> SessionCookie:
        if token != "local-invite" or consent_version != "v1": raise ValueError("invalid")
        return SessionCookie("local-session", NOW + timedelta(days=30))

    def load_public_teaser(self, *, issue_id: str) -> PublicTeaser:
        if issue_id != "weekly-2026-08-01": raise ValueError("missing")
        return self.teaser()

    def load_public_sitemap(self) -> tuple[PublicTeaser, ...]: return (self.teaser(),)
    def load_library(self, *, session_cookie: str, filter: Any) -> LibraryPage:
        if session_cookie != "local-session": raise ValueError("unauthorized")
        return LibraryPage(items=(self.teaser(),), page=filter.page, has_next=False)
    def read_report(self, *, session_cookie: str, public_version_id: str) -> ReaderPayload:
        if session_cookie != "local-session" or public_version_id != "release-1": raise ValueError("missing")
        html = "<main>verified local content</main>"
        return ReaderPayload(
            public_version_id="release-1",
            identity=_asset_metadata("html", html.encode("utf-8")),
            html=html,
        )
    def read_pdf(self, *, session_cookie: str, public_version_id: str) -> PdfPayload:
        if session_cookie != "local-session" or public_version_id != "release-1": raise ValueError("missing")
        payload = b"%PDF-local"
        return PdfPayload(
            public_version_id="release-1",
            identity=_asset_metadata("pdf", payload),
            payload=payload,
        )
    def load_sessions(self, *, session_cookie: str) -> tuple[dict[str, Any], ...]: return () if session_cookie != "local-session" else ({"session_id": "local"},)
    def revoke_session(self, *, session_cookie: str, session_id: str) -> None:
        if session_cookie != "local-session" or session_id != "local": raise ValueError("missing")
    def revoke_current_session(self, *, session_cookie: str) -> None:
        if session_cookie != "local-session": raise ValueError("missing")
    def load_activity(self, *, session_cookie: str) -> tuple[dict[str, Any], ...]: return () if session_cookie != "local-session" else ({"action": "access_authorized"},)


class _KeyRing:
    def current(self): return ("smoke-key", b"x" * 32)
    def verify_keys(self): return (("smoke-key", b"x" * 32),)


class _CallerVerifier:
    def verify(self, value: str | None):
        if value == "smoke-web": return VerifiedCaller("subscriber_web", "smoke-web", "subscriber-core", "subscriber-web-runtime", NOW + timedelta(hours=1))
        return None


class _Audit:
    def append_create_only(self, _event): pass
    def activity_for_subscriber(self, *, subscriber_id, now, limit): return ()


class _ReadState:
    def is_read(self, **_kwargs): return False
    def mark_read(self, **_kwargs): pass


class _Publication:
    @staticmethod
    def _release(version: str = "release-1") -> VerifiedRelease:
        import hashlib
        return VerifiedRelease("weekly-2026-08-01", version, NOW.date(), "PUBLISHED", "Approved briefing", "2026-08-01", "Approved public summary", "/static/brand-cover.svg", "Investment information, not advice.", hashlib.sha256(b"<main>verified local content</main>").hexdigest(), hashlib.sha256(b"%PDF-local").hexdigest())
    def current(self, issue_id, _now): return self._release() if issue_id == "weekly-2026-08-01" else None
    def recent(self, _now, _limit): return (self._release(),)
    def get(self, version, _now): return self._release(version) if version == "release-1" else None
    def read_verified_asset(self, release, asset_id):
        import hashlib
        payload = b"<main>verified local content</main>" if asset_id == "html" else b"%PDF-local"
        return VerifiedAsset(release.public_version_id, asset_id, "text/html; charset=utf-8" if asset_id == "html" else "application/pdf", hashlib.sha256(payload).hexdigest(), payload)
    def publish(self, **_kwargs): raise RuntimeError("not_used")
    def withdraw(self, **_kwargs): raise RuntimeError("not_used")


def _asset_metadata(asset_id: str, payload: bytes) -> SubscriberAssetMetadata:
    import hashlib
    return SubscriberAssetMetadata(
        issue_id="weekly-2026-08-01",
        public_version_id="release-1",
        release_state="PUBLISHED",
        asset_id=asset_id,
        mime_type="text/html; charset=utf-8" if asset_id == "html" else "application/pdf",
        checksum=hashlib.sha256(payload).hexdigest(),
        content_length=len(payload),
        filename=f"release-1.{asset_id}",
        title="Approved briefing",
        disclosure="Investment information, not advice.",
    )


def _core_services() -> SubscriberCoreServices:
    return SubscriberCoreServices(
        state=LocalSubscriberStateStore(clock=lambda: NOW), publication=_Publication(), audit=_Audit(), activity=_Audit(), read_state=_ReadState(),
        token_keys=_KeyRing(), caller_verifier=_CallerVerifier(), lifecycle_outcomes=InMemoryLifecycleOutcomeStore(),
        expected_audience="subscriber-core", dashboard_service_accounts=frozenset(), web_service_accounts=frozenset({"subscriber-web-runtime"}), clock=lambda: NOW,
    )


def run_smoke() -> SmokeCounters:
    """Instantiate both applications in process and exercise public/protected routes."""

    counters = SmokeCounters()
    # TestClient does not bind a network listener; every dependency is local above.
    core = TestClient(create_subscriber_core_app(_core_services()))
    web = TestClient(create_subscriber_web_app(SubscriberWebServices(core=FakeCoreClient(counters), public_host=PUBLIC_HOST, app_host=APP_HOST)))
    assert core.get("/core/public-teaser/weekly-2026-08-01", headers={"X-Core-Caller": "smoke-web"}).status_code == 200
    assert web.get("/", headers={"host": PUBLIC_HOST}).status_code == 200
    assert web.get("/app", headers={"host": APP_HOST}).status_code == 404
    protected = web.get("/reports/release-1", headers={"host": APP_HOST}, cookies={"__Host-msn_subscriber_session": "local-session"})
    assert protected.status_code == 200 and "verified local content" in protected.text
    assert all(value == 0 for value in counters.__dict__.values())
    return counters


def main() -> None:
    counters = run_smoke()
    for key, value in counters.__dict__.items(): print(f"{key}={value}")
    print("browser_tooling=fallback_in_process_testclient")


if __name__ == "__main__":
    main()
