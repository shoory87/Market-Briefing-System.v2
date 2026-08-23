# Task 5 Review — Subscriber Audit and Activity Read Model

## Verdict

**Release-blocking: YES — do not proceed to Task 6 until the Important findings are fixed and covered by regression tests.**

The implementation has the intended high-level structure: immutable, extra-forbidden audit events; create-only local/GCS-shaped sinks; a separately stored activity projection; lazy default-credential construction; GCS `if_generation_match=0`; and a fail-closed protected-delivery helper.  The focused tests and the existing dashboard-audit suites pass.  However, three contract failures remain in sensitive-error handling, 90-day projection retention, and the approved storage key hierarchy.

## Important findings

### I1 — Sensitive inputs are still exposed through chained validation errors

- Location: `market_briefing/subscriber_audit.py:49-56`; additionally, class-level Pydantic validation paths bypass this wrapper.
- Impact: **release-blocking privacy/security failure.** The raised outer `ValueError` has a safe message, but `raise ... from exc` retains the original `ValidationError` as its direct cause. An ordinary traceback or `exc_info` log includes Pydantic's `input_value='cookie-secret'` (and equivalently can expose an invite, session, email, IP, or token). `SubscriberAuditEvent.model_validate(...)` and `model_validate_json(...)` also return raw Pydantic validation errors directly. This violates the Task 5 requirement that sensitive values cannot appear in errors.
- Evidence: Constructing an event with `cookie="cookie-secret"` and rendering `traceback.print_exc()` prints `input_value='cookie-secret'`. `model_validate` and `model_validate_json` likewise include a supplied raw cookie in their tracebacks. The current test only checks `str(outer_exception)`, so it does not exercise either leak.
- Concrete fix: Ensure every supported construction/validation entry point produces a sanitized error with no retained cause or raw-input detail (including traceback/log rendering); do not use `raise ... from exc` for this boundary. Add tests that search complete formatted tracebacks/errors for raw invite, session, cookie, IP, User-Agent, email, and token values, including `model_validate`/JSON paths if those remain public.

### I2 — The 90-day activity view counts stale source events whenever their group has a recent `last_seen`

- Location: `market_briefing/subscriber_audit_storage.py:48-79`.
- Impact: **release-blocking retention/read-model failure.** `project()` adds every event to `event_count`; `list_recent()` only filters the aggregate by `last_seen.date()`. Thus stale activity is not actually excluded from an otherwise-current aggregate. For example, projecting the same subscriber/action once on 2026-05-02 (91 days before 2026-08-01) and once on 2026-05-03 (the included 90-day boundary) returns a visible summary with `event_count == 2`; only one event is within the stated window. Replay/out-of-order ingestion can create the same error as well.
- Evidence: The focused test itself projects these two dates, but asserts only the summary count (`len == 1`) and `last_seen`, not `event_count`. A direct reproduction returned `2 2026-05-03`.
- Concrete fix: Apply the injected retention reference when projecting/querying so summaries do not include source events older than the 90-day window, or retain enough bounded per-event/bucket detail to recalculate counts correctly. Add boundary, mixed-age same-key, and out-of-order projection tests; verify 90-day-old events are included and 91-day-old events never contribute to visible counts.

### I3 — GCS object keys do not implement the approved year/month/day audit hierarchy

- Location: `market_briefing/subscriber_audit_storage.py:143-144`.
- Impact: **release-blocking contract mismatch.** The approved design specifies `subscriber_audit/{yyyy}/{mm}/{dd}/{event_id}.json`, whereas the implementation writes `subscriber_audit/{yyyy-mm-dd}/{event_id}.json`. Consumers, policy tooling, and operational discovery written to the approved immutable audit contract will not find the produced records at their specified locations.
- Concrete fix: Generate `f"{prefix}/{year:04d}/{month:02d}/{day:02d}/{event_id}.json"` from `occurred_at.date()`, preserving the UUID filename and create-only precondition. Replace the self-referential key assertion with an exact expected-path test.

## Minor findings

### M1 — The protected-delivery result model permits contradictory states when constructed directly

- Location: `market_briefing/subscriber_audit.py:121-128`.
- Impact: Low today because `authorize_protected_delivery()` emits valid combinations, but future Core code can construct `ProtectedDeliveryResult(status="authorized", delivery_status="delivery_not_attempted", payload=...)` without validation. That weakens the explicit result-boundary contract.
- Concrete fix: Use a discriminated result model or a model validator that permits payload/delivery only for `authorized`, and requires `delivery_not_attempted` plus no payload for `audit_failed`/`delivery_not_attempted`.

## None / verified areas

- `SubscriberAuditEvent` is frozen and extra-forbidden; timestamps require timezone awareness; hash, action, identifier, reason, and asset-ID checks are bounded/allowlisted.
- `AUDIT_PENDING` is limited to `withdrawal` with the exact `AUDIT_PENDING` reason, and pending events do not authorize bytes.
- The local sink snapshots validated canonical JSON, rejects duplicate IDs with `audit_duplicate`, and projects separately from its immutable event snapshots.
- The GCS-shaped sink injects a client for tests, creates default credentials only in `from_default_credentials`, uses canonical bounded JSON, `content_type="application/json"`, and `if_generation_match=0`; a 412 precondition failure becomes safe `audit_duplicate` and other write failures become a safe generic `OSError`.
- The Task 5 report documents the intended 400-day immutable-source / 90-day activity boundary and `NO_GIT`; no external writes, credentials, or delivery calls were observed in the reviewed code.
- Existing dashboard audit modules were not changed by this task and their focused suites remain green.

## Verification run

```text
python -m unittest tests.test_subscriber_audit -v
Ran 9 tests in 0.005s — OK

python -m unittest tests.test_dashboard_gcs_audit tests.test_dashboard_publication_audit tests.test_dashboard_operation_audit -v
Ran 7 tests in 0.279s — OK
```

Passing suites do not clear I1–I3 because their current assertions do not cover formatted chained errors, class-level validation entry points, mixed-age aggregate counts, or the contract's exact object-key layout.
