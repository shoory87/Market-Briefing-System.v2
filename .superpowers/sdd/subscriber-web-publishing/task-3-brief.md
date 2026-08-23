# Task 3 brief — Firestore production adapter with database-scoped access

Plan identity: `docs/superpowers/plans/2026-08-01-subscriber-web-publishing.md`, Task 3.

## Objective

Implement a production-shaped Firestore adapter for the approved `SubscriberStateStore` contract, with explicit database scoping and transaction boundaries, while proving behavior with a deterministic fake client. This is code/test work only: no credential lookup, network call, deployment, IAM/DNS mutation, Telegram/API send, or real subscriber data.

## Allowed files

- Modify `pyproject.toml` to add the bounded dependency `google-cloud-firestore>=2.20,<3`.
- Create `market_briefing/subscriber_firestore.py`.
- Extend `tests/test_subscriber_store.py` or add a narrowly scoped companion test only if needed for adapter coverage.
- Modify `docs/RUNTIME_AND_SECRETS.md` only to document the dedicated Firestore database name and service-account role boundary without real IDs, values, or secrets.
- Add the Task 3 implementation report under `.superpowers/sdd/subscriber-web-publishing/`.

Do not alter `publication_package.v1`, `final_briefing.parts`, the Task 1 model/token contracts, or the Task 2 protocol/local behavior except for compatibility fixes that are directly required by the adapter.

## Required contracts and invariants

Task 1 contracts are authoritative: `SubscriberInvite`, `SubscriberSession`, `SubscriberRecord` carry `key_id`; secret HMACs are injected, validated, and stored separately from opaque token identifiers; never create or persist raw token/session secrets. Session creation must preserve Task 2's maximum `created_at + 30 days` lifetime policy. The adapter must implement the protocol in `market_briefing/subscriber_store.py`:

```python
class FirestoreSubscriberStateStore(SubscriberStateStore):
    @classmethod
    def from_default_credentials(cls, *, project_id: str | None, database: str) -> Self: ...

    def run_transaction(self, operation: Callable[[Transaction], T]) -> T: ...
```

Use a constructor accepting an injected/fake Firestore client for tests and an explicit database name. `from_default_credentials` may construct the client but must not make an application read/write or require credentials during import/tests.

Use deterministic document paths in the dedicated database for `subscribers`, `invites`, `sessions`, `publication_releases`, and `activity_views` (the latter two may be reserved/documented for later tasks). Store HMAC values only in a separate private field. Do not log document data or secrets.

Invite consumption must be transactionally one-time (`if_absent`/unconsumed check and `consumed_at` write in one transaction), reject wrong HMAC, revoked/expired/consumed invite, inactive/expired subscriber, and naive timestamps fail-closed. Transaction retries must be safe and deterministic.

Session reads must fail closed for missing, revoked, expired, inactive/expired subscriber, stale epoch, and any invalid persisted shape. `create_session` must reject expiry later than `created_at + 30 days`; `revoke_all_sessions` and `increment_session_epoch` must be atomic. Listing is subscriber-scoped and bounded to the Task 2 limit; never return HMACs through listing. Duplicate identifiers must be rejected.

## Required tests/evidence

Use a fake in-memory Firestore client/transaction; no network. Cover database/document paths, mapping round-trips, duplicate handling, transaction retries, exactly-one concurrent/serial invite consumption, expiry/revocation/account checks, session max-lifetime boundary, epoch/revoke-all, bounded listing, and an assertion that no raw token fields appear in persisted documents. Run:

```text
python -c "from google.cloud import firestore; print('firestore import ok')"
python -m unittest tests.test_subscriber_store -v
```

If the dependency is not available, report that explicitly and still run all tests that can execute with a narrow, documented compatibility shim only if it does not hide production import errors. Include exact output and note `NO_GIT` (workspace is not a Git repository).

## Safety boundaries

No real credentials, `.env` edits, GCP calls, IAM changes, external messages, Telegram sends, scheduled publication, investment advice, or automatic publishing. Keep changes small and leave the existing publication pipeline untouched.

## Completion

Write `.superpowers/sdd/subscriber-web-publishing/task-3-report.md` with status, changed files, commands/results, fake-client/network-zero evidence, and remaining risks. Do not commit or create a PR.
