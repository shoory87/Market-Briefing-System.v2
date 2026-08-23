# Task 5 Fix Report

## Review fixes

- **I1 — validation privacy:** `SubscriberAuditEvent` now converts failures from direct construction, `model_validate`, `model_validate_json`, and `model_validate_strings` into exactly `ValueError("invalid_subscriber_audit_event")` only after leaving the Pydantic exception handler. This avoids a Pydantic cause or context retaining raw values. Regression tests pass invite, session, cookie, IP, User-Agent, email, and token values through each entry point, inspect formatted tracebacks, and assert every value is absent.
- **I2 — activity retention:** the read model retains only safe per-event projection records, prunes by the injected 90-day reference date, and recomputes summaries. Counts therefore exclude 91-day-old records even when mixed with the same subscriber/action/publication key, preserve the inclusive 90-day boundary, and change correctly as the reference date advances.
- **I3 — GCS object hierarchy:** object keys now use `{prefix}/{yyyy}/{mm}/{dd}/{event_id}.json`; the UUID event ID remains the filename and uploads still use `if_generation_match=0`.
- **M1 — delivery result invariants:** `ProtectedDeliveryResult` enforces that `authorized` has `delivery_allowed` plus payload, while `audit_failed` and `delivery_not_attempted` have `delivery_not_attempted` and no payload.

## Verification

Focused command:

```text
python -m unittest tests.test_subscriber_audit -v
Ran 12 tests in 0.009s
OK
```

Focused plus existing audit command:

```text
python -m unittest tests.test_subscriber_audit tests.test_dashboard_gcs_audit tests.test_dashboard_operation_audit tests.test_dashboard_publication_audit -v
Ran 19 tests in 0.240s
OK
```

The tests use injected fakes only. No default credentials, network/GCS writes, deployment, secrets, or Git operations were used.

`NO_GIT`
