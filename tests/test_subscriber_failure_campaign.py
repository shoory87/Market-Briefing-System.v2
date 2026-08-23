from __future__ import annotations

from datetime import datetime, timezone
import unittest

from fastapi.testclient import TestClient

from market_briefing.subscriber_core_app import create_subscriber_core_app
from market_briefing.subscriber_core_client import CoreHttpResponse, SubscriberCoreHttpClient
from market_briefing.subscriber_publication import SubscriberReleaseCoordinator
from market_briefing.subscriber_publication_storage import InMemorySubscriberPublicationStorage
from market_briefing.subscriber_web_app import SubscriberWebServices, create_subscriber_web_app
from tests.test_subscriber_core import services
from tests.test_subscriber_publication import _source


class SubscriberFailureCampaignTests(unittest.TestCase):
    def test_core_timeout_becomes_generic_web_failure_without_detail(self) -> None:
        class Provider:
            def id_token(self, *, audience: str) -> str:
                return audience

        class TimeoutTransport:
            def request(self, **_kwargs: str) -> CoreHttpResponse:
                raise TimeoutError("core timeout")

        core = SubscriberCoreHttpClient(
            base_url="https://core.internal",
            audience="core-audience",
            token_provider=Provider(),
            transport=TimeoutTransport(),
        )
        web = TestClient(
            create_subscriber_web_app(
                SubscriberWebServices(
                    core=core,
                    public_host="briefings.example.com",
                    app_host="app.briefings.example.com",
                    https_enabled=True,
                )
            )
        )

        response = web.get(
            "/reports/release-1",
            headers={"host": "app.briefings.example.com"},
            cookies={"__Host-msn_subscriber_session": "session-secret"},
        )

        self.assertEqual(response.status_code, 404)
        self.assertNotIn("core timeout", response.text)

    def test_withdrawal_survives_coordinator_recreation_with_shared_storage(self) -> None:
        source, identity = _source()
        storage = InMemorySubscriberPublicationStorage()
        first = SubscriberReleaseCoordinator(
            source=source,
            storage=storage,
            now=lambda: datetime(2026, 8, 3, 12, tzinfo=timezone.utc),
        )
        approval = first.approve(actor="iap-admin", identity=identity)
        release = first.publish(
            actor="iap-admin", approval_id=approval.approval_id, idempotency_key="restart-shaped"
        )

        recreated = SubscriberReleaseCoordinator(source=source, storage=storage)
        withdrawn = recreated.withdraw(
            actor="iap-admin", public_version_id=release.public_version_id, reason_code="CORRECTION"
        )

        self.assertEqual(withdrawn.state, "WITHDRAWN")
        self.assertEqual(storage.get_release(release.public_version_id).state, "WITHDRAWN")

    def test_managed_hmac_key_outage_fails_closed_without_echoing_token(self) -> None:
        service = services()
        core = TestClient(create_subscriber_core_app(service))
        admin_headers = {"X-Core-Caller": "admin"}
        created = core.post(
            "/core/subscribers",
            headers=admin_headers,
            json={
                "subscriber_id": "hmac-outage",
                "display_label": "HMAC outage",
                "access_expires_at": "2026-08-06T00:00:00+00:00",
            },
        )
        self.assertEqual(created.status_code, 201)
        token = core.post(
            "/core/subscribers/hmac-outage/invites",
            headers=admin_headers,
            json={"idempotency_key": "hmac-outage-invite"},
        ).json()["invite_token"]

        class ManagedKeyUnavailableError(Exception):
            pass

        def unavailable() -> tuple[tuple[str, bytes], ...]:
            raise ManagedKeyUnavailableError

        service.token_keys.verify_keys = unavailable
        response = core.post(
            "/core/invites/consume",
            headers={"X-Core-Caller": "web"},
            json={"token": token, "consent_version": "v1"},
        )

        self.assertEqual(response.status_code, 404)
        self.assertNotIn(token, response.text)


if __name__ == "__main__":
    unittest.main()
