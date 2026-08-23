# Task 8 presentation follow-up

Implemented the remaining local presentation fixes.

- Protected reader failures now render the generic semantic error template while preserving the existing safe 404 response and not reflecting the requested ID.
- Public teaser metadata includes escaped `og:image` and `twitter:image` only when the approved cover URL exists.
- Accessibility tests calculate declared focus-outline contrast against `#ffffff` and `#0f172a`, requiring at least 3:1, and assert the shared 44px target rule.
- Browser smoke retains its explicit Playwright-unavailable TestClient fallback. This environment has no Playwright package; no browser listener or external requests were started.

Verification run:

```text
python -m unittest tests.test_subscriber_seo_accessibility tests.test_subscriber_web tests.test_subscriber_security_headers tests.test_subscriber_core -v
python tests/subscriber_web_browser_smoke.py
python -m py_compile market_briefing\subscriber_html.py market_briefing\subscriber_core_routes.py market_briefing\subscriber_core_client.py market_briefing\subscriber_web_app.py market_briefing\subscriber_web_routes.py

Ran 39 tests in 1.087s

OK
Playwright unavailable; TestClient fallback passed: 375/768/1280, light/dark, no-overflow CSS markers, no-console contract not browser-observable, zero external calls.
```

Known warning only: FastAPI/Starlette Python 3.14 deprecations and the existing TestClient per-request cookie warning. No external calls, deployment, Git operation, or real data were used.

NO_GIT

## Generic template wiring follow-up

- All Web route failures with a `Request` now pass it into `_generic_error`, producing the semantic `error.html` shell while retaining the prior safe status code. Host middleware remains the intentional request-boundary plain-text fallback.
- The reader accepts only the typed `withdrawn=True` Core outcome for the withdrawn template and HTTP 410. Missing and unauthorized protected resources remain indistinguishable generic 404 failures.
- Regression tests cover the generic error shell and the typed withdrawn 410 view without reflecting the release identifier.

```text
Ran 40 tests in 0.985s

OK
```

The Task 8, Task 7 Web/security, and Core suites plus `py_compile` were run locally with no external calls, deployment, or Git operation.

## Final Core/Web disposition follow-up

- Request-validation failures now render `error.html` at HTTP 400 without reflecting malformed query input.
- After caller and session validation, Core returns the bounded JSON withdrawn disposition for known recent `WITHDRAWN`/`WITHDRAWING` releases without reading/auditing protected bytes. The HTTP client validates this disposition and Web renders the 410 withdrawn template; unknown or unauthorized releases retain generic 404 handling.

```text
Ran 41 tests in 2.299s

OK
```

`py_compile` exited 0. No external calls, deployment, or Git operation occurred.
