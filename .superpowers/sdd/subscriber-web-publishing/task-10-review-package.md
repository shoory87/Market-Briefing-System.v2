# Task 10 review package — deployment dry-run and evidence

Base: `NO_GIT`; inspect current files directly.

## Artifacts

- Plan/brief: `docs/superpowers/plans/2026-08-01-subscriber-web-publishing.md`, `.superpowers/sdd/subscriber-web-publishing/task-10-brief.md`
- Report/evidence: `.superpowers/sdd/subscriber-web-publishing/task-10-report.md`, `docs/PHASE23_SUBSCRIBER_WEB_PUBLISHING.md`
- Changed modules: `subscriber_deployment_plan.py`, `subscriber_deployment_scripts.py`, `subscriber_web_container_smoke.py`, tests, `pyproject.toml`, runtime/runbook/test-plan docs.
- Existing deployment patterns: `dashboard_deployment_plan.py`, `dashboard_deployment_scripts.py`.

## Evidence

- Deployment plan tests: 5 passed.
- Fake in-process container smoke: all five mutation/external counters zero.
- Publication foundation regression: 28 passed.
- No gcloud/network/credentials/IAM/DNS/secret/deploy/Git action.

## Reviewer instructions

Read approved design/plan/brief and existing deployment/runbook docs. Do not edit. Verify:

1. Plan contract is value-free, immutable-input safe, separates Web/Core services/hosts, disables default URL/public Core invoker, grants only least privilege, excludes Dashboard direct data access and forbidden Telegram/email/payment/social secrets, and requires zero design-time mutation counters.
2. Image inputs are explicit immutable-digest placeholders/validated digests; no fake digest or deployed claim; unsafe identifiers/tags/counters rejected.
3. Generated bundle/scripts are review-only/non-executable, clearly approval-gated, contain no actual secret/project values, and no code invokes gcloud/IAM/DNS/Secret Manager.
4. Package data includes all subscriber templates/static assets without breaking existing packaging; docs accurately describe manual invite/revoke/withdraw/key rotation/fail-closed recovery and no public rollout.
5. Container smoke actually instantiates both Core/Web with Task 1–9-compatible fake services and checks basic routes/counters; evidence states browser/production gates still pending. Existing publication tests remain green.

Write detailed review to `.superpowers/sdd/subscriber-web-publishing/task-10-review.md` with Important/Minor/None labels, file/line, impact/fix, and release-blocking status.
