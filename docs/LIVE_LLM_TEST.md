# LIVE_LLM_TEST.md

This document fixes the local live LLM test flow before production delivery.

## Scope

Live LLM tests are limited to local CLI execution.

```text
Included:
- Gemini calls through GEMINI_API_KEY
- Stable Flash and Flash-Lite alias checks
- Routed llm-check execution
- Morning intraday live pipeline smoke test

Excluded:
- Telegram real send
- Cloud Run deployment
- GitHub Actions secret wiring
- GCP Secret Manager wiring
```

## Provider compatibility

GitHub Models was retired on 2026-07-30 and is not part of the active route.
The historical client, token setting, and model aliases remain in the repository
for compatibility and forensics only; do not use them as a live fallback.

Local secret storage:

```text
.env
```

The repository must only keep:

```text
.env.example
```

The token value must never be committed, pasted into docs, or printed in logs.

GitHub GPT calls that need JSON output use `response_format=json_schema`.

## Local Setup

Create or update the Gemini values in `.env` without printing secret values:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/setup_llm_env.ps1 -GeminiOnly
```

## Gemini route smoke test

The active primary route uses Gemini Flash:

```powershell
python -m market_briefing llm-check --briefing-type morning_briefing --step primary --execute
```

The active fallback uses Gemini Flash-Lite:

```powershell
python -m market_briefing llm-check --briefing-type morning_intraday_briefing --step fallback --execute
```

## Full Live Smoke Test

Run this only after the Gemini credential is present and an operator explicitly
approves the local provider call:

```powershell
python -m market_briefing run --input fixtures/intraday_sample_input.json --llm-mode live
```

Expected minimum result:

```text
quality_score >= 85
quality_status: pass
delivery_decision: send
telegram_parts <= 2
```

## Troubleshooting

```text
credential_status: missing
  .env does not contain the selected provider key.

401 or 403
  GEMINI_API_KEY is invalid, expired, or lacks access to the selected Gemini model.

404 or 422
  The configured Gemini model ID is unavailable. Restore the approved stable IDs below.

429
  Gemini quota was reached. Stop the smoke and wait for quota recovery.

Invalid JSON output
  Keep the raw response, then tighten the prompt or add a repair pass before delivery.
```

## Current Routing Targets

```text
MODEL_GPT_STRATEGIST=openai/gpt-4.1
MODEL_GPT_MINI=openai/gpt-4.1-mini
MODEL_GEMINI_FLASH=gemini-3.5-flash
MODEL_GEMINI_LITE=gemini-3.1-flash-lite
```

The GPT values are retained only for historical client compatibility. Phase 14B
deployment readiness fails closed if either effective Gemini ID differs from the
approved stable values.
