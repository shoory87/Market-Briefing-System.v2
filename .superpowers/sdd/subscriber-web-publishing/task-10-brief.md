# Task 10 brief — configuration, packaging, deployment dry-run, and runbook evidence

Plan identity: `docs/superpowers/plans/2026-08-01-subscriber-web-publishing.md`, Task 10. Read AGENTS.md, approved design/plan, Tasks 1–9 reports, existing dashboard deployment plan/scripts, `docs/RUNTIME_AND_SECRETS.md`, `docs/RUNBOOK.md`, and `docs/TEST_PLAN.md` before coding.

## Objective and safety boundary

Produce reviewable, read-only deployment/configuration artifacts for the separate public Subscriber Web and private Subscriber Core. Package templates/static assets correctly, document secret names/service-account roles without values, add runbook/test gates, and prove fake container startup with zero external/GCP/Telegram/email/payment mutations. Never run `gcloud`, write IAM/DNS/secrets, deploy, expose public URLs, send messages, or create real subscriber data.

## Allowed files

- Modify `pyproject.toml` package-data only to include subscriber templates/static assets (preserve existing dependencies and scripts).
- Modify `docs/RUNTIME_AND_SECRETS.md`, `docs/RUNBOOK.md`, and `docs/TEST_PLAN.md` with value-free Phase 23 boundaries, manual invite/revoke/withdrawal/key-rotation/fail-closed recovery, and verification gates.
- Create `market_briefing/subscriber_deployment_plan.py`.
- Create `market_briefing/subscriber_deployment_scripts.py`.
- Create `market_briefing/subscriber_web_container_smoke.py`.
- Create `tests/subscriber_web_container_smoke.py`.
- Create `tests/test_subscriber_deployment_plan.py`.
- Update/create `docs/PHASE23_SUBSCRIBER_WEB_PUBLISHING.md` as evidence only.

No `.env`/API-key edits, no existing publication/Telegram behavior changes, no real output upload, and no Git operations.

## Required deployment-plan contract

Implement value-free Pydantic contracts equivalent to:

```python
class ServiceAccountGrant(BaseModel):
    service_account: str
    resource: str
    roles: tuple[str, ...]

class SubscriberDeploymentPlan(BaseModel):
    web_service: str
    core_service: str
    public_hosts: tuple[str, str]
    default_url_disabled: bool
    service_accounts: tuple[ServiceAccountGrant, ...]
    secret_names: tuple[str, ...]
    gcp_mutation_count: int
    external_publication_count: int
    telegram_api_call_count: int
```

Validate separate Web/Core services, `briefings.example.com` and `app.briefings.example.com` host roles, default URL disabled, no public Core invoker, no Dashboard direct Firestore/GCS/audit/HMAC grant, Web no storage/audit IAM, Core least privilege only, no Telegram Bot/payment/email/social secrets, durable HMAC key names only, and all design-time mutation counters exactly zero. Reject mutable image tags/unsafe identifiers/real secret values. Generated scripts/manifests must be reviewable strings and explicitly marked operator-run/approval-required; never execute them.

## Container smoke and evidence

Use fake local state, token/caller verifier, publication reader, audit/read-state, Core client, and Web app. Start/instantiate both apps in-process only; assert health/basic public/protected route contracts and output counters:

```text
gcp_mutation_count=0
external_publication_count=0
telegram_api_call_count=0
email_api_call_count=0
payment_api_call_count=0
```

No credentials/network listener/external transport. If browser tooling is absent, state the deterministic fallback. The evidence document must include exact commands/results, output paths if any local artifacts are generated, image digest placeholder/required input (never a fake digest presented as deployed), known risks, and explicit `deployment/public exposure did not occur`.

## Tests and handoff

Write failing deployment tests first. Cover plan validation, IAM/service separation, host/default URL guards, secret-name allowlist, script read-only markers/no `gcloud` execution, package-data inclusion, smoke counters, and existing publication foundation. Run:

```text
python -m unittest tests.test_subscriber_deployment_plan -v
python tests/subscriber_web_container_smoke.py
python -m unittest tests.test_publication_builder tests.test_dashboard_publications tests.test_dashboard_publication_routes -v
```

Record exact output and `NO_GIT` in `docs/PHASE23_SUBSCRIBER_WEB_PUBLISHING.md` and `.superpowers/sdd/subscriber-web-publishing/task-10-report.md`. Do not commit, deploy, send, or create a PR.
