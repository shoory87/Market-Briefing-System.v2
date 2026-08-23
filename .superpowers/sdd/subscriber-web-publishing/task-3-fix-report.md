# Task 3 release-blocking review fixes

Status: PASS (deterministic local/fake-client verification only).

Fixes applied:

- `run_transaction` now retries boundedly for supported Firestore transient
  exceptions: `Aborted`, `ServiceUnavailable`, `DeadlineExceeded`, and
  `ResourceExhausted`; it also retains the fake client's explicit retry signal.
  The import is lazy and does not create clients or fetch credentials.
- `revoke_all_sessions` is a single atomic subscriber `session_epoch` update.
  It no longer queries or writes every session in a transaction, so high session
  cardinality cannot prevent immediate authorization invalidation.
- The injected client must expose an explicit database identity matching the
  requested database (the official client uses its configured `_database`);
  missing or mismatched identity is rejected before document access.
- Fixed collection constants and validated path helpers now cover
  `subscribers`, `invites`, `sessions`, `publication_releases`, and
  `activity_views`.
- Added fake-client coverage for a production `Aborted` exception, database
  mismatch, all fixed/reserved paths, high-cardinality revoke-all, wrong HMAC,
  revoked/expired invites, suspended subscriber, and naive timestamp rejection.

Verification:

```text
python -m unittest tests.test_subscriber_store -v
Ran 18 tests in 0.035s
OK

python -c "from google.cloud import firestore; print('firestore import ok')"
firestore import ok

python -m py_compile market_briefing\\subscriber_firestore.py
exit 0
```

All tests inject `_FakeFirestoreClient`; no credential lookup, network access,
GCP mutation, real subscriber data, or external message was used. No raw token
or session secret is persisted or documented. No commit or PR was created.
