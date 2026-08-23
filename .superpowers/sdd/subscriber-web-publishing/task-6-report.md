# Task 6 report — private Subscriber Core

Status: local fake-only implementation complete.

## Changed files

- `market_briefing/subscriber_core_app.py`: import-safe FastAPI factory and injected Core dependency contracts.
- `market_briefing/subscriber_core_routes.py`: verified caller boundary, opaque invite/session handling, protected delivery audit gate, subscriber-safe reads, and admin-only publication controls.
- `tests/test_subscriber_core.py`: deterministic TestClient coverage for caller separation, opaque token redaction/one-time use, cookie flags, audit ordering, teaser allowlist, bounds, and session revocation.
- `tests/test_subscriber_failure_injection.py`: audit failure non-delivery and explicit zero external-call-counter evidence.

## TDD evidence

The initial focused run was red because `market_briefing.subscriber_core_app` did not exist:

```text
ModuleNotFoundError: No module named 'market_briefing.subscriber_core_app'
```

The session-revocation test was then added and observed red before the route existed:

```text
AssertionError: 404 != 204
```

## Verification

Commands run:

```text
python -m py_compile market_briefing\subscriber_core_app.py market_briefing\subscriber_core_routes.py
python -m unittest tests.test_subscriber_core tests.test_subscriber_failure_injection -v
```

Exact test result:

```text
Ran 9 tests in 0.498s

OK
```

The test command emitted two known upstream Python 3.14 deprecation warnings from FastAPI/Starlette's use of `asyncio.iscoroutinefunction`; no test failure resulted.

## Safety evidence

- All tests use injected `LocalSubscriberStateStore`, fake caller verifier, fake release coordinator, fake audit sink, and deterministic clock/key ring.
- No default credentials, network/GCP/Firestore/GCS calls, deployment, real subscriber record, Telegram/email/payment send, or credential read is present in this task.
- Test assertions record zero `network_calls`, `gcp_calls`, `telegram_calls`, `email_calls`, and `payment_calls` on the injected service fake.
- Invite/session persistence receives only keyed HMAC values. Raw token material is returned only by the immediate invite/consume response and is redacted from the tested error path.
- Protected HTML/PDF response bytes are available only after `access_authorized` audit succeeds; injected audit failure returns `503 audit_failed` without payload bytes.

## Known integration risks

- Production wiring must provide a Google-ID-token-shaped `CallerVerifier` that checks signature, audience, service-account allowlist, and expiry without changing these route contracts.
- The existing state-store protocol does not expose invite key IDs; the Core therefore tries the injected verification keys against the atomic store comparison. Key-retirement windows must retain invite keys for at least the 24-hour invite lifetime.
- Production publication adapter must implement `get_public_release` with the Task 4 verified artifact/release checks and issue-index lookup; this local task deliberately has no storage or network adapter.
- Consent version is required at exchange; persisting consent metadata requires the planned state-store extension, which is outside this task's allowed files.

NO_GIT
