from __future__ import annotations

from copy import deepcopy
from datetime import date
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from market_briefing.dashboard_app import create_dashboard_app
from market_briefing.dashboard_iap import IapIdentity
from market_briefing.dashboard_publication_audit import (
    DashboardPublicationAuditServices,
)
from market_briefing.dashboard_publications import DashboardPublicationIdentity
from market_briefing.dashboard_repository import DashboardSnapshot
from market_briefing.youtube_models import YouTubeManifest, YouTubePackage
from tests.test_dashboard_publication_routes import (
    FakePublicationReader,
    _publication,
)
from tests.test_youtube_models import _manifest_payload, _package_payload


PUBLICATION_PATH = (
    "/publications/2026-08-03/weekly_strategy_report/"
    "market-briefing-weekly-strategy-report-abc12/" + "c" * 64
)
_DOWNLOADS = {
    "package": (
        "youtube-package-zip",
        "application/zip",
        "youtube-package.zip",
    ),
    "package-json": (
        "youtube-package-json",
        "application/json",
        "youtube_package.json",
    ),
    "long-script": (
        "long-script",
        "text/markdown; charset=utf-8",
        "long_script.md",
    ),
    "shorts-script": (
        "shorts-script",
        "text/markdown; charset=utf-8",
        "shorts_script.md",
    ),
    "video-prompt": (
        "video-prompt",
        "text/markdown; charset=utf-8",
        "video_prompt.md",
    ),
}


class EmptyRunReader:
    def load_date(self, date_kst: date) -> DashboardSnapshot:
        return DashboardSnapshot(date_kst=date_kst, runs=(), issues=())


class FakeVerifier:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def verify(self, token: str, audience: str) -> IapIdentity:
        self.calls.append((token, audience))
        return IapIdentity(subject="youtube-subject", email="admin@example.com")


class RecordingAuditStore:
    def __init__(self) -> None:
        self.events: list[object] = []
        self.error: Exception | None = None

    def append(self, event: object) -> None:
        if self.error is not None:
            raise self.error
        self.events.append(event)


class FakeYouTubeReader(FakePublicationReader):
    def __init__(self) -> None:
        super().__init__(_publication())
        self.bundle = _bundle()
        self.youtube_loads: list[DashboardPublicationIdentity] = []
        self.youtube_reads: list[str] = []
        self.payloads = {
            "youtube-package-json": b'{"schema_version":"youtube_package.v1"}',
            "long-script": "# LONG REVIEW\n<FACTS LOCKED>\n장기 스크립트".encode(),
            "shorts-script": "# SHORTS REVIEW\n60초 이내 스크립트".encode(),
            "video-prompt": "# VIDEO PROMPT\n사실 고정 프롬프트".encode(),
            "youtube-package-zip": b"PK\x03\x04review-only",
        }

    def load_youtube(self, identity: DashboardPublicationIdentity):
        self.youtube_loads.append(identity)
        return self.bundle

    def read_youtube_asset(
        self,
        identity: DashboardPublicationIdentity,
        asset_id: str,
    ) -> bytes:
        self.youtube_reads.append(asset_id)
        if identity != self.publication.identity:
            raise AssertionError("unexpected identity")
        return self.payloads[asset_id]

    def read_youtube_asset_from_bundle(self, bundle, asset_id: str) -> bytes:
        if bundle is not self.bundle:
            raise AssertionError("asset read must use the loaded bundle")
        self.youtube_reads.append(asset_id)
        return self.payloads[asset_id]


