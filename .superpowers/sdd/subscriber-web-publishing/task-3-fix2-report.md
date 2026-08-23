# Task 3 final minor re-review fix

Status: PASS (deterministic local/fake-client verification only).

Added Firestore-adapter coverage for invite consumption when the associated
subscriber's `access_expires_at` equals the current clock time. The fake-backed
adapter rejects the invite with the fail-closed `invalid_invite` result. No
production behavior changed.

Verification:

```text
python -m unittest tests.test_subscriber_store -v
Ran 19 tests in 0.046s
OK

python -c "from google.cloud import firestore; print('firestore import ok')"
firestore import ok

python -m py_compile market_briefing\\subscriber_firestore.py
exit 0
```

No network, credential lookup, GCP mutation, real subscriber data, external
send, commit, or PR was involved.
