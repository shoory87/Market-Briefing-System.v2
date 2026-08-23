# Task 9 fix 2 report — Core idempotency retry evidence

## Remediation

Added a regression that separates the two replay boundaries:

- The stale-CSRF replay remains asserted as `403` and never reaches Core.
- The test then loads a fresh approval page to obtain a valid new CSRF token, resubmits the same approval ID, exact Core-verified checksum, and identical idempotency key, and receives the same safe `PUBLISHED` result.
- The fake Core now has deterministic `(approval_id, idempotency_key)` result storage. The fresh-CSRF retry returns the saved release without appending another publish mutation; the test asserts the mutation count remains one.

## TDD evidence

Before fake Core idempotency storage was added, the fresh-CSRF regression failed as expected:

```text
AssertionError: 2 != 1
```

## Verification

```text
python -m unittest tests.test_dashboard_subscriber_routes tests.test_dashboard_app tests.test_dashboard_publication_routes -v
python -m py_compile market_briefing\dashboard_subscriber_client.py market_briefing\dashboard_subscriber_routes.py tests\test_dashboard_subscriber_routes.py
```

Final result:

```text
Ran 35 tests in 1.071s

OK
```

The run emitted only the pre-existing FastAPI/Starlette Python 3.14 deprecation warnings. All tests use deterministic fakes and made zero network, GCP, Telegram, email, or payment calls.

NO_GIT