class DashboardYouTubeRouteTests(unittest.TestCase):
    def test_legacy_reader_without_atomic_bundle_read_registers_no_youtube_link_or_route(
        self,
    ) -> None:
        class LegacyReader(FakePublicationReader):
            def load_youtube(self, identity):
                del identity
                return _bundle()

            def read_youtube_asset(self, identity, asset_id):
                del identity, asset_id
                return b"legacy"

        verifier = FakeVerifier()
        audit = RecordingAuditStore()
        app = create_dashboard_app(
            EmptyRunReader(),
            publication_reader=LegacyReader(_publication()),
            publication_audit_services=DashboardPublicationAuditServices(
                identity_verifier=verifier,
                audit_store=audit,
            ),
        )
        client = TestClient(app)

        self.assertFalse(any("/youtube" in route.path for route in app.routes))
        response = client.get(PUBLICATION_PATH)
        self.assertNotIn(PUBLICATION_PATH + "/youtube", response.text)

    def test_download_reads_and_audits_one_loaded_bundle_snapshot(self) -> None:
        class AtomicOnlyReader(FakeYouTubeReader):
            def read_youtube_asset(self, identity, asset_id):
                del identity, asset_id
                raise AssertionError("route must not reload by identity")

        reader = AtomicOnlyReader()
        client, _, _, audit = _client(reader=reader)

        with patch.dict(os.environ, {"DASHBOARD_IAP_AUDIENCE": "server-audience"}):
            response = client.get(
                PUBLICATION_PATH + "/youtube/download/package-json",
                headers=_auth_headers(),
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(reader.youtube_loads.__len__(), 1)
        self.assertEqual(reader.youtube_reads, ["youtube-package-json"])
        self.assertEqual(audit.events[0].asset_checksum, "e" * 64)

    def test_detail_requires_iap_then_audits_review_preview(self) -> None:
        client, reader, verifier, audit = _client()

        with patch.dict(
            os.environ,
            {"DASHBOARD_IAP_AUDIENCE": "server-audience"},
        ):
            denied = client.get(PUBLICATION_PATH + "/youtube")
            self.assertEqual(denied.status_code, 403)
            denied_download = client.get(
                PUBLICATION_PATH + "/youtube/download/long-script"
            )
            self.assertEqual(denied_download.status_code, 403)
            self.assertEqual(reader.youtube_loads, [])
            self.assertEqual(reader.youtube_reads, [])

            response = client.get(
                PUBLICATION_PATH + "/youtube",
                headers=_auth_headers(),
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            verifier.calls,
            [("signed-youtube-token", "server-audience")],
        )
        self.assertEqual(reader.youtube_reads, [
            "long-script",
            "shorts-script",
            "video-prompt",
        ])
        self.assertEqual(len(audit.events), 1)
        event = audit.events[0]
        self.assertEqual(event.asset_id, "youtube-package-json")
        self.assertEqual(event.asset_checksum, "e" * 64)
        self.assertEqual(event.action, "inline")

    def test_detail_renders_candidates_duration_chapters_scripts_and_sources(
        self,
    ) -> None:
        client, _, _, _ = _client()

        with patch.dict(
            os.environ,
            {"DASHBOARD_IAP_AUDIENCE": "server-audience"},
        ):
            response = client.get(
                PUBLICATION_PATH + "/youtube",
                headers=_auth_headers(),
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.text.count('class="youtube-title-candidate"'), 3)
        self.assertEqual(
            response.text.count('class="youtube-thumbnail-candidate"'),
            2,
        )
        for text in (
            "주간 수급의 방향",
            "CAPEX와 시장 맥락",
            "다음 확인 포인트",
            "수급 지속성",
            "산업 이벤트",
            "300초",
            "40초",
            "00:00",
            "01:40",
            "KRX 공식 데이터",
            "검토 전용",
            "영상 생성, 업로드, 게시, 예약 기능은 제공하지 않습니다",
        ):
            self.assertIn(text, response.text)
        self.assertEqual(response.text.count('class="youtube-review-text"'), 3)
        self.assertIn("&lt;FACTS LOCKED&gt;", response.text)
        self.assertNotIn("<FACTS LOCKED>", response.text)

    def test_all_downloads_use_fixed_asset_mime_filename_and_audit(self) -> None:
        client, reader, _, audit = _client()

        with patch.dict(
            os.environ,
            {"DASHBOARD_IAP_AUDIENCE": "server-audience"},
        ):
            for slug, (asset_id, media_type, filename) in _DOWNLOADS.items():
                with self.subTest(slug=slug):
                    response = client.get(
                        PUBLICATION_PATH + f"/youtube/download/{slug}",
                        headers=_auth_headers(),
                    )
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.headers["content-type"], media_type)
                    self.assertEqual(
                        response.headers["content-disposition"],
                        f'attachment; filename="{filename}"',
                    )
                    self.assertEqual(reader.youtube_reads[-1], asset_id)
                    self.assertEqual(audit.events[-1].asset_id, asset_id)
                    self.assertEqual(audit.events[-1].action, "attachment")

        self.assertEqual(len(audit.events), len(_DOWNLOADS))

    def test_unknown_download_never_reaches_reader(self) -> None:
        client, reader, _, _ = _client()

        response = client.get(
            PUBLICATION_PATH + "/youtube/download/../../secret"
        )

        self.assertIn(response.status_code, {404, 422})
        self.assertEqual(reader.youtube_loads, [])
        self.assertEqual(reader.youtube_reads, [])

    def test_audit_failure_returns_safe_503_without_preview_or_asset_body(
        self,
    ) -> None:
        cases = (
            ("/youtube", "LONG REVIEW"),
            ("/youtube/download/long-script", "장기 스크립트"),
        )
        for suffix, secret_body in cases:
            with self.subTest(suffix=suffix):
                client, _, _, audit = _client()
                audit.error = RuntimeError("signed-youtube-token provider detail")
                with patch.dict(
                    os.environ,
                    {"DASHBOARD_IAP_AUDIENCE": "server-audience"},
                ):
                    response = client.get(
                        PUBLICATION_PATH + suffix,
                        headers=_auth_headers(),
                    )

                self.assertEqual(response.status_code, 503)
                self.assertNotIn(secret_body, response.text)
                self.assertNotIn("signed-youtube-token", response.text)
                self.assertNotIn("provider detail", response.text)

    def test_publication_detail_links_available_youtube_review(self) -> None:
        client, _, _, _ = _client()

        response = client.get(PUBLICATION_PATH)

        self.assertEqual(response.status_code, 200)
        self.assertIn(PUBLICATION_PATH + "/youtube", response.text)
        self.assertIn("YouTube 검토 패키지 보기", response.text)
        self.assertNotIn("Phase C 이후", response.text)

    def test_route_inventory_has_get_only_and_zero_channel_mutations(self) -> None:
        client, _, _, _ = _client()
        forbidden = ("generate", "upload", "post", "publish", "schedule")
        youtube_routes = [
            route for route in client.app.routes if "/youtube" in route.path
        ]

        self.assertTrue(youtube_routes)
        self.assertTrue(all(route.methods == {"GET"} for route in youtube_routes))
        self.assertFalse(
            any(
                term in route.path.lower()
                for route in youtube_routes
                for term in forbidden
            )
        )


