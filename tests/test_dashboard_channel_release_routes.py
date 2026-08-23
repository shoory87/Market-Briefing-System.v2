from __future__ import annotations

# noqa: SIZE_OK - This module keeps the release route security matrix together.

import json
import os
import re
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from market_briefing.dashboard_app import create_dashboard_app
from market_briefing.dashboard_channel_release_confirmation import (
    ChannelReleaseConfirmationStore, ChannelReleaseTransitionDependencies,
    ChannelReleaseTransitionService,
)
from market_briefing.dashboard_channel_release_audit import (
    DashboardChannelReleaseAuditEvent,
)
from market_briefing.dashboard_channel_releases import (
    ChannelReleaseStoreConflictError, DashboardChannelReleaseRepository,
    StoredChannelReleaseObject,
)
from market_briefing.dashboard_publication_audit import (
    DashboardPublicationAuditServices,
)
from market_briefing.dashboard_publications import DashboardPublication
from tests.test_dashboard_publication_routes import (
    EmptyRunReader,
    FakeIdentityVerifier,
    FakePublicationReader,
    RecordingPublicationAuditStore,
    _publication,
)


PUBLICATION_PATH = (
    "/publications/2026-08-03/weekly_strategy_report/"
    "market-briefing-weekly-strategy-report-abc12/" + "c" * 64
)
def _release_publication() -> DashboardPublication:
    return _publication().model_copy(update={"package_checksum": "a" * 64,
        "available_release_channels": ("html_pdf",)})


class FakeReleaseStore:
    def __init__(self) -> None:
        self.objects: dict[str, str] = {}
        self.fail_create = False

    def list_objects(self, prefix: str) -> tuple[StoredChannelReleaseObject, ...]:
        return tuple(
            StoredChannelReleaseObject(key, payload) for key, payload in self.objects.items()
            if key.startswith(prefix)
        )

    def create_text(self, key: str, data: str) -> None:
        if self.fail_create:
            raise OSError("credential-like provider detail")
        if key in self.objects:
            raise ChannelReleaseStoreConflictError("release_create_conflict")
        self.objects[key] = data


class RecordingReleaseAuditStore(RecordingPublicationAuditStore):
    def append_failed(self, event: DashboardChannelReleaseAuditEvent) -> None:
        self.events.append(event)


class RouteHarness:
    def __init__(self, reader=None) -> None:
        self.reader = reader or FakePublicationReader(_release_publication())
        self.verifier = FakeIdentityVerifier()
        self.release_store = FakeReleaseStore()
        self.audit_store = RecordingReleaseAuditStore()
        self.tokens = iter(("review-token", "approve-token", "reset-token"))
        self.repository = DashboardChannelReleaseRepository(self.release_store)
        self.service = ChannelReleaseTransitionService(
            ChannelReleaseTransitionDependencies(
                publication_reader=self.reader,
                release_store=self.release_store,
                confirmation_store=ChannelReleaseConfirmationStore(
                    token_factory=lambda: next(self.tokens)
                ),
                audit_store=self.audit_store,
            )
        )
        self.client = TestClient(
            create_dashboard_app(
                EmptyRunReader(),
                publication_reader=self.reader,
                publication_audit_services=DashboardPublicationAuditServices(
                    identity_verifier=self.verifier,
                    audit_store=self.audit_store,
                ),
                channel_release_repository=self.repository,
                channel_release_service=self.service,
            )
        )

    @property
    def headers(self) -> dict[str, str]:
        return {"X-Goog-IAP-JWT-Assertion": "signed-iap-assertion"}

    def confirm(self, transition: str, **extra: str) -> str:
        response = self.client.post(
            PUBLICATION_PATH + "/release/confirm",
            data={"transition": transition, **extra},
            headers=self.headers,
        )
        if response.status_code != 200:
            raise AssertionError(response.text)
        match = re.search(r'name="confirmation_token" value="([^"]+)"', response.text)
        if match is None:
            raise AssertionError("confirmation token missing")
        return match.group(1)


