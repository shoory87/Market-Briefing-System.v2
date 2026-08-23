from __future__ import annotations

from threading import Barrier, Thread
import unittest

from tests.test_subscriber_core import NOW, services
from fastapi.testclient import TestClient
from market_briefing.subscriber_core_app import create_subscriber_core_app


class FailureInjectionTests(unittest.TestCase):
    def test_audit_failure_never_returns_protected_bytes(self):
        svc = services()
        client = TestClient(create_subscriber_core_app(svc))
        headers = {"X-Core-Caller": "admin"}
        client.post("/core/subscribers", headers=headers, json={"subscriber_id": "sub-1", "display_label": "A", "access_expires_at": "2026-08-06T00:00:00+00:00"})
        token = client.post("/core/subscribers/sub-1/invites", headers=headers, json={"idempotency_key": "invite-a"}).json()["invite_token"]
        session = client.post("/core/invites/consume", headers={"X-Core-Caller": "web"}, json={"token": token, "consent_version": "v1"}).cookies.get("__Host-msn_subscriber_session")
        def fail(event): raise RuntimeError("offline")
        svc.audit.append_create_only = fail
        response = client.get("/core/reports/release-1", headers={"X-Core-Caller": "web", "X-Core-Session": session})
        self.assertEqual(response.status_code, 503)
        self.assertNotIn(b"safe", response.content)

    def test_network_and_external_call_counters_stay_zero(self):
        from market_briefing.subscriber_web_container_smoke import run_smoke

        counters = run_smoke()
        self.assertEqual(
            counters.__dict__,
            {
                "gcp_mutation_count": 0,
                "external_publication_count": 0,
                "telegram_api_call_count": 0,
                "email_api_call_count": 0,
                "payment_api_call_count": 0,
            },
        )

    def test_invite_audit_pending_is_persisted_and_retry_does_not_issue_another_token(self):
        svc = services(); client = TestClient(create_subscriber_core_app(svc))
        headers = {"X-Core-Caller": "admin"}
        self.assertEqual(client.post("/core/subscribers", headers=headers, json={"subscriber_id": "sub-1", "display_label": "A", "access_expires_at": "2026-08-06T00:00:00+00:00"}).status_code, 201)
        def fail(_event): raise RuntimeError("audit down")
        svc.audit.append_create_only = fail
        body = {"idempotency_key": "invite-pending-1"}
        first = client.post("/core/subscribers/sub-1/invites", headers=headers, json=body)
        self.assertEqual(first.status_code, 202)
        self.assertEqual(len(svc.state._invites), 1)
        second = client.post("/core/subscribers/sub-1/invites", headers=headers, json=body)
        self.assertEqual(second.status_code, 202)
        self.assertEqual(second.json(), first.json())
        self.assertEqual(len(svc.state._invites), 1)

    def test_successful_invite_retry_is_redacted_and_never_mints_a_second_token(self):
        svc = services(); client = TestClient(create_subscriber_core_app(svc))
        headers = {"X-Core-Caller": "admin"}
        client.post("/core/subscribers", headers=headers, json={"subscriber_id": "sub-1", "display_label": "A", "access_expires_at": "2026-08-06T00:00:00+00:00"})
        body = {"idempotency_key": "invite-success-1"}

        first = client.post("/core/subscribers/sub-1/invites", headers=headers, json=body)
        token = first.json()["invite_token"]
        second = client.post("/core/subscribers/sub-1/invites", headers=headers, json=body)

        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(
            second.json(),
            {
                "status": "SUCCEEDED",
                "command": "invite_created",
                "command_id": "sub-1",
                "idempotency_key": "invite-success-1",
                "secret_disposition": "NOT_REPLAYED",
            },
        )
        self.assertEqual(len(svc.state._invites), 1)
        self.assertNotIn(token, repr(svc.lifecycle_outcomes.__dict__))

    def test_failed_invite_attempt_is_terminal_and_retry_does_not_mint(self):
        svc = services(); client = TestClient(create_subscriber_core_app(svc))
        headers = {"X-Core-Caller": "admin"}
        client.post("/core/subscribers", headers=headers, json={"subscriber_id": "sub-1", "display_label": "A", "access_expires_at": "2026-08-06T00:00:00+00:00"})
        calls = 0
        def fail_create(_invite, _secret_hmac):
            nonlocal calls
            calls += 1
            raise OSError("state unavailable")
        svc.state.create_invite = fail_create
        body = {"idempotency_key": "invite-failure-1"}

        first = client.post("/core/subscribers/sub-1/invites", headers=headers, json=body)
        second = client.post("/core/subscribers/sub-1/invites", headers=headers, json=body)

        self.assertEqual(first.status_code, 503)
        self.assertEqual(second.status_code, 503)
        self.assertEqual(second.content, first.content)
        self.assertEqual(
            first.json(),
            {
                "status": "FAILED",
                "command": "invite_created",
                "command_id": "sub-1",
                "idempotency_key": "invite-failure-1",
                "secret_disposition": "NOT_AVAILABLE",
            },
        )
        self.assertEqual(calls, 1)
        self.assertEqual(len(svc.state._invites), 0)

    def test_concurrent_same_key_invite_requests_create_one_secret(self):
        svc = services(); app = create_subscriber_core_app(svc)
        client = TestClient(app); headers = {"X-Core-Caller": "admin"}
        client.post("/core/subscribers", headers=headers, json={"subscriber_id": "sub-1", "display_label": "A", "access_expires_at": "2026-08-06T00:00:00+00:00"})
        barrier = Barrier(2)
        results = []
        def create() -> None:
            barrier.wait()
            with TestClient(app) as worker:
                results.append(worker.post("/core/subscribers/sub-1/invites", headers=headers, json={"idempotency_key": "invite-concurrent-1"}))
        workers = [Thread(target=create), Thread(target=create)]
        for worker in workers: worker.start()
        for worker in workers: worker.join()

        self.assertEqual(len(svc.state._invites), 1)
        self.assertEqual(sum("invite_token" in result.json() for result in results), 1)
        self.assertEqual(sum(result.status_code == 201 for result in results), 1)
        self.assertIn(next(result.status_code for result in results if result.status_code != 201), {200, 202})
