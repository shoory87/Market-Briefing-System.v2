### Task 2: local verification and deployment gate

4. Run local no-network tests and mocked structured-output checks for both
   Gemini aliases. Do not call Telegram or mutate GCP.
5. Prepare, but do not execute, a three-target Cloud Run dry-run smoke plan:
   `LLM_MODE=live`, `LLM_RUN_CALL_BUDGET=2`, `LLM_MAX_RETRIES=0`,
   `TELEGRAM_MODE=dry_run`; require scheduled, durable, and Telegram dry-run
   manifests for all three targets and zero Telegram API calls.
6. Only after the dry-run gate passes, request a separate operator decision for
   image deployment and any future limited-live window.

## Acceptance criteria

- Active route count remains 10 and `github_models_gpt` appears in 0 active
  route steps.
- `MODEL_GEMINI_FLASH` and `MODEL_GEMINI_LITE` resolve to the documented stable
  model IDs in local configuration tests.
- Existing routing, JSON schema, and retry/cooldown tests pass; no secret value
  appears in output or artifacts.
- The planned dry-run contract is explicit: three target scheduled manifests
  `completed`, three durable manifests `completed`, three Telegram manifests
  `dry_run`, and `api_call_performed=false` for all three.
- GCP, Cloud Run, IAM, Secret Manager, Scheduler, and Telegram state remain
  unchanged during this plan and local test stage.
- Any future live run requires a new explicit operator approval after the
  provider smoke passes; a Gemini 503 or quality-gate failure stops the rollout.

## Verification commands

```powershell
python -m unittest tests.test_llm_routing tests.test_fixture_loading
python -m unittest tests.test_phase15ae_limited_live_rollout
python -m market_briefing validate-samples
```

For the later dry-run gate, record only safe metadata from manifests. Never
print Secret Manager values, bearer tokens, raw provider response bodies, or
Telegram payloads.

## Risks and mitigations

- **Gemini service outage:** keep the system in Telegram dry-run and stop at
  the provider smoke; do not substitute sample text for a live final briefing.
- **Flash-Lite quality regression:** compare quality/professional scores with
  the existing baseline and promote review to Flash only after evidence.
- **Credential or model drift:** resolve aliases in a local preflight and fail
  closed before any deployment.
- **False production confidence:** separate local tests, provider smoke,
  Cloud Run dry-run, and limited-live approval into distinct gates.

## References

- `market_briefing/llm/router.py`
- `market_briefing/llm/gemini.py`
- `configs/model_routing.example.json`
- `docs/LLM_PROVIDER_ROUTING.md`
- `outputs/phase19_core3_rollout/2026-08-03/phase15ae_limited_live_rollout_verification_report.json`
