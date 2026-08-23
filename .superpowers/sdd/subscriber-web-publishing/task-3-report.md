# Task 3 implementation report

Status: PASS (local implementation and deterministic fake-client tests only).

Changed files:

- `pyproject.toml`: added bounded `google-cloud-firestore>=2.20,<3` dependency.
- `market_briefing/subscriber_firestore.py`: database-scoped Firestore adapter,
  explicit transaction wrapper, fail-closed mappings, session epoch invalidation,
  bounded subscriber-scoped listings, and private HMAC fields.
- `tests/test_subscriber_store.py`: deterministic in-memory Firestore fake tests
  for paths, HMAC field isolation, retry-safe one-time invite consumption,
  session lifetime/epoch/revocation/listing behavior, plus existing local-store
  coverage.
- `docs/RUNTIME_AND_SECRETS.md`: dedicated database and least-privilege runtime
  boundary without project identities or secret values.

Commands and results:

```text
python -m unittest tests.test_subscriber_store -v
Ran 13 tests in 0.008s
OK

python -c "from google.cloud import firestore; print('firestore import ok')"
firestore import ok

python -m py_compile market_briefing\\subscriber_firestore.py
exit 0

git rev-parse --is-inside-work-tree
fatal: not a git repository (or any of the parent directories): .git
```

Network/credential evidence: all adapter behavior tests inject `_FakeFirestoreClient`.
The module creates no client at import time; only `from_default_credentials` lazily
constructs the production client. Tests perform no network calls, credential lookup,
GCP mutation, real subscriber creation, or external sends.

Remaining risks: live deployment/IAM binding and Firestore emulator or production
integration verification are intentionally out of scope. `NO_GIT`: this workspace is
not a Git repository; no commit or PR was created.
