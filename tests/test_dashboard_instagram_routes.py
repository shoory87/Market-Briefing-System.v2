from __future__ import annotations

from datetime import date
import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from market_briefing.dashboard_app import create_dashboard_app
from market_briefing.dashboard_iap import IapIdentity
from market_briefing.dashboard_publication_audit import (
    DashboardPublicationAuditServices,
)
from market_briefing.dashboard_publications import DashboardPublicationRepository
from market_briefing.dashboard_repository import DashboardSnapshot
from tests.test_dashboard_instagram import _completed_store


class EmptyRunReader:
    def load_date(self, date_kst: date) -> DashboardSnapshot:
        return DashboardSnapshot(date_kst=date_kst, runs=(), issues=())


class FakeVerifier:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def verify(self, token: str, audience: str) -> IapIdentity:
        self.calls.append((token, audience))
        return IapIdentity(subject="subject-1", email="admin@example.com")


class RecordingAuditStore:
    def __init__(self) -> None:
        self.events: list[object] = []

    def append(self, event: object) -> None:
        self.events.append(event)


class DashboardInstagramRouteTests(unittest.TestCase):
    def test_detail_card_and_package_download_are_review_only(self) -> None:
        client, base_path, _, _ = _client(audited=False)

        detail = client.get(base_path + "/instagram")
        card = client.get(base_path + "/instagram/card/4x5/1")
        package = client.get(base_path + "/instagram/download/package")

        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.text.count('class="instagram-preview-card"'), 12)
        self.assertIn("Instagram 검토 패키지", detail.text)
        self.assertNotIn("Instagram 게시", detail.text)
        self.assertEqual(card.status_code, 200)
        self.assertEqual(card.headers["content-type"], "image/png")
        self.assertTrue(card.content.startswith(b"\x89PNG"))
        self.assertEqual(package.status_code, 200)
        self.assertEqual(package.headers["content-type"], "application/zip")
        self.assertIn("attachment", package.headers["content-disposition"])

    def test_audited_card_requires_server_side_iap_and_records_checksum(self) -> None:
        client, base_path, verifier, audit = _client(audited=True)
        with patch.dict(
            os.environ,
            {"DASHBOARD_IAP_AUDIENCE": "server-audience"},
            clear=False,
        ):
            denied_detail = client.get(base_path + "/instagram")
            detail = client.get(
                base_path + "/instagram",
                headers={
                    "X-Goog-IAP-JWT-Assertion": "signed-token",
                    "X-Goog-Authenticated-User-Email": (
                        "accounts.google.com:admin@example.com"
                    ),
                },
            )
            denied = client.get(base_path + "/instagram/card/1x1/2")
            response = client.get(
                base_path + "/instagram/card/1x1/2",
                headers={
                    "X-Goog-IAP-JWT-Assertion": "signed-token",
                    "X-Goog-Authenticated-User-Email": (
                        "accounts.google.com:admin@example.com"
                    ),
                },
            )

        self.assertEqual(denied_detail.status_code, 403)
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(denied.status_code, 403)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            verifier.calls,
            [
                ("signed-token", "server-audience"),
                ("signed-token", "server-audience"),
            ],
        )
        self.assertEqual(len(audit.events), 2)
        self.assertEqual(audit.events[0].asset_id, "instagram-package-json")
        self.assertEqual(audit.events[0].action, "inline")
        event = audit.events[1]
        self.assertEqual(event.asset_id, "1x1-card-02")
        self.assertEqual(event.action, "inline")
        self.assertEqual(len(event.asset_checksum), 64)

    def test_invalid_layout_and_asset_are_not_resolved(self) -> None:
        client, base_path, _, _ = _client(audited=False)

        self.assertEqual(
            client.get(base_path + "/instagram/card/story/1").status_code,
            404,
        )
        self.assertEqual(
            client.get(base_path + "/instagram/download/token").status_code,
            404,
        )

    def test_route_inventory_contains_no_post_or_publish_action(self) -> None:
        client, _, _, _ = _client(audited=False)
        paths = {route.path.lower() for route in client.app.routes}

        self.assertFalse(any("post" in path or "publish" in path for path in paths))
        instagram_routes = [
            route for route in client.app.routes if "/instagram" in route.path
        ]
        self.assertTrue(instagram_routes)
        self.assertTrue(all(route.methods == {"GET"} for route in instagram_routes))


def _client(
    *, audited: bool
) -> tuple[TestClient, str, FakeVerifier, RecordingAuditStore]:
    store, _, identity = _completed_store()
    repository = DashboardPublicationRepository(store, "publications")
    verifier = FakeVerifier()
    audit = RecordingAuditStore()
    services = (
        DashboardPublicationAuditServices(
            identity_verifier=verifier,
            audit_store=audit,
        )
        if audited
        else None
    )
    app = create_dashboard_app(
        EmptyRunReader(),
        publication_reader=repository,
        publication_audit_services=services,
    )
    base_path = "/".join(
        (
            "/publications",
            identity.date_kst.isoformat(),
            identity.briefing_type,
            identity.namespace,
            identity.content_hash,
        )
    )
    return TestClient(app), base_path, verifier, audit


if __name__ == "__main__":
    unittest.main()
