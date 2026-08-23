# Task 6 review — private Subscriber Core

## Verdict

**Release-blocking: YES.** The focused suite passes (9 tests), and the local
fake implementation makes no external calls, but the Core does not satisfy
several required security and publication-read contracts. It should not move
to integration or deployment until the Important findings below are resolved
and covered with failure-injection tests.

## Important findings

1. **Hard-coded release ID makes teaser and library incorrect and defeats the current/allowlisted-release contract.**
   - Evidence: `market_briefing/subscriber_core_routes.py:149-161` calls
     `release("release-1")` for both `/core/public-teaser/{issue_id}` and
     `/core/library`.
   - Impact: any actual published release whose deterministic ID is not
     `release-1` is invisible. The routes cannot enumerate the currently
     published, KST-eligible 12-month releases, and the teaser cannot resolve
     an issue through an allowlisted/current release. This directly violates
     the Task 6 brief and risks serving the wrong issue if a fake/legacy ID is
     ever wired in.
   - Fix: extend the injected publication read protocol with bounded,
     issue-aware current/list operations backed by the Task 4 coordinator (for
     example `resolve_current(issue_id, now=...)` and a bounded recent-release
     list). Validate release state/age in that implementation and project only
     approved teaser/library fields. Remove all literal release IDs. Add tests
     for a non-`release-1` current release, stale/withdrawn releases, multiple
     issues, and empty results.

2. **The protected publication adapter contract is incompatible with Task 4 and does not establish the required verified-artifact/checksum gate.**
   - Evidence: `market_briefing/subscriber_core_app.py:22-23` requires only
     `get_public_release(public_version_id) -> dict`; the actual Task 4
     `SubscriberReleaseCoordinator` exposes `resolve_current`, `publish`, and
     `withdraw`, but no `get_public_release`. `subscriber_core_routes.py:88-94`
     then trusts an untyped `verified` boolean and bytes placed in that dict;
     `:132-139` has no identity/checksum/asset-contract recheck before audit
     and delivery.
   - Impact: production wiring cannot directly use the approved coordinator,
     and an adapter bug or stale artifact can cause delivery without the
     required release/artifact/checksum verification. The failure matrix calls
     for Firestore/GCS/checksum/release failures to be fail-closed, but the
     supplied tests cover only audit failure.
   - Fix: define and implement a typed Core read adapter that resolves the
     release, verifies `PUBLISHED` plus 12-month eligibility, retrieves HTML or
     PDF only through Task 4's `read_verified_asset` path, and returns verified
     metadata/checksum along with bytes. Fail closed before audit on any state,
     storage, MIME, identity, or checksum failure. Add injected failure tests
     for release lookup, artifact store/read, invalid/missing checksum, and
     withdrawn/withdrawing release for both HTML and PDF.

3. **Secret-bearing invalid request bodies are echoed by FastAPI's default 422 response.**
   - Evidence: `market_briefing/subscriber_core_routes.py:34-38` accepts the
     raw invite token as a validated body field, while
     `subscriber_core_app.py:36-42` installs no validation-error handler. A
     manual request to `POST /core/invites/consume` with a 1,025-character
     token returned HTTP 422 and included the entire supplied token in the
     JSON `input` field.
   - Impact: a raw invite token can be reflected into browser/UI/proxy logs or
     error telemetry, contrary to the explicit raw-token non-echo/non-log
     requirement. Bounded input alone does not make this safe.
   - Fix: install a Core-wide `RequestValidationError` handler that emits a
     generic bounded 400/404 response with no rejected value/details, or parse
     the secret route manually and convert all validation failures to the same
     generic response. Add regression tests for overlong/malformed invite and
     session-bearing requests asserting the raw value is absent from response
     content and errors.

4. **Administrative and session-control operations are not create-only audited, so required audit ordering is absent.**
   - Evidence: `subscriber_core_routes.py:96-115` (subscriber/invite),
     `:169-197` (revoke, revoke-all, publish, withdraw) call state/coordinator
     mutations directly and never append a `SubscriberAuditEvent`. The only
     Core audit call is protected delivery at `:136-138`.
   - Impact: creation, invite issuance/consumption, session revocation, and
     publish/withdraw actions lack the design-required audit trail. In
     particular, publish/withdraw cannot demonstrate create-only audit success
     and state ordering, and an audit sink outage does not fail closed for
     those protected lifecycle operations.
   - Fix: introduce explicit audited command helpers that append the appropriate
     redacted create-only event at the specified lifecycle boundary and define
     fail-closed/withdrawal `AUDIT_PENDING` behavior per Task 5. Preserve
     idempotency keys across retry. Add order assertions and audit-failure tests
     for publish, withdrawal, invite issue/consume, revoke, and revoke-all.

