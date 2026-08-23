# Task 11 brief — full verification and handoff gate

## Objective

Run the final local/read-only verification for the approved Subscriber Web
Publishing design, produce evidence under `output/subscriber-web/`, update the
Phase 23 evidence document with an honest local/container verdict, and stop at
the next user approval gate.

## Scope

- Run the focused subscriber suite and full unittest regression.
- Run the existing container workflow or, if unavailable in this environment,
  record the exact unavailable dependency and run the strongest in-process
  same-code smoke fallback without claiming image evidence.
- Run available browser/HTML accessibility/SEO and PDF/checksum verification;
  record unavailable tooling honestly rather than fabricating screenshots or
  renders.
- Run a prescribed read-only security scan over source/config/docs and review
  all matches for secrets, unsafe routes, raw tokens, and direct external-send
  paths.
- Produce a requirement-by-requirement audit mapping spec sections to evidence.
- Update `docs/PHASE23_SUBSCRIBER_WEB_PUBLISHING.md` so it distinguishes local
  PASS from cloud deployment readiness and states that public availability has
  not been established.

## Explicit prohibitions

Do not deploy, build/push to a registry, mutate IAM/DNS/Secret Manager,
create real subscriber records, send invites, call Telegram/email/payment or
social integrations, open a network listener, or commit/push. Local evidence
files may be created under `output/subscriber-web/` and must not contain
credentials or raw tokens.

## Required report

Write `task-11-report.md` with exact commands, exit codes/counts, evidence
paths, unavailable-tool fallbacks, risks, and a final local-readiness verdict.
Mark any unperformed cloud/browser/PDF/image gate as deferred rather than
PASS. Do not edit implementation files unless a verification-only fixture or
test correction is strictly required and documented.
