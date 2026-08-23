# Task 1: Freeze subscriber contracts and token primitives

**Files:**
- Create: `market_briefing/subscriber_models.py`
- Create: `market_briefing/subscriber_tokens.py`
- Test: `tests/test_subscriber_models.py`
- Test: `tests/test_subscriber_tokens.py`

**Interfaces:**

```python
SubscriberStatus = Literal["PENDING", "ACTIVE", "SUSPENDED", "REVOKED"]

class SubscriberRecord(BaseModel):
    subscriber_id: str
    display_label: str
    status: Literal["PENDING", "ACTIVE", "SUSPENDED", "REVOKED"]
    access_expires_at: datetime
    consent_version: str | None

class SubscriberInvite(BaseModel):
    invite_id: str
    subscriber_id: str
    key_id: str
    purpose: Literal["initial_login", "re_login"]
    expires_at: datetime
    consumed_at: datetime | None
    revoked_at: datetime | None

class SubscriberSession(BaseModel):
    session_id: str
    subscriber_id: str
    key_id: str
    created_at: datetime
    expires_at: datetime
    revoked_at: datetime | None
    session_epoch: int

class SubscriberWebApproval(BaseModel):
    approval_id: str
    content_hash: str
    manifest_checksum: str
    package_checksum: str
    html_checksum: str
    pdf_checksum: str
    approved_by: str
    approved_at: datetime

class SubscriberRelease(BaseModel):
    issue_id: str
    public_version_id: str
    content_hash: str
    approval_id: str
    state: Literal["PENDING", "PUBLISHED", "WITHDRAWING", "WITHDRAWN", "SUPERSEDED", "FAILED"]
    published_at: datetime | None
    withdrawn_at: datetime | None
    replacement_version_id: str | None

class IssuedToken(NamedTuple):
    token: str
    token_id: str
    key_id: str
    secret_hmac: str
    expires_at: datetime

class TokenKeyRing(Protocol):
    def current(self) -> tuple[str, bytes]: ...
    def verify_keys(self) -> tuple[tuple[str, bytes], ...]: ...

def issue_opaque_token(*, now: datetime, expires_at: datetime, purpose: str, key_id: str, key: bytes) -> IssuedToken: ...
def verify_token_secret(*, presented: str, stored_hmac: str, key: bytes) -> bool: ...
def scrub_token_for_log(value: str) -> str: ...
```

- [ ] **Step 1: Write the failing model tests.** Cover valid/invalid status literals, timezone-aware datetimes, 64-character SHA-256 checksums, safe IDs, extra-field rejection, and `PENDING` consent state.
- [ ] **Step 2: Run the focused model tests to confirm failure.**

Run: `python -m unittest tests.test_subscriber_models -v`

Expected: FAIL because the new contracts do not exist.

- [ ] **Step 3: Implement frozen Pydantic v2 models.** Set `extra="forbid"`, `frozen=True`, exact literals, and validators matching existing `publication_models.py` patterns.
- [ ] **Step 4: Write token tests.** Cover 256-bit entropy, URL-safe serialization, purpose/audience binding, expiry boundary, injected `key_id`/key HMAC, key rotation verification, and redaction of the raw secret.
- [ ] **Step 5: Implement token primitives.** Generate `id.secret` with the injected durable key and `key_id`, store only keyed HMAC, reject malformed delimiters, and never expose token values from `__repr__` or error strings.
- [ ] **Step 6: Run focused tests.**

Run: `python -m unittest tests.test_subscriber_models tests.test_subscriber_tokens -v`

Expected: PASS with no raw token in captured log/error output.

- [ ] **Step 7: Record the evidence.** Write the focused test result into the future Phase 23 evidence record; do not commit because this workspace is not a Git repository.

## Binding Global Constraints

- Keep `publication_package.v1` and `final_briefing.parts` unchanged.
- Do not add Telegram Bot, email, payment, automatic publication, or external send code.
- Do not create real subscriber data, API keys, `.env` values, or service-account JSON keys.
- Preserve fail-closed and minimum-privilege boundaries.
- The shared workspace is not a Git repository; do not run Git commands that mutate state.

## Report Contract

Write the implementation report to:
`.superpowers/sdd/subscriber-web-publishing/task-1-report.md`

The report must contain:

- `status: DONE`, `DONE_WITH_CONCERNS`, `NEEDS_CONTEXT`, or `BLOCKED`
- changed files
- tests run and exact output summary
- self-review findings and resolutions
- concerns or questions
- no commit hash (the workspace is not Git)
