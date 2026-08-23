from __future__ import annotations

from datetime import date
import hashlib
import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from market_briefing.dashboard_app import create_dashboard_app
from market_briefing.dashboard_iap import IapIdentity
from market_briefing.dashboard_publication_audit import (
    DashboardPublicationAuditServices,
)
from market_briefing.dashboard_publications import (
    DashboardPublicationIdentity,
    DashboardPublicationRepository,
)
from market_briefing.dashboard_repository import DashboardSnapshot
from market_briefing.publication_models import PublicationPackage
from market_briefing.youtube_models import iter_youtube_fact_values
from market_briefing.youtube_worker import (
    YouTubeBuildRequest,
    YouTubeBuildServices,
    build_youtube_publication,
)
from tests.test_instagram_worker import MemoryStore
from tests.test_youtube_worker import _base_objects


class EmptyRunReader:
    def load_date(self, date_kst: date) -> DashboardSnapshot:
        return DashboardSnapshot(date_kst=date_kst, runs=(), issues=())


class YouTubePhaseCEndToEndTests(unittest.TestCase):
    def test_weekly_and_monthly_packages_are_source_exact_and_downloadable(
        self,
    ) -> None:
        for briefing_type in (
            "weekly_strategy_report",
            "monthly_strategy_report",
        ):
            with self.subTest(briefing_type=briefing_type):
                objects, prefix = _base_objects(briefing_type=briefing_type)
                originals = dict(objects)
                left_store = MemoryStore(objects)
                right_store = MemoryStore(objects)

                left = build_youtube_publication(
                    YouTubeBuildRequest(publication_prefix=prefix),
                    YouTubeBuildServices(
                        reader=left_store,
                        writer=left_store,
                        existing_reader=left_store,
                    ),
                )
                right = build_youtube_publication(
                    YouTubeBuildRequest(publication_prefix=prefix),
                    YouTubeBuildServices(
                        reader=right_store,
                        writer=right_store,
                        existing_reader=right_store,
                    ),
                )

                self.assertEqual(left, right)
                self.assertEqual(left_store.calls, right_store.calls)
                self.assertTrue(
                    left_store.calls[-1][0].endswith("youtube_manifest.json")
                )
                self.assertFalse(
                    any(
                        key.endswith("youtube_manifest.json")
                        for key, _, _ in left_store.calls[:-1]
                    )
                )
                self.assertEqual(
                    {key: left_store.objects[key] for key in originals},
                    originals,
                )
                self.assertTrue(
                    all(
                        key.startswith(prefix + "/youtube/")
                        for key, _, _ in left_store.calls
                    )
                )

                identity = _identity(prefix)
                repository = DashboardPublicationRepository(
                    left_store,
                    "publications",
                )
                bundle = repository.load_youtube(identity)
                publication = PublicationPackage.model_validate_json(
                    originals[prefix + "/publication_package.json"]
                )
                source_values = dict(iter_youtube_fact_values(publication))

                self.assertEqual(bundle.manifest, left)
                self.assertGreaterEqual(
                    bundle.package.editorial.long_script.estimated_seconds,
                    300,
                )
                self.assertLessEqual(
                    bundle.package.editorial.long_script.estimated_seconds,
                    480,
                )
                self.assertLessEqual(
                    bundle.package.editorial.shorts_script.estimated_seconds,
                    60,
                )
                self.assertTrue(
                    all(
                        fact.text == source_values[fact.source_path]
                        for fact in bundle.package.editorial.facts
                    )
                )
                self.assertTrue(
                    all(
                        hashlib.sha256(
                            repository.read_youtube_asset(
                                identity,
                                asset.asset_id,
                            )
                        ).hexdigest()
                        == asset.checksum
                        for asset in bundle.manifest.assets
                    )
                )

                verifier = _Verifier()
                audit = _AuditStore()
                client = _client(repository, verifier, audit)
                path = _path(identity)
                with patch.dict(
                    os.environ,
                    {"DASHBOARD_IAP_AUDIENCE": "server-audience"},
                    clear=False,
                ):
                    denied_detail = client.get(path + "/youtube")
                    denied_download = client.get(
                        path + "/youtube/download/package"
                    )
                    detail = client.get(
                        path + "/youtube",
                        headers=_auth_headers(),
                    )
                    download = client.get(
                        path + "/youtube/download/package",
                        headers=_auth_headers(),
                    )

                self.assertEqual(denied_detail.status_code, 403)
                self.assertEqual(denied_download.status_code, 403)
                self.assertEqual(detail.status_code, 200)
                self.assertEqual(download.status_code, 200)
                self.assertTrue(download.content.startswith(b"PK"))
                self.assertEqual(
                    [event.asset_id for event in audit.events],
                    ["youtube-package-json", "youtube-package-zip"],
                )
                self.assertTrue(
                    all(event.actor_email == "admin@example.com" for event in audit.events)
                )
                self.assertEqual(
                    {key: left_store.objects[key] for key in originals},
                    originals,
                )
                _assert_review_only_routes(self, client)

    def test_audit_failure_returns_503_without_detail_or_download_body(self) -> None:
        objects, prefix = _base_objects()
        store = MemoryStore(objects)
        build_youtube_publication(
            YouTubeBuildRequest(publication_prefix=prefix),
            YouTubeBuildServices(
                reader=store,
                writer=store,
                existing_reader=store,
            ),
        )
        repository = DashboardPublicationRepository(store, "publications")
        client = _client(repository, _Verifier(), _AuditStore(fail=True))
        path = _path(_identity(prefix))

        with patch.dict(
            os.environ,
            {"DASHBOARD_IAP_AUDIENCE": "server-audience"},
            clear=False,
        ):
            detail = client.get(path + "/youtube", headers=_auth_headers())
            download = client.get(
                path + "/youtube/download/package",
                headers=_auth_headers(),
            )

        self.assertEqual(detail.status_code, 503)
        self.assertNotIn("youtube-review-text", detail.text)
        self.assertEqual(download.status_code, 503)
        self.assertFalse(download.content.startswith(b"PK"))


