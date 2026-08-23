# PHASE15AF_PROVIDER_RESILIENCE.md

## Summary

Phase 15AF is the provider and quality resilience fix pack after the 2026-06-29 Phase 15AE core 3 stability run.

The rollout safety controls worked, but two target briefings failed before Telegram send:

```text
morning_intraday_briefing: Gemini primary HTTP 503, fallback analysis self-flagged template_like_output=true
afternoon_briefing: Gemini primary HTTP 503, GitHub Models fallback HTTP 429
closing_briefing: completed and Telegram live send confirmed
```

This phase does not enable broad scheduled Telegram live.

## Scope

Implemented:

```text
- Add a morning_intraday_briefing compact analysis prompt for Gemini and GitHub fallback routes.
- Keep the prompt focused on live money flow, turnover, ETF/theme flow, program trade, and next-hour checks.
- Reduce morning_intraday analysis token budget to a tighter provider-safe range.
- Add morning_intraday template_like_output false-positive correction when the output is demonstrably case-specific.
- Preserve the rule that live mode does not silently fall back to deterministic/sample output.
```

Not implemented:

```text
- No provider quota bypass.
- No broad live scheduler transition.
- No Telegram live execution.
- No Cloud Run mutation.
- No model routing table change.
```

## Acceptance

The hardening is accepted locally when:

```text
python -m unittest tests.test_llm_routing
python -m unittest
python -m market_briefing validate-samples
python -m market_briefing eval-report
```

all pass.

## Next Decision

After this fix pack is deployed to Cloud Run, the next live check should be conservative:

```text
1. Build/deploy the Phase 15AF image to all 9 Cloud Run Jobs while keeping default TELEGRAM_MODE=dry_run and LLM_RUN_CALL_BUDGET=2.
2. Run one dry-run provider smoke for morning_intraday_briefing with a controlled temporary budget.
3. If morning_intraday passes, run one dry-run provider smoke for afternoon_briefing after provider capacity is available.
4. Only after dry-run evidence is stable, generate a new limited live rollout plan.
```

Broad scheduled Telegram live remains closed until a separate approval.

## 2026-06-29 Deployment And Smoke Result

Phase 15AF was deployed to Cloud Run in dry-run mode.

Deployment:

```text
image: asia-northeast3-docker.pkg.dev/marketsignalnote-v2/market-briefing/market-briefing-system-v2:latest
image_digest: sha256:91ca258e67a8d5ae1faa72dfa05a26a63a71f211818e38169900dc733a08af06
jobs_updated: 9/9
post_deploy_runtime_guard: 9/9 PASS
default_telegram_mode: dry_run
default_llm_run_call_budget: 2
confirm_live_send_arg: absent
```

Morning intraday provider smoke:

```text
briefing_type: morning_intraday_briefing
execution: market-briefing-morning-intraday-briefing-nqnhq
execution_override: TELEGRAM_MODE=dry_run, LLM_RUN_CALL_BUDGET=8
scheduled_status: completed
quality_score: 94
professional_quality_score: 94
analyst_review_issue_codes: []
telegram_dispatch_status: ready
telegram_api_call_performed: false
phase15h_strict_status: PASS
phase15i_status: PASS
provider_limit_blocked_count: 0
post_smoke_runtime_guard: 9/9 PASS
```

LLM route observation:

```text
Gemini primary still returned provider_error HTTP 503 on generation steps.
GitHub Models fallback succeeded for analysis_output, analyst_memo, and final_briefing.
GitHub Models review succeeded.
The new morning_intraday compact fallback path prevented the previous template_like_output failure.
```

Afternoon provider smoke:

```text
briefing_type: afternoon_briefing
first_execution: market-briefing-afternoon-briefing-zvcjl
first_execution_result: failed
first_execution_reason: Gemini primary HTTP 503 and GitHub Models fallback read timeout
retry_execution: market-briefing-afternoon-briefing-54rh6
retry_execution_override: TELEGRAM_MODE=dry_run, LLM_RUN_CALL_BUDGET=8, LLM_TIMEOUT_SECONDS=120
scheduled_status: completed
quality_score: 94
professional_quality_score: 98
analyst_review_issue_codes: []
telegram_dispatch_status: ready
telegram_api_call_performed: false
phase15h_strict_status: PASS
phase15i_status: PASS
provider_limit_blocked_count: 0
post_smoke_runtime_guard: 9/9 PASS
```

Afternoon route observation:

```text
Gemini primary still returned provider_error HTTP 503 on generation steps.
GitHub Models fallback succeeded after increasing the execution timeout to 120 seconds.
GitHub Models review succeeded.
The final_briefing.parts and Telegram payload were verified as readable Korean via UTF-8 parsing.
```

Next step:

```text
Phase 15AG provider capacity decision was generated from the two Phase 15AF dry-run smokes.
Result: READY_FOR_LIMITED_LIVE_PLAN, evidence_ready true.
The next step is allowed to generate a guarded limited live rollout plan only after explicit operator approval.
Do not open broad scheduled Telegram live.
```

## Phase 15AG Follow-up

Generated artifacts:

```text
report_json: outputs/phase15ag_provider_capacity_decision/2026-06-29/phase15ag_provider_capacity_decision.json
report_md: outputs/phase15ag_provider_capacity_decision/2026-06-29/phase15ag_provider_capacity_decision.md
overall_status: READY_FOR_LIMITED_LIVE_PLAN
evidence_ready: true
target_llm_timeout_seconds: 120
restore_llm_timeout_seconds: 60
gcp_execution: false
telegram_api_execution: false
broad_live_allowed_by_this_report: false
```

Implementation note:

```text
Phase 15AE generated target-live operator scripts now set LLM_TIMEOUT_SECONDS=120 for the three target jobs.
The generated restore script returns target jobs to LLM_TIMEOUT_SECONDS=60 and LLM_RUN_CALL_BUDGET=2.
This only changes generated operator scripts; it does not execute GCP commands or Telegram API calls.
```