5. **Consent is required syntactically but never persisted, so the subscriber consent contract is incomplete.**
   - Evidence: `subscriber_core_routes.py:117-130` checks that
     `consent_version` is nonempty and returns it, but does not update the
     `SubscriberRecord.consent_version` or store consent timestamp/version.
     The Task 6 report acknowledges this gap.
   - Impact: the system cannot prove the required consent record after an
     exchange and cannot distinguish a valid session created with the accepted
     consent version from one without persisted consent.
   - Fix: extend the state-store contract atomically (or add a purpose-built
     consume-and-create-session operation) to persist the consent version/time
     with invite consumption and session creation. Roll back/fail closed if
     that atomic operation cannot complete. Test persistence, replay, and
     failure atomicity.

6. **Caller verification is only delegated to an unconstrained string-to-dict protocol; audience, service-account allowlist, and expiry are neither modeled nor tested.**
   - Evidence: `subscriber_core_app.py:16-20` defines
     `verify(value) -> dict[str, str] | None`; routes only inspect `kind` and,
     for admin, `actor_ref` (`subscriber_core_routes.py:51-62`). The test
     verifier (`tests/test_subscriber_core.py:20-26`) maps two literal strings
     and the suite contains no audience, allowlist, or expiry cases.
   - Impact: the required S2S identity contract is unenforceable at the Core
     boundary: a production verifier can accidentally omit any of those
     checks without type/behavioral enforcement, and regression tests would
     not catch it.
   - Fix: model a verified caller context with issuer/audience/service account,
     expiry, kind, and actor reference; inject a verifier configured with the
     Core audience and per-kind allowlists and reject expired/mismatched values
     before routing. Add deterministic tests for wrong audience, unauthorized
     service account, expired identity, absent actor reference, unknown caller,
     and Web-to-admin / admin-to-Web access attempts.

## Minor findings

1. **The session token is returned in JSON in addition to being set as a
   cookie.** `subscriber_core_routes.py:129-130` returns `session_token`.
   This may be intentional for the private Web-to-Core handoff, but it expands
   the chance of Web logging/telemetry exposure. Prefer an internal
   cookie-setting response/one-time handoff and ensure no application logging
   captures this field; document the deliberate boundary if it must remain.

2. **Tests are materially narrower than the claimed failure coverage.**
   `tests/test_subscriber_failure_injection.py` tests audit failure and checks
   absent attributes defaulting to zero; it does not inject Firestore/state,
   GCS/artifact, checksum, or release failures. `tests/test_subscriber_core.py`
   does not exercise session expiry, epoch mismatch, revoke-all, PDF, consent
   persistence, publication idempotency, or activity scoping/90-day filtering.
   Add explicit fake counters and assertions after route execution rather than
   `getattr(..., 0)` checks on a service object that has no counters.

3. **Some internal errors are exposed as differentiable route behavior.**
   `subscriber_core_routes.py:90-93` returns `503 unavailable` for a release
   adapter exception while an invalid/nonpublished release returns `404`; this
   is generally acceptable for an authenticated Web caller, but align error
   policy with the brief's generic safe-error rule and test that no internal
   exception detail is present.

## Evidence checked

- Read the approved Subscriber Web design and plan, Task 6 brief/report/review
  package, and Task 1–5 contract briefs.
- Inspected the four Task 6 implementation/test files plus relevant local
  store, publication, and audit contracts.
- Ran `python -m unittest tests.test_subscriber_core
  tests.test_subscriber_failure_injection -v`: **9 passed** (FastAPI/Starlette
  Python 3.14 deprecation warnings only).
- Manual negative check confirmed that a 1,025-character invite token produces
  a 422 response containing the submitted raw token.

## Non-blocking positives

- Local tests use injected fakes and the reviewed files contain no external
  network, GCP mutation, Telegram, email, or payment call path.
- The local state store enforces account expiry/status, session expiry,
  revocation, and epoch checks on `get_session`; protected bytes are correctly
  withheld on the exercised audit-sink failure path.
- Dashboard-vs-Web role separation and HMAC-only persistence have a useful
  initial test base, but need the missing contract coverage above.