class _Verifier:
    def verify(self, token: str, audience: str) -> IapIdentity:
        if (token, audience) != ("signed-youtube-token", "server-audience"):
            raise AssertionError("unexpected IAP input")
        return IapIdentity(
            subject="youtube-subject",
            email="admin@example.com",
        )


class _AuditStore:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.events: list[object] = []

    def append(self, event: object) -> None:
        if self.fail:
            raise OSError("audit unavailable")
        self.events.append(event)


def _client(
    repository: DashboardPublicationRepository,
    verifier: _Verifier,
    audit: _AuditStore,
) -> TestClient:
    return TestClient(
        create_dashboard_app(
            EmptyRunReader(),
            publication_reader=repository,
            publication_audit_services=DashboardPublicationAuditServices(
                identity_verifier=verifier,
                audit_store=audit,
            ),
        )
    )


def _identity(prefix: str) -> DashboardPublicationIdentity:
    parts = prefix.split("/")
    return DashboardPublicationIdentity(
        date_kst=parts[-4],
        briefing_type=parts[-3],
        namespace=parts[-2],
        content_hash=parts[-1],
    )


def _path(identity: DashboardPublicationIdentity) -> str:
    return "/".join(
        (
            "/publications",
            identity.date_kst.isoformat(),
            identity.briefing_type,
            identity.namespace,
            identity.content_hash,
        )
    )


def _auth_headers() -> dict[str, str]:
    return {
        "X-Goog-IAP-JWT-Assertion": "signed-youtube-token",
        "X-Goog-Authenticated-User-Email": (
            "accounts.google.com:admin@example.com"
        ),
    }


def _assert_review_only_routes(
    case: unittest.TestCase,
    client: TestClient,
) -> None:
    forbidden = ("generate", "upload", "post", "publish", "schedule")
    routes = [route for route in client.app.routes if "/youtube" in route.path]
    case.assertTrue(routes)
    case.assertTrue(all(route.methods == {"GET"} for route in routes))
    case.assertEqual(
        sum(
            term in route.path.casefold()
            for route in routes
            for term in forbidden
        ),
        0,
    )


if __name__ == "__main__":
    unittest.main()