def _client(
    reader: FakeYouTubeReader | None = None,
) -> tuple[
    TestClient,
    FakeYouTubeReader,
    FakeVerifier,
    RecordingAuditStore,
]:
    reader = reader or FakeYouTubeReader()
    verifier = FakeVerifier()
    audit = RecordingAuditStore()
    app = create_dashboard_app(
        EmptyRunReader(),
        publication_reader=reader,
        publication_audit_services=DashboardPublicationAuditServices(
            identity_verifier=verifier,
            audit_store=audit,
        ),
    )
    return TestClient(app), reader, verifier, audit


def _auth_headers() -> dict[str, str]:
    return {
        "X-Goog-IAP-JWT-Assertion": "signed-youtube-token",
        "X-Goog-Authenticated-User-Email": (
            "accounts.google.com:admin@example.com"
        ),
    }


def _bundle():
    package_payload = deepcopy(_package_payload())
    editorial = package_payload["editorial"]
    editorial["title_candidates"] = [
        "주간 수급의 방향",
        "CAPEX와 시장 맥락",
        "다음 확인 포인트",
    ]
    editorial["thumbnail_candidates"] = ["수급 지속성", "산업 이벤트"]
    editorial["source_labels"] = ["KRX 공식 데이터"]
    editorial["chapters"][0]["title"] = "시장 성격"
    editorial["chapters"][1]["title"] = "핵심 판단"
    editorial["chapters"][2]["title"] = "수급과 거래대금"
    package = YouTubePackage.model_validate(package_payload)
    manifest = YouTubeManifest.model_validate(_manifest_payload())
    return SimpleNamespace(
        package=package,
        manifest=manifest,
        prefix=manifest.immutable_prefix,
    )


if __name__ == "__main__":
    unittest.main()