class DashboardChannelReleaseRouteTests(unittest.TestCase):
    def test_release_routes_are_absent_without_service_and_iap_audit(self) -> None:
        reader = FakePublicationReader(_release_publication())
        repository = DashboardChannelReleaseRepository(FakeReleaseStore())
        app = create_dashboard_app(
            EmptyRunReader(),
            publication_reader=reader,
            channel_release_repository=repository,
        )

        paths = {route.path for route in app.routes}

        self.assertFalse(any("/release/" in path for path in paths))
        response = TestClient(app).get(PUBLICATION_PATH)
        self.assertNotIn("외부 자동 게시 없음", response.text)

    def test_detail_shows_manual_distribution_only_release_panel(self) -> None:
        harness = RouteHarness()
        library = harness.client.get("/library?date_kst=2026-08-03")
        response = harness.client.get(PUBLICATION_PATH)

        self.assertIn("Release", library.text)
        self.assertIn("검토 요청", response.text)
        self.assertIn("외부 자동 게시 없음", response.text)
        self.assertIn("HTML / PDF", response.text)
        self.assertIn(PUBLICATION_PATH + "/download/pdf", response.text)
        self.assertNotIn("Instagram 게시", response.text)
        self.assertNotIn("YouTube 업로드", response.text)

    def test_approval_route_requires_iap_before_confirmation_or_write(self) -> None:
        harness = RouteHarness()

        response = harness.client.post(
            PUBLICATION_PATH + "/release/approve",
            data={"confirmation_token": "approve-token"},
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(harness.release_store.objects, {})

    def test_request_review_uses_one_confirmation_then_redirects(self) -> None:
        harness = RouteHarness()

        with patch.dict(os.environ, {"DASHBOARD_IAP_AUDIENCE": "server-audience"}):
            token = harness.confirm(
                "REQUEST_REVIEW",
                channels="html_pdf",
                review_note="<script>unsafe</script>",
            )
            confirmation = harness.client.post(
                PUBLICATION_PATH + "/release/request-review",
                data={"confirmation_token": token},
                headers=harness.headers,
                follow_redirects=False,
            )

        self.assertEqual(confirmation.status_code, 303)
        self.assertEqual(len(harness.release_store.objects), 1)
        payload = json.loads(next(iter(harness.release_store.objects.values())))
        self.assertEqual(payload["state"], "NEEDS_REVIEW")
        self.assertEqual(payload["channels"], ["html_pdf"])
        self.assertEqual(payload["review_note"], "<script>unsafe</script>")
        detail = harness.client.get(PUBLICATION_PATH)
        self.assertIn("&lt;script&gt;unsafe&lt;/script&gt;", detail.text)
        self.assertNotIn("<script>unsafe</script>", detail.text)

    def test_state_flow_exposes_only_manual_approve_then_reset(self) -> None:
        harness = RouteHarness()
        with patch.dict(os.environ, {"DASHBOARD_IAP_AUDIENCE": "server-audience"}):
            review = harness.confirm("REQUEST_REVIEW", channels="html_pdf")
            harness.client.post(
                PUBLICATION_PATH + "/release/request-review",
                data={"confirmation_token": review},
                headers=harness.headers,
            )
            requested = harness.client.get(PUBLICATION_PATH)
            approve = harness.confirm("APPROVE")
            harness.client.post(
                PUBLICATION_PATH + "/release/approve",
                data={"confirmation_token": approve},
                headers=harness.headers,
            )
            approved = harness.client.get(PUBLICATION_PATH)
            reset = harness.confirm("RESET")
            harness.client.post(
                PUBLICATION_PATH + "/release/reset",
                data={"confirmation_token": reset},
                headers=harness.headers,
            )

        self.assertIn("수동 배포 승인", requested.text)
        self.assertNotIn("승인 철회", requested.text)
        self.assertIn("승인 철회", approved.text)
        self.assertEqual(len(harness.release_store.objects), 3)
        self.assertEqual(len(harness.audit_store.events), 3)

    def test_stale_or_replayed_confirmation_returns_generic_conflict_page(self) -> None:
        harness = RouteHarness()
        with patch.dict(os.environ, {"DASHBOARD_IAP_AUDIENCE": "server-audience"}):
            token = harness.confirm("REQUEST_REVIEW", channels="html_pdf")
            first = harness.client.post(
                PUBLICATION_PATH + "/release/request-review",
                data={"confirmation_token": token},
                headers=harness.headers,
                follow_redirects=False,
            )
            replay = harness.client.post(
                PUBLICATION_PATH + "/release/request-review",
                data={"confirmation_token": token},
                headers=harness.headers,
            )

        self.assertEqual(first.status_code, 303)
        self.assertEqual(replay.status_code, 409)
        self.assertNotIn(token, replay.text)
        self.assertNotIn("confirmation_not_found", replay.text)
        self.assertEqual(len(harness.release_store.objects), 1)

    def test_persistence_failure_returns_generic_unavailable_page(self) -> None:
        harness = RouteHarness()
        harness.release_store.fail_create = True
        with patch.dict(os.environ, {"DASHBOARD_IAP_AUDIENCE": "server-audience"}):
            token = harness.confirm("REQUEST_REVIEW", channels="html_pdf")
            response = harness.client.post(
                PUBLICATION_PATH + "/release/request-review",
                data={"confirmation_token": token},
                headers=harness.headers,
            )

        self.assertEqual(response.status_code, 503)
        self.assertNotIn(token, response.text)
        self.assertNotIn("credential-like", response.text)
        self.assertEqual(harness.audit_store.events, [])


if __name__ == "__main__":
    unittest.main()
