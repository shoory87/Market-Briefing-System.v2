# Task 9 fix report — review remediation

## Remediated findings

1. Publish confirmation now binds to a typed `PublishPreview` fetched from the injected Core client. The preview carries Core-verified approval, issue, type, date, and checksum metadata. The publish route fetches it again and uses constant-time comparison between the browser's confirmation and the verified `content_hash`; it no longer accepts a browser-supplied source hash.
2. The fake Core retains only `(invite_id, label, expires_at, "redacted")`. The immediate `OneTimeInvite` response is the sole holder of the raw link. Tests assert retained state and later pages omit raw token/link material.
3. CSRF tokens are random per rendered page, bound to the strict HttpOnly cookie, and replaced in the immediate post-success page. HTTPS requests receive `Secure=True`; local HTTP TestClient runs remain testable. Mismatch and replay are tested.
4. Added deterministic publish replay, malformed and repeated withdrawal handling, Core failure-safe handling, and `AUDIT_PENDING` rendering coverage. Repeated withdrawal is rejected by the injected Core fake with a safe 503 result; no repeated mutation succeeds.

## TDD evidence

The remediation test run was first red before `PublishPreview` existed:

```text
ImportError: cannot import name 'PublishPreview'
```

The KST/local expiry test and CSRF replay tests drove the subsequent route changes.

## Verification

```text
python -m unittest tests.test_dashboard_subscriber_routes tests.test_dashboard_app tests.test_dashboard_publication_routes -v
python -m py_compile market_briefing\dashboard_subscriber_client.py market_briefing\dashboard_subscriber_routes.py tests\test_dashboard_subscriber_routes.py
```

Final result:

```text
Ran 35 tests in 1.044s

OK
```

Two existing Python 3.14 FastAPI/Starlette `asyncio.iscoroutinefunction` deprecation warnings were emitted; no tests failed.

## Safety

- All coverage uses injected fakes; network, GCP, Telegram, email, and payment counters remain zero.
- No Core transport, credentials, deployment, external send, or Git action was added.
- Existing opt-in Dashboard wiring and publication routes remain unchanged.

NO_GIT
