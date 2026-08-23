# Task 10 scoped re-review — IAM/package-data remediation

## Release status: READY

The scoped remediation closes the original IAM over-privilege finding. The
default plan now models explicit, distinct Web/Core runtime identities and
validates the complete grant set against an exact allowlist. Package-data
coverage is checked for every on-disk Subscriber template/static asset using
the declared `pyproject.toml` patterns. The deployment evidence remains
local/read-only: no deployment, IAM/DNS/Secret Manager change, artifact build,
network listener, invite, or external send was performed.

## Required IAM reproduction

Using `build_subscriber_deployment_plan()` as the baseline, each extra grant
below was appended and passed through `SubscriberDeploymentPlan.model_validate`:

| Probe | Result |
| --- | --- |
| `allUsers -> subscriber-core: roles/run.invoker` (public Core) | rejected |
| `subscriber-core-runtime -> subscriber-state: roles/owner` | rejected |
| `subscriber-core-runtime -> subscriber-core: roles/run.invoker` | rejected |
| `subscriber-web-runtime -> subscriber-session-hmac-current: roles/secretmanager.secretAccessor` | rejected |
| `dashboard-runtime -> subscriber-state: roles/datastore.user` | rejected |
| Shared Web/Core runtime identity | rejected |

The accepted default grant set is exactly Web invocation of Core, Dashboard
invocation of Core, Core datastore/artifact/audit access, and Core access to
the four named current/previous invite/session HMAC secrets. Runtime account
fields are explicit and fixed to `subscriber-web-runtime` and
`subscriber-core-runtime`; they must differ. No plan fields contain credential
values or token/password/key material. Baseline counters are
`gcp_mutation_count=0`, `external_publication_count=0`, and
`telegram_api_call_count=0`.

## Package-data evidence

The declared patterns in `pyproject.toml` are:

```text
subscriber_templates/*.html
subscriber_static/*.css
subscriber_static/*.js
subscriber_static/*.svg
```

All 13 files currently present under `market_briefing/subscriber_templates/`
and `market_briefing/subscriber_static/` matched one of these patterns. The
focused test performs this same source-tree coverage check. No wheel/sdist was
built because this scoped review is read-only and must not create artifacts;
artifact-local packaging inspection remains a later approved gate.

## Test evidence

Executed locally on 2026-08-02 KST:

```text
python -m unittest tests.test_subscriber_deployment_plan -v
PASS — 7 tests

python tests/subscriber_web_container_smoke.py
PASS — gcp_mutation_count=0, external_publication_count=0,
      telegram_api_call_count=0, email_api_call_count=0, payment_api_call_count=0
      browser_tooling=fallback_in_process_testclient

python -m unittest tests.test_publication_builder tests.test_dashboard_publications tests.test_dashboard_publication_routes -v
PASS — 28 tests (known Python 3.14 Starlette/FastAPI deprecation warnings only)
```

The smoke instantiated both apps in-process with fake local state and exercised
Core, public Web, and cookie-protected Web routes. It used no credentials,
socket/network listener, GCP client, IAM/DNS/secret operation, publication
upload, Telegram/email/payment/social call, or persisted output artifact.

## Findings

No Important or Minor finding remains within this scoped remediation. Actual
immutable image digest verification, wheel-content inspection, browser/same-
image testing, and cloud rollout are intentionally deferred gates; they were
not required or performed here.

NO_GIT: no Git command, commit, push, PR, deployment, IAM/DNS/Secret Manager
mutation, or external send was performed.
