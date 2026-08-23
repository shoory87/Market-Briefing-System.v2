# Task 5 — Subscriber Audit Report

## Scope completed

- Added immutable, extra-forbidden `SubscriberAuditEvent` records with safe SHA-256 references only.
- Added deterministic create-only local and GCS-shaped audit sinks.  The GCS-shaped sink uses canonical bounded JSON, `content_type="application/json"`, and `if_generation_match=0`; duplicate generation raises only `audit_duplicate`.
- Added an isolated subscriber-safe 90-day activity projection.  It does not retain actor/session references or content hashes and cannot mutate original audit records.
- Added the protected-delivery boundary: protected payloads are made available only after a successful audit append.  Audit failure returns `audit_failed` with `delivery_not_attempted` and no payload. `AUDIT_PENDING` is accepted only for an explicit `withdrawal` event.

## Focused verification

Command run:

```text
python -m unittest tests.test_subscriber_audit -v
```

Exact result:

```text
test_activity_view_excludes_events_older_than_ninety_days (tests.test_subscriber_audit.SubscriberAuditTests.test_activity_view_excludes_events_older_than_ninety_days) ... ok
test_event_is_frozen_validated_and_serializes_only_safe_references (tests.test_subscriber_audit.SubscriberAuditTests.test_event_is_frozen_validated_and_serializes_only_safe_references) ... ok
test_gcs_duplicate_is_safe_and_does_not_overwrite (tests.test_subscriber_audit.SubscriberAuditTests.test_gcs_duplicate_is_safe_and_does_not_overwrite) ... ok
test_gcs_sink_uses_create_only_upload_without_default_credentials_or_network (tests.test_subscriber_audit.SubscriberAuditTests.test_gcs_sink_uses_create_only_upload_without_default_credentials_or_network) ... ok
test_local_store_has_create_only_immutable_snapshot_and_separate_activity_view (tests.test_subscriber_audit.SubscriberAuditTests.test_local_store_has_create_only_immutable_snapshot_and_separate_activity_view) ... ok
test_pending_event_never_authorizes_protected_delivery (tests.test_subscriber_audit.SubscriberAuditTests.test_pending_event_never_authorizes_protected_delivery) ... ok
test_pending_is_limited_to_explicit_emergency_withdrawal (tests.test_subscriber_audit.SubscriberAuditTests.test_pending_is_limited_to_explicit_emergency_withdrawal) ... ok
test_protected_delivery_returns_bytes_only_after_audit_success (tests.test_subscriber_audit.SubscriberAuditTests.test_protected_delivery_returns_bytes_only_after_audit_success) ... ok
test_sensitive_or_unbounded_event_input_has_a_safe_error (tests.test_subscriber_audit.SubscriberAuditTests.test_sensitive_or_unbounded_event_input_has_a_safe_error) ... ok

----------------------------------------------------------------------
Ran 9 tests in 0.006s

OK
```

The focused tests use only injected local fakes. The GCS test constructs `GcsSubscriberAuditStore` directly with a fake client, calls no default-credential factory, makes no network request, and asserts `if_generation_match=0`.

## Retention boundary

Original audit records are create-only; the configured storage policy remains the 400-day source-record policy. The separate activity read model excludes entries whose `last_seen.date()` is before `reference_date - 90 days`; the 90-day boundary itself is included. This task does not configure external lifecycle rules.

## Safety evidence

Tests assert raw invite/session values, cookie, email, IP address, and User-Agent values are absent from serialized events, and validation errors use a generic safe error. No credentials, external calls, deployment, Telegram/API send, Git operation, or real storage write occurred.

`NO_GIT`
