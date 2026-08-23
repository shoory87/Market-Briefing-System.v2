# Task 7 fix 2 report — naive session expiry rejection

## Change

Added an explicit parseable naive `session_expires_at` vector (`2026-08-31T00:00:00`) to the `SubscriberCoreHttpClient.exchange_invite` boundary test. The existing implementation rejects it because the parsed datetime lacks timezone information. The test also proves the raw cookie value is not reflected by the resulting `CoreClientError`.

## Verification

```text
python -m unittest tests.test_subscriber_web tests.test_subscriber_security_headers tests.test_subscriber_core tests.test_subscriber_failure_injection -v
python -m py_compile market_briefing\subscriber_core_app.py market_briefing\subscriber_core_routes.py market_briefing\subscriber_web_app.py market_briefing\subscriber_web_routes.py market_briefing\subscriber_core_client.py
```

No implementation behavior was weakened. Tests are local/in-process only; no network, credentials, deployment, or external sends occurred.

Exact result:

```text
Ran 32 tests in 1.226s

OK
```

`py_compile` exited 0. The known FastAPI/Starlette Python 3.14 deprecation warnings and TestClient per-request-cookie warning did not affect test results.

NO_GIT
