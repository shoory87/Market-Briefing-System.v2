# Task 5 Scoped Re-review — Subscriber Audit and Activity Read Model

## Verdict

**Release-blocking: NO. Task 5 is cleared to proceed to Task 6.**

The current scoped implementation resolves the prior I1–I3 and M1 findings. The required validation boundaries return context-free errors, the activity projection retains only bounded safe per-event detail and recalculates summaries after pruning, the GCS key matches the approved hierarchy exactly, and direct `ProtectedDeliveryResult` construction cannot represent contradictory states.

## Important findings

None.

## Minor findings

None.

## None / verified areas

- **Sensitive validation boundary — verified.** `SubscriberAuditEvent` converts validation failures from `__init__`, `model_validate`, `model_validate_json`, and `model_validate_strings` to exactly `ValueError("invalid_subscriber_audit_event")` after the Pydantic exception handler has exited ([subscriber_audit.py](../../../market_briefing/subscriber_audit.py), lines 48–76). The resulting exceptions have neither `__cause__` nor `__context__`; formatted tracebacks do not reveal the supplied invite, session, cookie, IP, User-Agent, email, or token values. The focused regression test covers all four entry points ([test_subscriber_audit.py](../../../tests/test_subscriber_audit.py), lines 59–79).
- **90-day projection — verified.** The read model stores safe, immutable `_ActivityEvent` records by event ID, prunes them against the injected reference date, and recalculates `event_count`/`last_seen` only from remaining records ([subscriber_audit_storage.py](../../../market_briefing/subscriber_audit_storage.py), lines 35–90). Mixed-age and out-of-order insertion excludes the 91-day-old event, includes the exactly-90-day boundary, and advancing the clock prunes the former boundary. Projection pruning does not mutate the immutable source events in `InMemorySubscriberAuditStore`.
- **Approved GCS hierarchy — verified.** `subscriber_audit_object_key()` produces exactly `prefix/YYYY/MM/DD/{event_id}.json` from `occurred_at`, and the event ID has already been UUID-normalized by the event validator ([subscriber_audit_storage.py](../../../market_briefing/subscriber_audit_storage.py), lines 151–153; [subscriber_audit.py](../../../market_briefing/subscriber_audit.py), lines 80–85). The GCS append path retains `content_type="application/json"` and `if_generation_match=0` ([subscriber_audit_storage.py](../../../market_briefing/subscriber_audit_storage.py), lines 134–147).
- **Protected-delivery result invariant — verified.** The model validator allows payload only for `authorized` with `delivery_allowed`; `audit_failed` and `delivery_not_attempted` require no payload and `delivery_not_attempted` ([subscriber_audit.py](../../../market_briefing/subscriber_audit.py), lines 124–139). The audited success, audit-failure, and not-attempted producer paths remain explicit.
- **No external calls/regressions — verified.** The GCS client is injected for tests; default credential construction remains lazy in `from_default_credentials`. The focused and existing audit suites use fakes and completed without network, credentials, GCS writes, deployment, secret access, or Git operations.

## Verification run

```text
python -m unittest tests.test_subscriber_audit tests.test_dashboard_gcs_audit tests.test_dashboard_operation_audit tests.test_dashboard_publication_audit -v
Ran 19 tests in 0.240s
OK
```

Additional direct boundary check passed:

```text
boundary/out-of-order/advancing-clock/key/result-invariant checks: OK
```

This check inserted boundary, stale, and recent events out of order; confirmed counts of 2 on 2026-08-01 and 1 after advancing to 2026-08-02; confirmed all three immutable source events remained intact; asserted the exact object key; and constructed each valid `ProtectedDeliveryResult` state.

`NO_GIT`
