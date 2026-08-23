from __future__ import annotations

from datetime import date, datetime
import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from market_briefing.dashboard_app import create_dashboard_app
from market_briefing.dashboard_iap import DashboardIapError, IapIdentity
from market_briefing.dashboard_publication_audit import (
    DashboardPublicationAuditEvent,
    DashboardPublicationAuditServices,
)
from market_briefing.dashboard_publications import (
    DashboardPublication,
    DashboardPublicationAsset,
    DashboardPublicationError,
    DashboardPublicationIdentity,
    DashboardPublicationLoadIssue,
    DashboardPublicationSnapshot,
)
from market_briefing.dashboard_repository import DashboardSnapshot
from market_briefing.publication_models import (
    PublicationEditorial,
    PublicationSafety,
    PublicationSection,
)


PUBLICATION_PATH = (
    "/publications/2026-08-03/weekly_strategy_report/"
    "market-briefing-weekly-strategy-report-abc12/" + "c" * 64
)


class EmptyRunReader:
    def load_date(self, date_kst: date) -> DashboardSnapshot:
        return DashboardSnapshot(date_kst=date_kst, runs=(), issues=())


class FakePublicationReader:
    def __init__(self, publication: DashboardPublication) -> None:
        self.publication = publication
        self.failures: dict[str, str] = {}
        self.requested_assets: list[str] = []

    def load_date(self, date_kst: date) -> DashboardPublicationSnapshot:
        return DashboardPublicationSnapshot(
            date_kst=date_kst,
            publications=(self.publication,),
            issues=(DashboardPublicationLoadIssue("safe_fixture_issue"),),
        )

    def load_detail(
        self,
        identity: DashboardPublicationIdentity,
    ) -> DashboardPublication:
        if identity != self.publication.identity:
            raise DashboardPublicationError("publication_not_found")
        return self.publication

    def read_asset(
        self,
        identity: DashboardPublicationIdentity,
        asset_id: str,
    ) -> bytes:
        del identity
        self.requested_assets.append(asset_id)
        if asset_id in self.failures:
            raise DashboardPublicationError(self.failures[asset_id])
        if asset_id == "html":
            return b"<!doctype html><main>verified report</main>"
        if asset_id == "pdf":
            return b"%PDF-1.7\nverified"
        raise DashboardPublicationError("invalid_asset_id")


class FakeIdentityVerifier:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []
        self.error: DashboardIapError | None = None

    def verify(self, token: str, audience: str) -> IapIdentity:
        self.calls.append((token, audience))
        if self.error is not None:
            raise self.error
        return IapIdentity(
            subject="iap-subject-123",
            email="operator@example.com",
        )


class RecordingPublicationAuditStore:
    def __init__(self) -> None:
        self.events: list[DashboardPublicationAuditEvent] = []
        self.error: Exception | None = None

    def append(self, event: DashboardPublicationAuditEvent) -> None:
        if self.error is not None:
            raise self.error
        self.events.append(event)


