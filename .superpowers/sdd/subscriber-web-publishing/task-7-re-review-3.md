# Task 7 final narrow re-review -- naive expiry and safe Core failure

## Release status

**PASS -- Task 7 remains releasable for the Task 8 handoff.**

## Important findings

**None.**

## Minor findings

**None.**

## Verification evidence

`tests/test_subscriber_web.py` now has an explicit parseable naive expiry
vector: `"2026-08-31T00:00:00"`.  It is parsed by
`datetime.fromisoformat`, then rejected by `exchange_invite()` because its
timezone is absent.  The same test asserts that the injected raw Core session
cookie (`raw-session-opaque-secret`) is absent from the resulting
`CoreClientError`.

The implementation maps every handled exchange-metadata failure to the fixed
public-safe message `invalid_core_response`.  Neither the Core cookie nor the
invite token is interpolated into that message; the chained local failure is
also a fixed `ValueError("invalid")` for the naive-expiry path.

Fresh focused verification completed locally:

```text
python -m unittest tests.test_subscriber_web tests.test_subscriber_security_headers tests.test_subscriber_core tests.test_subscriber_failure_injection -v
Ran 32 tests in 1.611s
OK
```

Only known FastAPI/Starlette Python 3.14 deprecation warnings appeared.  No
network, credentials, deployment, external send, or Git operation was used.

NO_GIT
