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
from market_briefing.instagram_worker import (
    InstagramBuildRequest,
    InstagramBuildServices,
    build_instagram_publication,
)
from tests.test_instagram_worker import (
    DeterministicImageEngine,
    MemoryStore,
    _base_objects,
)


class EmptyRunReader:
    def load_date(self, date_kst: date) -> DashboardSnapshot:
        return DashboardSnapshot(date_kst=date_kst, runs=(), issues=())


class InstagramPhaseBEndToEndTests(unittest.TestCase):
    def test_weekly_and_monthly_packages_are_immutable_and_downloadable(self) -> None:
        for briefing_type in (
            "weekly_strategy_report",
            "monthly_strategy_report",
        ):
            with self.subTest(briefing_type=briefing_type):
                objects, prefix = _base_objects(briefing_type=briefing_type)
                originals = dict(objects)
                store = MemoryStore(objects)
                manifest = build_instagram_publication(
                    InstagramBuildRequest(publication_prefix=prefix),
                    InstagramBuildServices(
                        reader=store,
                        writer=store,
                        existing_reader=store,
                        image_engine=DeterministicImageEngine(),
                    ),
                )
                identity = _identity(prefix)
                repository = DashboardPublicationRepository(
                    store,
                    "publications",
                )
                bundle = repository.load_instagram(identity)
                client = TestClient(
                    create_dashboard_app(
                        EmptyRunReader(),
                        publication_reader=repository,
                    )
                )
                path = _path(identity)

                self.assertEqual(manifest, bundle.manifest)
                self.assertEqual(len(bundle.cards), 12)
                self.assertEqual(
                    {asset.layout for asset in bundle.cards},
                    {"4x5", "1x1", "9x16"},
                )
                self.assertTrue(
                    all(
                        hashlib.sha256(
                            repository.read_instagram_asset(
                                identity, asset.asset_id
                            )
                        ).hexdigest()
                        == asset.checksum
                        for asset in bundle.manifest.assets
                        if asset.asset_id != "instagram-package-json"
                    )
                )
                self.assertEqual(client.get(path + "/instagram").status_code, 200)
                self.assertEqual(
                    client.get(path + "/instagram/download/package").status_code,
                    200,
                )
                self.assertEqual(
                    {key: store.objects[key] for key in originals},
                    originals,
                )
                routes = {route.path.lower() for route in client.app.routes}
                self.assertFalse(
                    any("instagram" in route and ("post" in route or "publish" in route) for route in routes)
                )

    def test_audited_download_records_actor_and_blocks_audit_failure(self) -> None:
        objects, prefix = _base_objects()
        store = MemoryStore(objects)
        build_instagram_publication(
            InstagramBuildRequest(publication_prefix=prefix),
            InstagramBuildServices(
                reader=store,
                writer=store,
                existing_reader=store,
                image_engine=DeterministicImageEngine(),
            ),
        )
        identity = _identity(prefix)
        repository = DashboardPublicationRepository(store, "publications")
        verifier = _Verifier()
        audit = _AuditStore()
        headers = {"X-Goog-IAP-JWT-Assertion": "signed-token"}
        with patch.dict(
            os.environ,
            {"DASHBOARD_IAP_AUDIENCE": "server-audience"},
            clear=False,
        ):
            client = TestClient(
                create_dashboard_app(
                    EmptyRunReader(),
                    publication_reader=repository,
                    publication_audit_services=DashboardPublicationAuditServices(
                        identity_verifier=verifier,
                        audit_store=audit,
                    ),
                )
            )
            response = client.get(
                _path(identity) + "/instagram/download/caption",
                headers=headers,
            )
            failing = TestClient(
                create_dashboard_app(
                    EmptyRunReader(),
                    publication_reader=repository,
                    publication_audit_services=DashboardPublicationAuditServices(
                        identity_verifier=verifier,
                        audit_store=_AuditStore(fail=True),
                    ),
                )
            ).get(
                _path(identity) + "/instagram/download/package",
                headers=headers,
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(audit.events), 1)
        self.assertEqual(audit.events[0].asset_id, "caption")
        self.assertEqual(audit.events[0].actor_email, "admin@example.com")
        self.assertEqual(failing.status_code, 503)
        self.assertFalse(failing.content.startswith(b"PK"))


class _Verifier:
    def verify(self, token: str, audience: str) -> IapIdentity:
        if (token, audience) != ("signed-token", "server-audience"):
            raise AssertionError("unexpected IAP input")
        return IapIdentity(subject="subject-1", email="admin@example.com")


class _AuditStore:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.events: list[object] = []

    def append(self, event: object) -> None:
        if self.fail:
            raise OSError("audit unavailable")
        self.events.append(event)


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


if __name__ == "__main__":
    unittest.main()