class DashboardPublicationRouteTests(unittest.TestCase):
    def test_library_lists_safe_publications_and_navigation(self) -> None:
        reader = FakePublicationReader(_publication())
        client = TestClient(
            create_dashboard_app(
                EmptyRunReader(),
                publication_reader=reader,
            )
        )

        response = client.get("/library?date_kst=2026-08-03")

        self.assertEqual(response.status_code, 200)
        self.assertIn("브리핑 라이브러리", response.text)
        self.assertIn("주간 전략 리포트", response.text)
        self.assertIn("HTML", response.text)
        self.assertIn("PDF", response.text)
        self.assertIn('href="/library" aria-current="page"', response.text)
        self.assertNotIn("raw-secret", response.text)
        self.assertIn("1개의 항목을 안전하게 다시 확인", response.text)

    def test_detail_shows_identity_safety_assets_and_future_channels(self) -> None:
        client = _client()

        response = client.get(PUBLICATION_PATH)

        self.assertEqual(response.status_code, 200)
        self.assertIn("발행 상세", response.text)
        self.assertIn("facts locked", response.text.lower())
        self.assertIn("c" * 64, response.text)
        self.assertIn("HTML로 보기", response.text)
        self.assertIn("HTML 저장", response.text)
        self.assertIn("PDF 저장", response.text)
        self.assertIn("Phase B 이후", response.text)
        self.assertNotIn("Instagram 게시", response.text)
        self.assertNotIn("YouTube 업로드", response.text)

    def test_report_returns_verified_inline_html_with_strict_headers(self) -> None:
        reader = FakePublicationReader(_publication())
        client = TestClient(
            create_dashboard_app(
                EmptyRunReader(),
                publication_reader=reader,
            )
        )

        response = client.get(PUBLICATION_PATH + "/report")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.text, "<!doctype html><main>verified report</main>")
        self.assertTrue(response.headers["content-type"].startswith("text/html"))
        self.assertIn("inline;", response.headers["content-disposition"])
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(response.headers["x-robots-tag"], "noindex, nofollow")
        self.assertIn("frame-ancestors 'none'", response.headers["content-security-policy"])
        self.assertNotIn("script-src 'unsafe-inline'", response.headers["content-security-policy"])
        self.assertEqual(reader.requested_assets, ["html"])

    def test_pdf_download_uses_fixed_mime_disposition_and_filename(self) -> None:
        reader = FakePublicationReader(_publication())
        client = TestClient(
            create_dashboard_app(
                EmptyRunReader(),
                publication_reader=reader,
            )
        )

        response = client.get(PUBLICATION_PATH + "/download/pdf")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "application/pdf")
        self.assertIn("attachment;", response.headers["content-disposition"])
        self.assertIn("2026-08-03-weekly-strategy-report.pdf", response.headers["content-disposition"])
        self.assertTrue(response.content.startswith(b"%PDF-"))
        self.assertEqual(reader.requested_assets, ["pdf"])

    def test_audited_report_and_download_capture_verified_access_fields(self) -> None:
        cases = (
            ("/report", "html", "1" * 64, "inline"),
            ("/download/pdf", "pdf", "2" * 64, "attachment"),
        )
        for suffix, asset_id, checksum, action in cases:
            with self.subTest(suffix=suffix):
                reader = FakePublicationReader(_publication())
                verifier = FakeIdentityVerifier()
                audit_store = RecordingPublicationAuditStore()
                client = _audited_client(reader, verifier, audit_store)

                with patch.dict(
                    os.environ,
                    {"DASHBOARD_IAP_AUDIENCE": "server-side-audience"},
                ):
                    response = client.get(
                        PUBLICATION_PATH + suffix,
                        headers={
                            "X-Goog-IAP-JWT-Assertion": "raw-secret-iap-token",
                            "X-Goog-IAP-JWT-Audience": "untrusted-audience",
                            "X-Goog-Authenticated-User-Email": (
                                "accounts.google.com:operator@example.com"
                            ),
                        },
                    )

                self.assertEqual(response.status_code, 200)
                self.assertEqual(
                    verifier.calls,
                    [("raw-secret-iap-token", "server-side-audience")],
                )
                self.assertEqual(len(audit_store.events), 1)
                event = audit_store.events[0]
                self.assertEqual(event.actor_id, "iap-subject-123")
                self.assertEqual(event.actor_email, "operator@example.com")
                self.assertEqual(event.date_kst, date(2026, 8, 3))
                self.assertEqual(event.briefing_type, "weekly_strategy_report")
                self.assertEqual(
                    event.namespace,
                    "market-briefing-weekly-strategy-report-abc12",
                )
                self.assertEqual(event.content_hash, "c" * 64)
                self.assertEqual(event.asset_id, asset_id)
                self.assertEqual(event.asset_checksum, checksum)
                self.assertEqual(event.action, action)
                self.assertRegex(event.request_id, r"^[a-f0-9]{32}$")
                self.assertIsNotNone(event.created_at.tzinfo)

    def test_audited_asset_rejects_missing_or_invalid_iap_before_read(self) -> None:
        cases = (
            ({}, "server-side-audience", None),
            (
                {"X-Goog-IAP-JWT-Assertion": "raw-secret-iap-token"},
                "",
                None,
            ),
            (
                {"X-Goog-IAP-JWT-Assertion": "raw-secret-iap-token"},
                "server-side-audience",
                DashboardIapError("invalid_iap_assertion"),
            ),
            (
                {
                    "X-Goog-IAP-JWT-Assertion": "raw-secret-iap-token",
                    "X-Goog-Authenticated-User-Email": (
                        "accounts.google.com:attacker@example.com"
                    ),
                },
                "server-side-audience",
                None,
            ),
        )
        for headers, server_audience, verifier_error in cases:
            with self.subTest(
                headers=tuple(headers),
                audience=server_audience,
                error=verifier_error,
            ):
                reader = FakePublicationReader(_publication())
                verifier = FakeIdentityVerifier()
                verifier.error = verifier_error
                audit_store = RecordingPublicationAuditStore()
                client = _audited_client(reader, verifier, audit_store)

                with patch.dict(
                    os.environ,
                    {"DASHBOARD_IAP_AUDIENCE": server_audience},
                ):
                    response = client.get(
                        PUBLICATION_PATH + "/download/pdf",
                        headers=headers,
                    )

                self.assertEqual(response.status_code, 403)
                self.assertEqual(reader.requested_assets, [])
                self.assertEqual(audit_store.events, [])
                self.assertNotIn("raw-secret-iap-token", response.text)
                self.assertNotIn("invalid_iap_assertion", response.text)

    def test_audit_failure_returns_safe_503_without_asset_body(self) -> None:
        reader = FakePublicationReader(_publication())
        verifier = FakeIdentityVerifier()
        audit_store = RecordingPublicationAuditStore()
        audit_store.error = RuntimeError("raw-secret-iap-token provider detail")
        client = _audited_client(reader, verifier, audit_store)

        with patch.dict(
            os.environ,
            {"DASHBOARD_IAP_AUDIENCE": "server-side-audience"},
        ):
            response = client.get(
                PUBLICATION_PATH + "/report",
                headers={
                    "X-Goog-IAP-JWT-Assertion": "raw-secret-iap-token",
                },
            )

        self.assertEqual(response.status_code, 503)
        self.assertNotIn("verified report", response.text)
        self.assertNotIn("raw-secret-iap-token", response.text)
        self.assertNotIn("provider detail", response.text)

    def test_invalid_identity_and_unknown_asset_never_become_object_keys(self) -> None:
        client = _client()
        invalid_paths = (
            PUBLICATION_PATH.replace("weekly_strategy_report", "bad_type"),
            PUBLICATION_PATH.replace(
                "market-briefing-weekly-strategy-report-abc12",
                "..",
            ),
            PUBLICATION_PATH[:-1],
        )
        for path in invalid_paths:
            with self.subTest(path=path):
                self.assertIn(client.get(path).status_code, {404, 422})

        response = client.get(PUBLICATION_PATH + "/download/raw-object-key")
        self.assertEqual(response.status_code, 422)

    def test_asset_failures_use_safe_fixed_http_boundaries(self) -> None:
        cases = {
            "asset_not_available": 404,
            "asset_checksum_mismatch": 409,
            "asset_not_downloadable": 409,
        }
        for code, expected_status in cases.items():
            with self.subTest(code=code):
                reader = FakePublicationReader(_publication())
                reader.failures["pdf"] = code
                client = TestClient(
                    create_dashboard_app(
                        EmptyRunReader(),
                        publication_reader=reader,
                    )
                )
                response = client.get(PUBLICATION_PATH + "/download/pdf")

                self.assertEqual(response.status_code, expected_status)
                self.assertNotIn(code, response.text)

    def test_publication_routes_are_absent_without_optional_reader(self) -> None:
        app = create_dashboard_app(EmptyRunReader())
        paths = {route.path for route in app.routes}

        self.assertNotIn("/library", paths)
        self.assertFalse(any("publish" in path or "post" in path for path in paths))


