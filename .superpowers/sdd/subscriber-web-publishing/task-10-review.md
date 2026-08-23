# Task 10 review — deployment dry-run and evidence

## Release status: BLOCKED

The read-only boundary, explicit digest placeholder, non-executable operator
bundle, package-data entries, runbook procedures, and zero-counter local smoke
are present.  The proposed deployment-plan validator nevertheless permits
privileges prohibited by the approved Subscriber Web/Core boundary.  It must not
be treated as a release gate until the finding below is fixed and covered by
negative tests.

## Important

### [Important] The plan does not enforce the claimed least-privilege/IAM separation

- **Location:** `market_briefing/subscriber_deployment_plan.py:80-97`
- **Impact:** `ServiceAccountGrant.roles` accepts every string beginning with
  `roles/`; the post-validator only performs a few substring checks.  As a
  result, a plan based on `build_subscriber_deployment_plan()` successfully
  validates when augmented with either of these prohibited grants:

  ```text
  subscriber-core-runtime -> subscriber-state:
    roles/owner
  subscriber-web-runtime -> subscriber-invite-hmac-current:
    roles/secretmanager.secretAccessor
  ```

  The latter directly contradicts the approved Web boundary (no HMAC-secret
  IAM); the former is not Core least privilege.  The contract also has no
  distinct `web_runtime_service_account` and `core_runtime_service_account`
  fields, so it cannot prove the documented prohibition on shared Web/Core
  identities.  A `subscriber-core-runtime -> subscriber-core:
  roles/run.invoker` grant also validates, leaving the intended Web identity
  unbound in the model.
- **Reproduction:** A read-only `SubscriberDeploymentPlan.model_validate(...)`
  probe accepted all three cases above (including `dashboard-runtime ->
  subscriber-core: roles/run.admin`).  This was run locally; no cloud action
  occurred.
- **Fix:** Model the Web and Core runtime identities explicitly and require them
  to differ.  Replace prefix/substrings with an exact principal/resource/role
  allowlist: Web may invoke only Core; Core may receive only its documented
  Firestore, immutable-publication-reader, create-only-audit-writer, and named
  HMAC-secret access; Dashboard may only invoke Core.  Reject every other role,
  resource, or identity combination, particularly Secret Manager access from
  Web and broad owner/admin roles.  Add negative tests for the reproduced
  cases, shared runtime identities, and unauthorized Core invokers.

## Minor

### [Minor] Package-data check validates TOML text but not a built wheel

- **Location:** `tests/test_subscriber_deployment_plan.py:61-66`
- **Impact:** The entries and on-disk assets are currently correct, but this
  test would pass if packaging behavior later excluded them (for example, a
  setuptools configuration interaction).  The local environment has no usable
  `python -m build` entry point, so a wheel-content inspection was not run.
- **Fix:** In an environment with the project build tooling available, build a
  wheel to a temporary directory and assert every subscriber template/static
  asset is present in it.  Keep that test offline and artifact-local.

## None / verified items

- `subscriber_deployment_scripts.py:15-50` renders review text only; every
  `gcloud` shape is commented and the bundle is explicitly
  `OPERATOR-RUN`/`APPROVAL-REQUIRED`.  No deployment/IAM/DNS/secret API is
  invoked by the reviewed modules.
- `subscriber_deployment_plan.py:72-76` accepts only
  `IMAGE_DIGEST_REQUIRED` or a SHA-256 digest reference; mutable tags are
  rejected.  `docs/PHASE23_SUBSCRIBER_WEB_PUBLISHING.md:44-62` accurately says
  the placeholder is not a deployed digest and public exposure did not occur.
- `pyproject.toml` includes the existing subscriber HTML/CSS/JS/SVG files and
  preserves the prior dashboard/publication package-data entries.
- `docs/RUNTIME_AND_SECRETS.md:358-375`, `docs/RUNBOOK.md:156-180`, and
  `docs/TEST_PLAN.md:620-631` accurately describe the value-free boundary,
  manual invite/revoke/withdrawal/key-rotation/fail-closed procedure, and the
  remaining approved cloud gates.
- `subscriber_web_container_smoke.py:103-125` instantiates both FastAPI apps
  in-process with local fake state, caller verifier, publication reader,
  audit/read-state, and Web Core facade.  It exercises a Core caller route,
  public Web route, and cookie-protected Web report; the five requested counters
  remain zero.  Browser/same-image/actual-cloud gates are explicitly still
  pending.

## Commands rerun during review

```text
python -m unittest tests.test_subscriber_deployment_plan -v
PASS — 5 tests

python tests/subscriber_web_container_smoke.py
PASS — gcp_mutation_count=0, external_publication_count=0,
telegram_api_call_count=0, email_api_call_count=0, payment_api_call_count=0

python -m unittest tests.test_publication_builder tests.test_dashboard_publications tests.test_dashboard_publication_routes -v
PASS — 28 tests (two pre-existing Python 3.14 FastAPI/Starlette deprecation warnings)
```

No Git, GCP, network publication, credential, IAM, DNS, secret, invite, or
external-message action was performed for this review.
