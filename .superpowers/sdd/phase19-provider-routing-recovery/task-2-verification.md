# Task 2 Local Verification and Future Smoke Gate

Local verdict: **PASS**  
Future Cloud Run/provider smoke: **PREPARED, NOT EXECUTED**

## Scope and safety boundary

- Verification was local and used route selection plus an injected fake
  `post_json` transport for Gemini structured-output request construction.
- No provider API, GCP, Cloud Run, IAM, Secret Manager, Scheduler, or Telegram
  command/API was invoked.
- No credentials, raw provider response bodies, or Telegram payloads were read
  or printed.
- No external calls occurred and no external state was changed.

## Fresh local evidence

| Command | Exit/result |
| --- | --- |
| `python -m unittest tests.test_llm_routing.LlmRoutingTests.test_gemini_client_requests_structured_output_for_stable_aliases` | Exit `0`; `Ran 1 test`; `OK`. Directly invokes `GeminiClient.generate` for `gemini-2.5-flash` and `gemini-2.5-flash-lite` through the injected fake transport. For each model it asserts the exact URL model ID, `responseMimeType=application/json`, and the supplied `responseJsonSchema`. |
| `python -m unittest tests.test_llm_routing tests.test_fixture_loading` | Exit `0`; `Ran 105 tests`; `OK`. Covers active routing, structured JSON response/schema behavior, retry, cooldown, budget, and fixture resolution. |
| `python -m unittest tests.test_phase15ae_limited_live_rollout` | Exit `0`; `Ran 9 tests`; `OK`. |
| `python -m market_briefing validate-samples` | Exit `0`; every listed schema, sample, and example config reported `OK`, including `configs/model_routing.example.json`. |
| `python -m py_compile tests/test_llm_routing.py` | Exit `0`; no output. |
| Local inline Python selection-only assertion using `RuntimeConfig.load`, `load_model_routing`, and `LlmRouter.select` for every route and each of `primary`, `fallback`, and `review` | Exit `0`; `PASS`; no provider client was constructed and no provider call was made. |

## Resolved route contract

- Active routes: `10`.
- Active route steps: `30` (`primary=10`, `fallback=10`, `review=10`).
- Active `github_models_gpt` steps: `0`.
- All `primary` steps resolve `MODEL_GEMINI_FLASH` to
  `gemini-2.5-flash`.
- All `fallback` and `review` steps resolve `MODEL_GEMINI_LITE` to
  `gemini-2.5-flash-lite`.
- The focused assertion called only routing resolution/selection methods;
  `provider_clients_constructed=0` and `provider_calls=0`.
- The separate mocked structured-output test invoked `GeminiClient.generate`
  for both stable model IDs. Its injected `post_json` fake intercepted every
  request, so external provider calls remained `0`.

## Prepared three-target Cloud Run dry-run contract

Targets:

1. `morning_intraday_briefing`
2. `afternoon_briefing`
3. `closing_briefing`

Required runtime values for each target:

```text
LLM_MODE=live
LLM_RUN_CALL_BUDGET=2
LLM_MAX_RETRIES=0
TELEGRAM_MODE=dry_run
```

Pre-deployment assertions must also confirm the effective model values are
exactly:

```text
MODEL_GEMINI_FLASH=gemini-2.5-flash
MODEL_GEMINI_LITE=gemini-2.5-flash-lite
```

Fail closed if an effective value is missing or differs. In particular,
`market_briefing/phase14b_deployment_hardening.py` currently retains a legacy
`gemini-3.5-flash` default, so a future plan must not rely on that default.

## Required safe manifest assertions

The future dry-run gate passes only when safe metadata proves all of the
following for the same target date/namespace:

- Scheduled manifests: `3/3` targets have status `completed`.
- Durable manifests: `3/3` targets have status `completed`.
- Telegram manifests: `3/3` targets have mode/status `dry_run`.
- Telegram API marker: `api_call_performed=false` for all `3/3` targets.
- No non-target live execution or Telegram API call is present.

Only status, target/date/namespace linkage, mode, counts, and the API-call
boolean may be recorded. Do not print secret values, bearer tokens, raw
provider bodies, or Telegram payloads.

## Stop and approval gates

- A Gemini `503`, unresolved credential/model drift, missing/mismatched
  manifest, or quality-gate failure stops the rollout and keeps Telegram in
  `dry_run`.
- This artifact does **not** authorize image deployment or live Telegram.
- Deployment and any future limited-live Telegram window require a separate,
  explicit operator approval after the provider smoke and three-target dry-run
  gate pass.
