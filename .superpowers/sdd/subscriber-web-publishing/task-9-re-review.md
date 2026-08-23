# Task 9 scoped re-review -- IAP Dashboard subscriber controls

## Release status: BLOCKED

The original exact-hash, invite-redaction, and CSRF findings have been
remediated in the current workspace.  However, the required publish
idempotency/repeat-path evidence is still not present: the asserted replay is
rejected by CSRF before it reaches the Core boundary.  This does not exercise
or prove the stated Core-authoritative idempotency behaviour for a legitimate
retry with a newly issued form token.  Release should remain blocked until the
repeat path is deterministically covered.

## Important findings

### 1. Publish idempotency is not verified after CSRF rotation

- **Location:** `tests/test_dashboard_subscriber_routes.py:145-156`,
  `market_briefing/dashboard_subscriber_routes.py:112-133`.
- **Evidence:** The test submits the accepted publish with `csrf`, then
  reposts the same form and same `idempotency_key` using that already-rotated
  token.  The route rejects the replay in `validate_csrf()` at line 116, so
  `FakeCore.publish_release()` is never called for the second request.  A
  normal retry after loading a fresh release page obtains a new valid CSRF
  token; the route will call `publish_release()` again.  The fake merely
  appends every invocation (`tests/...:71-75`) and therefore cannot demonstrate
  Core idempotency or the safe replay result.
- **Impact:** The claimed deterministic publish-replay coverage is a CSRF
  replay test, not an idempotency test.  A transport retry or operator retry
  using a newly rendered form has no Task 9-level evidence that it cannot
  produce a repeated release mutation (or that Core returns the original safe
  result).
- **Required remediation:** Make the fake model the Core idempotency contract
  for an `(approval_id, idempotency_key)` replay, obtain a fresh CSRF token for
  the second request, and assert the second response is safe and the fake has
  one effective publish mutation.  If a distinct Core repeat outcome is
  expected, assert that bounded outcome without leaking exception detail.

## Minor findings

None.

## Verified remediations

- `PublishPreview` is a typed Dashboard-to-Core read boundary.  On POST the
  route fetches the preview for the supplied approval ID and uses
  `hmac.compare_digest(preview.content_hash, confirmed_hash)` before calling
  publish.  A syntactically valid wrong SHA-256 is rejected with zero publish
  calls.  The preview template displays approval, issue, type, date, and safe
  checksum metadata.
- The invite fake retains only `(invite_id, label, expires_at, "redacted")`.
  The raw invite link exists only in the immediate `OneTimeInvite` response;
  retained fake state and a later subscriber page exclude the token fragment.
  Client exceptions are mapped to fixed 503 details.
- CSRF is freshly generated for every rendered admin page, compared with the
  strict HttpOnly cookie using constant-time comparison, and a successful
  mutation renders a page with a replacement token.  The cookie is
  `SameSite=Strict` and is `Secure` for HTTPS requests; mismatch and stale-token
  replay are rejected.
- Publish validation, withdrawal confirmation/reason validation, repeated
  withdrawal/Core-failure mapping, and `AUDIT_PENDING` rendering are bounded
  and do not surface exception detail.  Subscriber controls remain opt-in:
  `dashboard_app.py` registers them only when `subscriber_routes` is injected.

## Verification

Executed:

```text
python -m unittest tests.test_dashboard_subscriber_routes tests.test_dashboard_app tests.test_dashboard_publication_routes -v
```

Result: `Ran 35 tests in 0.878s` -- `OK`.  Two existing Python 3.14
FastAPI/Starlette `asyncio.iscoroutinefunction` deprecation warnings were
emitted.  The focused suite uses injected fakes; no network, GCP, Telegram,
email, or payment calls were made.  No Git or external-state action was
performed.
