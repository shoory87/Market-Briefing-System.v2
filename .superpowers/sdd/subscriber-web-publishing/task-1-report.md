# Task 1 implementation report

status: DONE

## Changed files

- `market_briefing/subscriber_models.py` — frozen Pydantic v2 subscriber, invite, session, approval, and release contracts with safe-ID, SHA-256, and timezone-aware datetime validation.
- `market_briefing/subscriber_tokens.py` — opaque `id.secret` issuance, keyed HMAC comparison, malformed-token rejection, and secret-safe log/repr redaction.
- `tests/test_subscriber_models.py` — contract tests for status literals, pending consent, immutability, extra fields, safe IDs, checksums, and timezone-aware datetimes.
- `tests/test_subscriber_tokens.py` — entropy/URL-safe format, audience/purpose identifier binding, expiry boundary, HMAC verification, delimiter rejection, and redaction tests.

## Tests run

1. `python -m unittest tests.test_subscriber_models -v`
   - Expected red phase observed: `ModuleNotFoundError: No module named 'market_briefing.subscriber_models'`.
2. `python -m unittest tests.test_subscriber_tokens -v`
   - Expected red phase observed: `ModuleNotFoundError: No module named 'market_briefing.subscriber_tokens'`.
3. `python -m unittest tests.test_subscriber_models tests.test_subscriber_tokens -v`
   - PASS: 8 tests run in 0.007s; `OK`.
   - Captured test output contains no issued raw token or raw token secret.

## Self-review findings and resolutions

- Models use `ConfigDict(extra="forbid", frozen=True)` and exact status/state literals. Resolved by applying the same frozen Pydantic v2 pattern as `publication_models.py`.
- Every persisted identifier is restricted to a safe single-segment identifier; every content/checksum digest is lowercase 64-character SHA-256. Resolved with shared validators.
- Naive datetimes are rejected for all timestamp fields, so request-time expiry checks cannot silently compare mixed timezone values.
- Raw opaque secrets do not appear in `IssuedToken.__repr__`, error messages, or `scrub_token_for_log`; malformed delimiter forms fail closed.

## Concerns or questions

- The approved Task 1 `issue_opaque_token` signature has no `TokenKeyRing` or HMAC-key argument, while later persistence/verification will need the same durable key ring to reproduce `secret_hmac` across process restarts. This task therefore uses a process-local issuance key only to satisfy the frozen no-argument contract. Before wiring issuance to a durable store in a later task, the approved interface should be extended or issuance should be moved behind the key-ring-owning service so stored HMACs are generated with `TokenKeyRing.current()`.
- No commit hash: this workspace is not a Git repository and no Git command was run.

---

# Review-fix addendum

status: DONE

## Changed files

- `docs/PHASE23_SUBSCRIBER_WEB_PUBLISHING.md` — created the required local Task 1 evidence record with focused commands, PASS results, no-raw-token evidence, injected-key security note, and zero external-mutation counters.
- `tests/test_subscriber_models.py` — added direct `SubscriberRelease` coverage for all six valid state literals, optional timestamps, safe IDs, SHA-256 content hash validation, and extra-field rejection.
- `tests/test_subscriber_tokens.py` — added a token-bearing malformed-input exception-path assertion proving the raw secret text is absent from the exception output.

## Tests run

1. `python -m unittest tests.test_subscriber_models.SubscriberModelTests.test_release_accepts_all_states_and_optional_timestamps tests.test_subscriber_models.SubscriberModelTests.test_release_rejects_unsafe_ids_hash_and_extra_fields -v`
   - PASS: 2 tests run in 0.009s; `OK`.
2. `python -m unittest tests.test_subscriber_models tests.test_subscriber_tokens -v`
   - PASS: 13 tests run in 0.023s; `OK`.
   - Includes the raw-secret redaction exception-path test; output contains no raw issued token or raw secret.

## Self-review findings and resolutions

- The required Phase 23 evidence record was absent; created it with only local test evidence and explicit zero values for all forbidden external-mutation counters.
- `SubscriberRelease` had implementation validation but lacked direct coverage; tests now exercise all six public states and contract-rejection boundaries.
- Token malformed-input handling returns fixed error labels; a token-bearing invalid `key_id` is now regression-tested to ensure its raw secret component is never echoed.

## Concerns or questions

- None. No commit hash: this workspace is not a Git repository and no Git command was run.

---

# Release-state coverage addendum

status: DONE

## Changed files

- `tests/test_subscriber_models.py` — added a direct assertion that the unsupported `SubscriberRelease.state` literal `ARCHIVED` is rejected, while retaining the existing unsafe-ID, hash, and extra-field cases.

## Tests run

- `python -m unittest tests.test_subscriber_models tests.test_subscriber_tokens -v`
  - PASS: 13 tests run in 0.024s; `OK`.

## Self-review findings and resolutions

- Valid-state coverage alone could not demonstrate rejection of an unsupported release state. The direct invalid-literal assertion now protects the exact Pydantic literal boundary.

## Concerns or questions

- None. No commit hash: this workspace is not a Git repository and no Git command was run.

## Report correction

The original process-local issuance-key concern is superseded by the security-fix addendum below. The final Task 1 status is `DONE`; the addendum's injected durable-key implementation and focused test evidence are the authoritative final record.

---

# Security-fix addendum

status: DONE

## Changed files

- `market_briefing/subscriber_models.py` — added required, safe `key_id` fields to immutable invite and session records.
- `market_briefing/subscriber_tokens.py` — removed the process-local issuance key; opaque token issuance now requires injected durable `key_id` and `key`, and persists the `key_id` in `IssuedToken`.
- `tests/test_subscriber_models.py` — added invite/session `key_id` acceptance and unsafe-ID rejection coverage.
- `tests/test_subscriber_tokens.py` — updated issuance to use explicit test keys and added injected-key HMAC, key ID, current-key, retired-key rotation, and raw-secret-redaction coverage.

## Tests run

1. Red phase: `python -m unittest tests.test_subscriber_models -v`
   - Expected failure observed after adding the new contract test: invite rejected the unknown `key_id` field.
2. Red phase: `python -m unittest tests.test_subscriber_models tests.test_subscriber_tokens -v`
   - Expected failures observed: missing model `key_id` fields and `issue_opaque_token()` rejected injected `key_id`.
3. `python -m unittest tests.test_subscriber_models -v`
   - PASS: 5 tests run in 0.002s; `OK`.
4. `python -m unittest tests.test_subscriber_models tests.test_subscriber_tokens -v`
   - PASS: 10 tests run in 0.007s; `OK`.
   - Test output contains no raw issued token or raw secret.

## Self-review findings and resolutions

- Removed `_ISSUANCE_HMAC_KEY`; no token HMAC key is generated or retained at module/process scope.
- `issue_opaque_token` now rejects invalid key IDs and non-32-byte durable key material before issuing a token.
- `IssuedToken.key_id` lets persistence attach each token HMAC to the key required for verification after rotation; the rotation test proves a retired token verifies only with its recorded retired key, while a current token verifies with the current key.
- `IssuedToken.__repr__` continues to redact both the opaque token and HMAC; errors use fixed labels and contain no secret material.

## Concerns or questions

- None for Task 1. Later store/core wiring must persist the returned `key_id` with the invite or session and select the matching entry from `TokenKeyRing.verify_keys()` for verification.
- No commit hash: this workspace is not a Git repository and no Git command was run.
