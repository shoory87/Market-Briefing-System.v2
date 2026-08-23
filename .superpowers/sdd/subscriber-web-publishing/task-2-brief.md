# Task 2: Implement state-store protocols and deterministic local store

**Files:**
- Create: `market_briefing/subscriber_store.py`
- Create: `market_briefing/subscriber_local_store.py`
- Test: `tests/test_subscriber_store.py`

**Interfaces:**

```python
class StoredSession(NamedTuple):
    record: SubscriberSession
    secret_hmac: str

class SubscriberStateStore(Protocol):
    def create_subscriber(self, record: SubscriberRecord) -> SubscriberRecord: ...
    def get_subscriber(self, subscriber_id: str) -> SubscriberRecord | None: ...
    def set_subscriber_status(self, subscriber_id: str, status: SubscriberStatus) -> None: ...
    def create_invite(self, invite: SubscriberInvite, secret_hmac: str) -> None: ...
    def consume_invite(self, invite_id: str, secret_hmac: str, now: datetime) -> SubscriberInvite: ...
    def create_session(self, session: SubscriberSession, secret_hmac: str) -> None: ...
    def get_session(self, session_id: str) -> StoredSession | None: ...
    def revoke_session(self, session_id: str, now: datetime) -> None: ...
    def revoke_all_sessions(self, subscriber_id: str, now: datetime) -> None: ...
    def increment_session_epoch(self, subscriber_id: str) -> int: ...
```

- [ ] **Step 1: Write failing store tests.** Cover subscriber creation, duplicate ID rejection, invite one-time consumption, expiry, concurrent consumption, session lookup, per-session revoke, all-session revoke, and epoch invalidation.
- [ ] **Step 2: Run the focused store tests.**

Run: `python -m unittest tests.test_subscriber_store -v`

Expected: FAIL because protocols and local store do not exist.

- [ ] **Step 3: Implement protocol and in-memory/local store.** Use locks/transactions so two concurrent invite consumers cannot both succeed. Check `expires_at` and account status on every read; do not rely on cleanup to enforce authorization.
- [ ] **Step 4: Add bounded listing APIs for the subscriber's own sessions/activity.** Never provide an all-subscriber listing from the public-facing interface.
- [ ] **Step 5: Run focused tests and a concurrency test.**

Run: `python -m unittest tests.test_subscriber_store -v`

Expected: PASS; exactly one of two simultaneous invite consumers succeeds.

## Binding Global Constraints

- Keep `publication_package.v1` and `final_briefing.parts` unchanged.
- Do not add Telegram Bot, email, payment, automatic publication, or external API calls.
- Do not create real credentials/data or log raw invite/session secrets.
- Preserve fail-closed and minimum-privilege boundaries.
- Invite/session key IDs and HMAC values must remain compatible with Task 1's injected durable key contract.
- Sessions are 30-day absolute expiry with no device limit; account status and expiry are checked at request time.
- The shared workspace is not a Git repository; do not run Git commands that mutate state.

## Report Contract

Write the implementation report to:
`.superpowers/sdd/subscriber-web-publishing/task-2-report.md`

The report must contain status, changed files, exact tests/output summary,
self-review findings/resolutions, concerns, and no commit hash.
