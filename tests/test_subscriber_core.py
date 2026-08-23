from __future__ import annotations

import base64
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import uuid
import unittest

from fastapi.testclient import TestClient

from market_briefing.subscriber_core_app import InMemoryLifecycleOutcomeStore, SubscriberCoreConfigurationError, SubscriberCoreServices, VerifiedAsset, VerifiedCaller, VerifiedRelease, create_subscriber_core_app
from market_briefing.subscriber_audit import SubscriberAuditEvent, sha256_secret_reference
from market_briefing.subscriber_audit_storage import InMemorySubscriberAuditStore, SubscriberActivityReadModel, SubscriberActivitySummary
from market_briefing.subscriber_local_store import LocalSubscriberStateStore
from market_briefing.subscriber_readiness import not_ready_readiness
from market_briefing.subscriber_freshness import FreshnessCheck, SubscriberFreshnessReport
from market_briefing.subscriber_freshness import SubscriberPublicationFreshnessMonitor
from market_briefing.subscriber_freshness_scheduled import (
    SubscriberFreshnessRunResult,
    SubscriberFreshnessScheduleRequest,
    SubscriberFreshnessScheduledRunner,
)
from market_briefing.durable_idempotency import FileIdempotencyStore


NOW = datetime(2026, 8, 1, tzinfo=timezone.utc)


def invite_body(key: str = "invite-request-1"):
    return {"idempotency_key": key}


class KeyRing:
    def current(self): return ("key-1", b"x" * 32)
    def verify_keys(self): return (("key-1", b"x" * 32),)


class Caller:
    def verify(self, value):
        values = {
            "admin": VerifiedCaller("dashboard_admin", "admin-1", "aud", "dash-sa", NOW + timedelta(hours=1)),
            "web": VerifiedCaller("subscriber_web", "web-1", "aud", "web-sa", NOW + timedelta(hours=1)),
            "scheduler": VerifiedCaller("subscriber_scheduler", "scheduler-1", "aud", "scheduler-sa", NOW + timedelta(hours=1)),
        }
        return values.get(value)


class Audit:
    def __init__(self): self.events = []
    def append_create_only(self, event): self.events.append(event)


class Activity:
    def activity_for_subscriber(self, *, subscriber_id, now, limit):
        return (
            SubscriberActivitySummary(
                subscriber_id=subscriber_id,
                action="access_authorized",
                publication_id=None,
                event_count=1,
                last_seen=now,
            ),
        )


class ReadState:
    def __init__(self): self.read: set[tuple[str, str]] = set(); self.available = True
    def is_read(self, *, subscriber_id, issue_id):
        if not self.available: raise RuntimeError("down")
        return (subscriber_id, issue_id) in self.read
    def mark_read(self, *, subscriber_id, issue_id):
        if not self.available: raise RuntimeError("down")
        self.read.add((subscriber_id, issue_id))


class Publication:
    def __init__(self): self.admin_calls = 0
    def _release(self, public_version_id):
        if public_version_id not in {"release-1", "release-2"}: return None
        import hashlib
        monthly = public_version_id == "release-2"
        return VerifiedRelease("monthly-2026-08-01" if monthly else "weekly-2026-08-01", public_version_id, NOW.date(), "PUBLISHED", "Monthly" if monthly else "Approved", "2026-08-01", "Monthly short" if monthly else "Short", "cover", "Disclosure", hashlib.sha256(b"<p>safe</p>").hexdigest(), hashlib.sha256(b"%PDF").hexdigest())
    def get(self, public_version_id, now): return self._release(public_version_id)
    def current(self, issue_id, now):
        item = self._release("release-1")
        return item if item and item.issue_id == issue_id else None
    def recent(self, now, limit): return (self._release("release-1"), self._release("release-2"))
    def read_verified_asset(self, release, asset_id):
        import hashlib
        payload = b"<p>safe</p>" if asset_id == "html" else b"%PDF"
        return VerifiedAsset(release.public_version_id, asset_id, "text/html; charset=utf-8" if asset_id == "html" else "application/pdf", hashlib.sha256(payload).hexdigest(), payload)
    def publish(self, *, actor, approval_id, idempotency_key): self.admin_calls += 1; return {"state": "PUBLISHED"}
    def withdraw(self, *, actor, public_version_id, reason_code): self.admin_calls += 1; return {"state": "WITHDRAWN"}