def _client() -> TestClient:
    return TestClient(
        create_dashboard_app(
            EmptyRunReader(),
            publication_reader=FakePublicationReader(_publication()),
        )
    )


def _audited_client(
    reader: FakePublicationReader,
    verifier: FakeIdentityVerifier,
    audit_store: RecordingPublicationAuditStore,
) -> TestClient:
    return TestClient(
        create_dashboard_app(
            EmptyRunReader(),
            publication_reader=reader,
            publication_audit_services=DashboardPublicationAuditServices(
                identity_verifier=verifier,
                audit_store=audit_store,
            ),
        )
    )


def _publication() -> DashboardPublication:
    identity = DashboardPublicationIdentity(
        date_kst=date(2026, 8, 3),
        briefing_type="weekly_strategy_report",
        namespace="market-briefing-weekly-strategy-report-abc12",
        content_hash="c" * 64,
    )
    return DashboardPublication(
        identity=identity,
        status="QA_PASS",
        title="주간 전략 리포트",
        summary="수급과 거래대금의 지속성을 점검합니다.",
        created_at=datetime.fromisoformat("2026-08-03T20:05:00+09:00"),
        editorial=PublicationEditorial(
            title="주간 전략 리포트",
            summary="수급과 거래대금의 지속성을 점검합니다.",
            market_character="대형주 수급 확인 장세",
            core_judgment="뉴스보다 외국인 수급의 지속성이 중요합니다.",
            checkpoints=("외국인 현물 수급", "프로그램 매매 방향"),
            sections=(
                PublicationSection(
                    section_id="liquidity",
                    title="수급과 거래대금",
                    lines=("외국인 수급의 지속성을 확인합니다.",),
                ),
            ),
            disclosure="본 자료는 투자 판단을 위한 정보이며 투자 권유가 아닙니다.",
        ),
        safety=PublicationSafety(
            facts_locked=True,
            quality_score=97,
            professional_score=97,
            analyst_score=92,
            unresolved_blocks=(),
            publish_eligible=True,
        ),
        assets=(
            DashboardPublicationAsset(
                asset_id="report_html",
                channel="html",
                format="html",
                mime_type="text/html; charset=utf-8",
                checksum="1" * 64,
                qa_status="QA_PASS",
            ),
            DashboardPublicationAsset(
                asset_id="report_pdf",
                channel="pdf",
                format="pdf",
                mime_type="application/pdf",
                checksum="2" * 64,
                qa_status="QA_PASS",
            ),
        ),
        download_enabled=True,
        is_latest_verified=True,
    )


if __name__ == "__main__":
    unittest.main()