def services(*, activity=None, rate_limiter=None):
    values = dict(
        state=LocalSubscriberStateStore(clock=lambda: NOW), publication=Publication(), audit=Audit(), activity=activity or Activity(), read_state=ReadState(), lifecycle_outcomes=InMemoryLifecycleOutcomeStore(),
        token_keys=KeyRing(), caller_verifier=Caller(), expected_audience="aud", dashboard_service_accounts=frozenset({"dash-sa"}), web_service_accounts=frozenset({"web-sa"}), clock=lambda: NOW,
    )
    if rate_limiter is not None:
        values["rate_limiter"] = rate_limiter
    return SubscriberCoreServices(**values)


class SubscriberCoreTests(unittest.TestCase):
    def setUp(self):
        self.svc = services()
        self.client = TestClient(create_subscriber_core_app(self.svc))

    def request(self, method, path, *, role="admin", **kwargs):
        headers = {"X-Core-Caller": role}
        headers.update(kwargs.pop("headers", {}))
        return self.client.request(method, path, headers=headers, **kwargs)

    def test_unknown_caller_gets_generic_unauthorized(self):
        response = self.client.get("/core/library")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), {"detail": "unauthorized"})

    def test_cloud_services_reject_single_process_rate_limiter(self):
        with self.assertRaisesRegex(SubscriberCoreConfigurationError, "cloud_requires_distributed_rate_limiter"):
            replace(services(), app_env="cloud")

    def test_readyz_returns_503_with_bounded_dependency_categories(self):
        client = TestClient(
            create_subscriber_core_app(
                replace(self.svc, readiness=lambda: not_ready_readiness("firestore", "firestore"))
            )
        )

        response = client.get("/readyz")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.json(),
            {"status": "not_ready", "failed_checks": ["firestore"]},
        )

    def test_publication_freshness_is_dashboard_admin_only(self):
        report = SubscriberFreshnessReport(
            evaluated_date=NOW.date(),
            status="fresh",
            checks=(
                FreshnessCheck(
                    briefing_type="weekly",
                    status="fresh",
                    evaluated_date=NOW.date(),
                    max_age_days=14,
                    latest_issue_date=NOW.date(),
                    age_days=0,
                    release_count=1,
                ),
                FreshnessCheck(
                    briefing_type="monthly",
                    status="fresh",
                    evaluated_date=NOW.date(),
                    max_age_days=45,
                    latest_issue_date=NOW.date(),
                    age_days=0,
                    release_count=1,
                ),
            ),
            event_digest="a" * 64,
        )
        client = TestClient(
            create_subscriber_core_app(
                replace(self.svc, freshness_monitor=lambda: report)
            )
        )

        admin = client.get(
            "/core/ops/publication-freshness",
            headers={"X-Core-Caller": "admin"},
        )
        subscriber = client.get(
            "/core/ops/publication-freshness",
            headers={"X-Core-Caller": "web"},
        )

        self.assertEqual(admin.status_code, 200)
        self.assertEqual(admin.json()["status"], "fresh")
        self.assertEqual(subscriber.status_code, 403)
        self.assertNotIn("raw", admin.text)

    def test_publication_freshness_without_monitor_is_generic_503(self):
        response = self.client.get(
            "/core/ops/publication-freshness",
            headers={"X-Core-Caller": "admin"},
        )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"detail": "freshness_unavailable"})

    def test_scheduled_freshness_accepts_dashboard_admin_and_scheduler_only(self):
        result = SubscriberFreshnessRunResult(
            status="completed",
            schedule_key="both",
            execution_key_digest="b" * 64,
            evaluated_date=NOW.date(),
            freshness_status="fresh",
            report_digest="c" * 64,
        )
        calls: list[SubscriberFreshnessScheduleRequest] = []

        def schedule(request: SubscriberFreshnessScheduleRequest) -> SubscriberFreshnessRunResult:
            calls.append(request)
            return result

        client = TestClient(
            create_subscriber_core_app(replace(self.svc, freshness_scheduler=schedule))
        )
        admin = client.post(
            "/core/ops/publication-freshness/scheduled",
            headers={"X-Core-Caller": "admin"},
            json={"schedule_key": "both", "idempotency_key": "operator-run-1"},
        )
        subscriber = client.post(
            "/core/ops/publication-freshness/scheduled",
            headers={"X-Core-Caller": "web"},
            json={"schedule_key": "both", "idempotency_key": "operator-run-1"},
        )
        scheduler = TestClient(
            create_subscriber_core_app(
                replace(self.svc, scheduler_service_accounts=frozenset({"scheduler-sa"}), freshness_scheduler=schedule)
            )
        ).post(
            "/core/ops/publication-freshness/scheduled",
            headers={"X-Core-Caller": "scheduler"},
            json={"schedule_key": "both", "idempotency_key": "scheduler-run-1"},
        )

        self.assertEqual(admin.status_code, 200)
        self.assertEqual(admin.json()["status"], "completed")
        self.assertEqual(calls[0].schedule_key, "both")
        self.assertEqual(subscriber.status_code, 403)
        self.assertEqual(scheduler.status_code, 200)
        self.assertNotIn("operator-run-1", admin.text)

    def test_scheduler_cannot_invoke_subscriber_mutation(self):
        client = TestClient(
            create_subscriber_core_app(
                replace(self.svc, scheduler_service_accounts=frozenset({"scheduler-sa"}))
            )
        )

        response = client.post(
            "/core/subscribers",
            headers={"X-Core-Caller": "scheduler"},
            json={"subscriber_id": "sub-1", "display_label": "A", "access_expires_at": (NOW + timedelta(days=5)).isoformat()},
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.svc.publication.admin_calls, 0)

    def test_scheduler_authorization_bearer_rehearses_idempotent_route(self):
        with TemporaryDirectory() as temp_dir:
            monitor = SubscriberPublicationFreshnessMonitor(
                reader=self.svc.publication,
                clock=lambda: NOW.date(),
            )
            runner = SubscriberFreshnessScheduledRunner(
                monitor=monitor.evaluate,
                idempotency_store=FileIdempotencyStore(Path(temp_dir)),
            )
            client = TestClient(
                create_subscriber_core_app(
                    replace(
                        self.svc,
                        scheduler_service_accounts=frozenset({"scheduler-sa"}),
                        freshness_scheduler=runner.run,
                    )
                )
            )
            request = {"schedule_key": "both", "idempotency_key": "scheduler-http-1"}

            first = client.post(
                "/core/ops/publication-freshness/scheduled",
                headers={"Authorization": "Bearer scheduler"},
                json=request,
            )
            duplicate = client.post(
                "/core/ops/publication-freshness/scheduled",
                headers={"Authorization": "Bearer scheduler"},
                json=request,
            )

            self.assertEqual(first.status_code, 200)
            self.assertEqual(first.json()["status"], "completed")
            self.assertEqual(duplicate.status_code, 200)
            self.assertEqual(duplicate.json()["status"], "duplicate")

    def test_authorization_takes_precedence_and_malformed_bearer_fails_closed(self):
        result = SubscriberFreshnessRunResult(
            status="completed",
            schedule_key="both",
            execution_key_digest="d" * 64,
        )
        client = TestClient(
            create_subscriber_core_app(
                replace(
                    self.svc,
                    scheduler_service_accounts=frozenset({"scheduler-sa"}),
                    freshness_scheduler=lambda _request: result,
                )
            )
        )

        valid_authorization = client.post(
            "/core/ops/publication-freshness/scheduled",
            headers={
                "Authorization": "Bearer scheduler",
                "X-Core-Caller": "unknown",
            },
            json={"schedule_key": "both", "idempotency_key": "precedence-1"},
        )
        malformed_authorization = client.post(
            "/core/ops/publication-freshness/scheduled",
            headers={
                "Authorization": "Basic scheduler",
                "X-Core-Caller": "scheduler",
            },
            json={"schedule_key": "both", "idempotency_key": "precedence-2"},
        )

        self.assertEqual(valid_authorization.status_code, 200)
        self.assertEqual(malformed_authorization.status_code, 401)

    def test_expired_scheduler_identity_is_rejected_before_schedule_execution(self):
        verifier = self.svc.caller_verifier
        original = verifier.verify
        verifier.verify = lambda _value: VerifiedCaller(
            "subscriber_scheduler",
            "scheduler-1",
            "aud",
            "scheduler-sa",
            NOW,
        )
        try:
            client = TestClient(
                create_subscriber_core_app(
                    replace(
                        self.svc,
                        scheduler_service_accounts=frozenset({"scheduler-sa"}),
                        freshness_scheduler=lambda _request: self.fail(
                            "expired identity must not execute the runner"
                        ),
                    )
                )
            )
            response = client.post(
                "/core/ops/publication-freshness/scheduled",
                headers={"Authorization": "Bearer expired-scheduler"},
                json={"schedule_key": "both", "idempotency_key": "expired-1"},
            )
        finally:
            verifier.verify = original

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), {"detail": "unauthorized"})

    def test_failed_schedule_result_is_secret_free_and_keeps_generic_http_success(self):
        secret = "provider-internal-detail"
        result = SubscriberFreshnessRunResult(
            status="failed",
            schedule_key="both",
            execution_key_digest="e" * 64,
            error_category="freshness_monitor_error",
        )
        client = TestClient(
            create_subscriber_core_app(
                replace(
                    self.svc,
                    scheduler_service_accounts=frozenset({"scheduler-sa"}),
                    freshness_scheduler=lambda _request: result,
                )
            )
        )

        response = client.post(
            "/core/ops/publication-freshness/scheduled",
            headers={"Authorization": "Bearer scheduler"},
            json={"schedule_key": "both", "idempotency_key": secret},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "failed")
        self.assertNotIn(secret, response.text)
        self.assertNotIn("provider-internal-detail", response.text)

    def test_scheduled_freshness_without_runner_is_generic_503(self):
        response = self.client.post(
            "/core/ops/publication-freshness/scheduled",
            headers={"X-Core-Caller": "admin"},
            json={"schedule_key": "both", "idempotency_key": "operator-run-1"},
        )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"detail": "freshness_schedule_unavailable"})

    def test_scheduled_freshness_rejects_malformed_body_without_reflection(self):
        raw_key = "raw key " + "x" * 3000
        response = self.client.post(
            "/core/ops/publication-freshness/scheduled",
            headers={"X-Core-Caller": "admin"},
            json={"schedule_key": "daily", "idempotency_key": raw_key},
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"detail": "invalid_request"})
        self.assertNotIn(raw_key, response.text)

    def test_wrong_audience_allowlist_expiry_and_missing_admin_actor_are_rejected(self):
        verifier = self.svc.caller_verifier
        original = verifier.verify
        for caller in (
            VerifiedCaller("dashboard_admin", "admin-1", "wrong", "dash-sa", NOW + timedelta(hours=1)),
            VerifiedCaller("dashboard_admin", "admin-1", "aud", "wrong-sa", NOW + timedelta(hours=1)),
            VerifiedCaller("dashboard_admin", "admin-1", "aud", "dash-sa", NOW),
            VerifiedCaller("dashboard_admin", None, "aud", "dash-sa", NOW + timedelta(hours=1)),
        ):
            verifier.verify = lambda _value, caller=caller: caller
            self.assertEqual(self.client.post("/core/subscribers", headers={"X-Core-Caller": "admin"}, json={"subscriber_id": "x", "display_label": "x", "access_expires_at": (NOW + timedelta(days=1)).isoformat()}).status_code, 401 if caller.actor_ref else 403)
        verifier.verify = original

    def test_malformed_secret_is_not_reflected_by_validation_handler(self):
        secret = "secret-not-for-response-" + "x" * 3000
        response = self.request("POST", "/core/invites/consume", role="web", json={"token": secret, "consent_version": "v1"})
        self.assertEqual(response.status_code, 400)
        self.assertNotIn(secret, response.text)

    def test_web_cannot_invoke_admin_mutation(self):
        response = self.request("POST", "/core/subscribers", role="web", json={"subscriber_id": "sub-1", "display_label": "A", "access_expires_at": (NOW + timedelta(days=5)).isoformat()})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.svc.publication.admin_calls, 0)

    def test_invite_is_returned_once_but_raw_token_not_persisted_or_echoed(self):
        created = self.request("POST", "/core/subscribers", json={"subscriber_id": "sub-1", "display_label": "A", "access_expires_at": (NOW + timedelta(days=5)).isoformat()})
        self.assertEqual(created.status_code, 201)
        invited = self.request("POST", "/core/subscribers/sub-1/invites", json=invite_body())
        self.assertEqual(invited.status_code, 201)
        token = invited.json()["invite_token"]
        self.assertNotIn(token, repr(self.svc.state.__dict__))
        bad = self.request("POST", "/core/invites/consume", role="web", json={"token": token + "bad", "consent_version": "v1"})
        self.assertEqual(bad.status_code, 404)
        self.assertNotIn(token, bad.text)

    def test_consume_is_one_time_and_cookie_is_secure(self):
        self.request("POST", "/core/subscribers", json={"subscriber_id": "sub-1", "display_label": "A", "access_expires_at": (NOW + timedelta(days=5)).isoformat()})
        token = self.request("POST", "/core/subscribers/sub-1/invites", json=invite_body()).json()["invite_token"]
        first = self.request("POST", "/core/invites/consume", role="web", json={"token": token, "consent_version": "v1"})
        self.assertEqual(first.status_code, 200)
        self.assertIn("Secure", first.headers["set-cookie"])
        self.assertIn("HttpOnly", first.headers["set-cookie"])
        self.assertIn("Max-Age=", first.headers["set-cookie"])
        self.assertEqual(first.json()["session_expires_at"], (NOW + timedelta(days=30)).isoformat())
        self.assertNotIn("session_token", first.json())
        self.assertEqual(self.request("POST", "/core/invites/consume", role="web", json={"token": token, "consent_version": "v1"}).status_code, 404)

    def test_consume_with_kst_clock_serializes_cookie_expiry(self):
        kst = timezone(timedelta(hours=9))
        self.svc = replace(self.svc, clock=lambda: NOW.astimezone(kst))
        self.client = TestClient(create_subscriber_core_app(self.svc))
        self.request("POST", "/core/subscribers", json={"subscriber_id": "sub-1", "display_label": "A", "access_expires_at": (NOW + timedelta(days=5)).isoformat()})
        token = self.request("POST", "/core/subscribers/sub-1/invites", json=invite_body("kst-cookie")).json()["invite_token"]
        response = self.request("POST", "/core/invites/consume", role="web", json={"token": token, "consent_version": "v1"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("expires=", response.headers["set-cookie"])

    def test_protected_bytes_follow_successful_audit(self):
        self.request("POST", "/core/subscribers", json={"subscriber_id": "sub-1", "display_label": "A", "access_expires_at": (NOW + timedelta(days=5)).isoformat()})
        token = self.request("POST", "/core/subscribers/sub-1/invites", json=invite_body()).json()["invite_token"]
        consumed = self.request("POST", "/core/invites/consume", role="web", json={"token": token, "consent_version": "v1"})
        session = consumed.cookies.get("__Host-msn_subscriber_session")
        response = self.request("GET", "/core/reports/release-1", role="web", headers={"X-Core-Session": session})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"<p>safe</p>")
        self.assertEqual(self.svc.audit.events[-1].action, "access_authorized")
        self.assertEqual(self.svc.audit.events[-1].asset_checksum, self.svc.publication._release("release-1").html_checksum)
        encoded = response.headers["x-subscriber-asset-metadata"]
        decoded = json.loads(
            base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
        )
        self.assertEqual(
            decoded,
            {
                "asset_id": "html",
                "checksum": self.svc.publication._release("release-1").html_checksum,
                "content_length": len(b"<p>safe</p>"),
                "disclosure": "Disclosure",
                "filename": "release-1.html",
                "issue_id": "weekly-2026-08-01",
                "mime_type": "text/html; charset=utf-8",
                "public_version_id": "release-1",
                "release_state": "PUBLISHED",
                "title": "Approved",
            },
        )

    def test_pdf_and_asset_contract_mismatches_never_return_bytes(self):
        self.request("POST", "/core/subscribers", json={"subscriber_id": "sub-1", "display_label": "A", "access_expires_at": (NOW + timedelta(days=5)).isoformat()})
        token = self.request("POST", "/core/subscribers/sub-1/invites", json=invite_body()).json()["invite_token"]
        session = self.request("POST", "/core/invites/consume", role="web", json={"token": token, "consent_version": "v1"}).cookies.get("__Host-msn_subscriber_session")
        original = self.svc.publication.read_verified_asset
        def bad(release, asset_id):
            item = original(release, asset_id)
            return VerifiedAsset("other-version", item.asset_id, item.mime_type, item.checksum, item.payload)
        self.svc.publication.read_verified_asset = bad
        response = self.request("GET", "/core/reports/release-1/pdf", role="web", headers={"X-Core-Session": session})
        self.assertEqual(response.status_code, 503)
        self.assertNotIn(b"PDF", response.content)

    def test_release_object_cross_version_is_rejected_for_html_and_pdf(self):
        self.request("POST", "/core/subscribers", json={"subscriber_id": "sub-1", "display_label": "A", "access_expires_at": (NOW + timedelta(days=5)).isoformat()})
        token = self.request("POST", "/core/subscribers/sub-1/invites", json=invite_body()).json()["invite_token"]
        session = self.request("POST", "/core/invites/consume", role="web", json={"token": token, "consent_version": "v1"}).cookies.get("__Host-msn_subscriber_session")
        original = self.svc.publication.get
        def cross_version(version, now):
            item = original(version, now)
            return item.__class__(item.issue_id, "other-version", item.issue_date, item.state, item.title, item.date_label, item.summary, item.cover, item.disclosure, item.html_checksum, item.pdf_checksum)
        self.svc.publication.get = cross_version
        for path in ("/core/reports/release-1", "/core/reports/release-1/pdf"):
            response = self.request("GET", path, role="web", headers={"X-Core-Session": session})
            self.assertEqual(response.status_code, 404)
            self.assertNotIn(b"safe", response.content)

    def test_committed_lifecycle_with_audit_failure_returns_pending(self):
        def fail(_event): raise RuntimeError("audit down")
        self.svc.audit.append_create_only = fail
        response = self.request("POST", "/core/subscribers", json={"subscriber_id": "pending-sub", "display_label": "A", "access_expires_at": (NOW + timedelta(days=5)).isoformat()})
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json(), {"status": "AUDIT_PENDING", "command": "subscriber_created", "command_id": "pending-sub", "idempotency_key": None})
        self.assertIsNotNone(self.svc.state.get_subscriber("pending-sub"))
        retry = self.request("POST", "/core/subscribers", json={"subscriber_id": "pending-sub", "display_label": "changed", "access_expires_at": (NOW + timedelta(days=5)).isoformat()})
        self.assertEqual(retry.status_code, 202)
        self.assertEqual(retry.json(), response.json())

    def test_teaser_is_allowlisted_and_bounded_invalid_id_is_not_found(self):
        response = self.request("GET", "/core/public-teaser/weekly-2026-08-01", role="web")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.json()), {"issue_id", "public_version_id", "title", "summary", "briefing_type", "date_kst", "cover_url"})
        self.assertEqual(self.request("GET", "/core/reports/" + "x" * 257, role="web").status_code, 404)

    def test_library_is_typed_filtered_and_bounded(self):
        self.request("POST", "/core/subscribers", json={"subscriber_id": "sub-1", "display_label": "A", "access_expires_at": (NOW + timedelta(days=5)).isoformat()})
        token = self.request("POST", "/core/subscribers/sub-1/invites", json=invite_body()).json()["invite_token"]
        session = self.request("POST", "/core/invites/consume", role="web", json={"token": token, "consent_version": "v1"}).cookies.get("__Host-msn_subscriber_session")
        response = self.request("GET", "/core/library?kind=weekly&page=1&query=Approved", role="web", headers={"X-Core-Session": session})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.json()), {"items", "page", "has_next"})
        self.assertEqual(response.json()["items"][0]["briefing_type"], "weekly_strategy_report")
        self.assertEqual(self.request("GET", "/core/library?page=10001", role="web", headers={"X-Core-Session": session}).status_code, 400)

    def test_sessions_are_scoped_to_current_subscriber(self):
        def create_session(subscriber_id):
            self.request("POST", "/core/subscribers", json={"subscriber_id": subscriber_id, "display_label": subscriber_id, "access_expires_at": (NOW + timedelta(days=5)).isoformat()})
            token = self.request("POST", f"/core/subscribers/{subscriber_id}/invites", json=invite_body(subscriber_id)).json()["invite_token"]
            return self.request("POST", "/core/invites/consume", role="web", json={"token": token, "consent_version": "v1"}).cookies.get("__Host-msn_subscriber_session")
        first, second = create_session("sub-1"), create_session("sub-2")
        first_id, second_id = first.split(".", 1)[0], second.split(".", 1)[0]
        listed = self.request("GET", "/core/sessions", role="web", headers={"X-Core-Session": first})
        self.assertEqual(listed.status_code, 200)
        self.assertEqual([item["session_id"] for item in listed.json()["items"]], [first_id])
        self.assertEqual(self.request("POST", f"/core/sessions/{second_id}/revoke", role="web", headers={"X-Core-Session": first}, json={}).status_code, 404)
        self.assertEqual(self.request("GET", "/core/reports/release-1", role="web", headers={"X-Core-Session": second}).status_code, 200)

    def test_unread_is_subscriber_scoped_and_protected_delivery_marks_read(self):
        def create_session(subscriber_id):
            self.request("POST", "/core/subscribers", json={"subscriber_id": subscriber_id, "display_label": subscriber_id, "access_expires_at": (NOW + timedelta(days=5)).isoformat()})
            token = self.request("POST", f"/core/subscribers/{subscriber_id}/invites", json=invite_body(subscriber_id)).json()["invite_token"]
            return self.request("POST", "/core/invites/consume", role="web", json={"token": token, "consent_version": "v1"}).cookies.get("__Host-msn_subscriber_session")
        first, second = create_session("sub-1"), create_session("sub-2")
        first_unread = self.request("GET", "/core/library?kind=unread", role="web", headers={"X-Core-Session": first}).json()["items"]
        self.assertEqual({item["briefing_type"] for item in first_unread}, {"weekly_strategy_report", "monthly_strategy_report"})
        self.assertEqual(self.request("GET", "/core/reports/release-1", role="web", headers={"X-Core-Session": first}).status_code, 200)
        remaining = self.request("GET", "/core/library?kind=unread", role="web", headers={"X-Core-Session": first}).json()["items"]
        self.assertEqual([item["public_version_id"] for item in remaining], ["release-2"])
        isolated = self.request("GET", "/core/library?kind=unread", role="web", headers={"X-Core-Session": second}).json()["items"]
        self.assertEqual({item["public_version_id"] for item in isolated}, {"release-1", "release-2"})

    def test_unread_and_delivery_fail_closed_when_read_state_is_unavailable(self):
        self.request("POST", "/core/subscribers", json={"subscriber_id": "sub-1", "display_label": "A", "access_expires_at": (NOW + timedelta(days=5)).isoformat()})
        token = self.request("POST", "/core/subscribers/sub-1/invites", json=invite_body()).json()["invite_token"]
        session = self.request("POST", "/core/invites/consume", role="web", json={"token": token, "consent_version": "v1"}).cookies.get("__Host-msn_subscriber_session")
        self.svc.read_state.available = False
        self.assertEqual(self.request("GET", "/core/library?kind=unread", role="web", headers={"X-Core-Session": session}).status_code, 503)
        response = self.request("GET", "/core/reports/release-1", role="web", headers={"X-Core-Session": session})
        self.assertEqual(response.status_code, 503)
        self.assertNotIn(b"safe", response.content)

    def test_web_can_revoke_its_session_without_exposing_session_identity(self):
        self.request("POST", "/core/subscribers", json={"subscriber_id": "sub-1", "display_label": "A", "access_expires_at": (NOW + timedelta(days=5)).isoformat()})
        token = self.request("POST", "/core/subscribers/sub-1/invites", json=invite_body()).json()["invite_token"]
        session = self.request("POST", "/core/invites/consume", role="web", json={"token": token, "consent_version": "v1"}).cookies.get("__Host-msn_subscriber_session")
        self.assertEqual(self.request("POST", "/core/sessions/revoke", role="web", headers={"X-Core-Session": session}, json={}).status_code, 204)
        self.assertEqual(self.request("GET", "/core/reports/release-1", role="web", headers={"X-Core-Session": session}).status_code, 404)

    def test_activity_uses_real_subscriber_scoped_ninety_day_reader(self):
        view = SubscriberActivityReadModel(now=lambda: NOW)
        reader = InMemorySubscriberAuditStore(activity_view=view)
        for event in (
            _activity_event("sub-1", "access_authorized", NOW),
            _activity_event("sub-1", "boundary_access", NOW - timedelta(days=90)),
            _activity_event("sub-1", "stale_access", NOW - timedelta(days=91)),
            _activity_event("sub-2", "other_access", NOW),
        ):
            reader.append_create_only(event)
        svc = services(activity=reader)
        client = TestClient(create_subscriber_core_app(svc))
        headers = {"X-Core-Caller": "admin"}
        client.post("/core/subscribers", headers=headers, json={"subscriber_id": "sub-1", "display_label": "A", "access_expires_at": "2026-08-06T00:00:00+00:00"})
        token = client.post("/core/subscribers/sub-1/invites", headers=headers, json={"idempotency_key": "activity-invite"}).json()["invite_token"]
        session = client.post("/core/invites/consume", headers={"X-Core-Caller": "web"}, json={"token": token, "consent_version": "v1"}).cookies.get("__Host-msn_subscriber_session")

        response = client.get("/core/activity", headers={"X-Core-Caller": "web", "X-Core-Session": session})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            {item["action"] for item in response.json()["items"]},
            {"access_authorized", "boundary_access"},
        )
        self.assertTrue(all("subscriber_id" not in item for item in response.json()["items"]))

    def test_activity_reader_failure_and_invalid_scope_fail_closed(self):
        class FailingActivity:
            def activity_for_subscriber(self, **_kwargs):
                raise OSError("read model unavailable")
        class StaleActivity:
            def activity_for_subscriber(self, *, subscriber_id, now, limit):
                return (
                    SubscriberActivitySummary(
                        subscriber_id="other-subscriber",
                        action="access_authorized",
                        publication_id=None,
                        event_count=1,
                        last_seen=now - timedelta(days=91),
                    ),
                )
        for activity in (FailingActivity(), StaleActivity()):
            svc = services(activity=activity)
            client = TestClient(create_subscriber_core_app(svc))
            headers = {"X-Core-Caller": "admin"}
            client.post("/core/subscribers", headers=headers, json={"subscriber_id": "sub-1", "display_label": "A", "access_expires_at": "2026-08-06T00:00:00+00:00"})
            token = client.post("/core/subscribers/sub-1/invites", headers=headers, json={"idempotency_key": "activity-fail"}).json()["invite_token"]
            session = client.post("/core/invites/consume", headers={"X-Core-Caller": "web"}, json={"token": token, "consent_version": "v1"}).cookies.get("__Host-msn_subscriber_session")
            response = client.get("/core/activity", headers={"X-Core-Caller": "web", "X-Core-Session": session})
            self.assertEqual(response.status_code, 503)
            self.assertNotIn("access_authorized", response.text)

    def test_activity_reader_same_day_future_summary_fails_closed(self):
        class SameDayFutureActivity:
            def activity_for_subscriber(self, *, subscriber_id, now, limit):
                return (
                    SubscriberActivitySummary(
                        subscriber_id=subscriber_id,
                        action="future_access",
                        publication_id=None,
                        event_count=1,
                        last_seen=now + timedelta(hours=1),
                    ),
                )

        svc = services(activity=SameDayFutureActivity())
        client = TestClient(create_subscriber_core_app(svc))
        headers = {"X-Core-Caller": "admin"}
        client.post("/core/subscribers", headers=headers, json={"subscriber_id": "sub-1", "display_label": "A", "access_expires_at": "2026-08-06T00:00:00+00:00"})
        token = client.post("/core/subscribers/sub-1/invites", headers=headers, json={"idempotency_key": "activity-future"}).json()["invite_token"]
        session = client.post("/core/invites/consume", headers={"X-Core-Caller": "web"}, json={"token": token, "consent_version": "v1"}).cookies.get("__Host-msn_subscriber_session")

        response = client.get("/core/activity", headers={"X-Core-Caller": "web", "X-Core-Session": session})

        self.assertEqual(response.status_code, 503)
        self.assertNotIn("future_access", response.text)

    def test_core_rate_limits_html_pdf_and_search_by_subscriber(self):
        from market_briefing.subscriber_rate_limit import RateLimitDecision

        class DenyLimiter:
            def __init__(self): self.calls = []
            def check(self, *, rule, subject_key, now):
                self.calls.append((rule.name, subject_key, now))
                return RateLimitDecision(allowed=False, retry_after=29)
        limiter = DenyLimiter()
        svc = services(rate_limiter=limiter)
        def forbidden_asset_read(*_args, **_kwargs):
            raise AssertionError("rate limit must run before asset read")
        svc.publication.read_verified_asset = forbidden_asset_read
        client = TestClient(create_subscriber_core_app(svc))
        admin = {"X-Core-Caller": "admin"}
        client.post("/core/subscribers", headers=admin, json={"subscriber_id": "sub-1", "display_label": "A", "access_expires_at": "2026-08-06T00:00:00+00:00"})
        token = client.post("/core/subscribers/sub-1/invites", headers=admin, json={"idempotency_key": "rate-invite"}).json()["invite_token"]
        session = client.post("/core/invites/consume", headers={"X-Core-Caller": "web"}, json={"token": token, "consent_version": "v1"}).cookies.get("__Host-msn_subscriber_session")
        web = {"X-Core-Caller": "web", "X-Core-Session": session}

        responses = (
            client.get("/core/reports/release-1", headers=web),
            client.get("/core/reports/release-1/pdf", headers=web),
            client.get("/core/library?query=Approved", headers=web),
        )
        self.assertEqual([response.status_code for response in responses], [429, 429, 429])
        self.assertEqual([response.headers["retry-after"] for response in responses], ["29", "29", "29"])
        self.assertEqual(
            [(name, subject) for name, subject, _now in limiter.calls],
            [("protected_html", "sub-1"), ("pdf", "sub-1"), ("search", "sub-1")],
        )


def _activity_event(subscriber_id: str, action: str, occurred_at: datetime) -> SubscriberAuditEvent:
    return SubscriberAuditEvent(
        event_id=str(uuid.uuid4()),
        occurred_at=occurred_at,
        request_id=uuid.uuid4().hex,
        actor_type="subscriber",
        actor_ref_hash=sha256_secret_reference("subscriber", subscriber_id),
        action=action,
        result="success",
        subscriber_id=subscriber_id,
    )
