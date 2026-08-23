# Task 2 Implementation Report

Status: DONE

## Result

Completed local, no-network verification and prepared the safe future
three-target smoke-gate checklist. The only code-tree change is focused test
coverage in `tests/test_llm_routing.py`; no production source, config, or
project documentation was changed. No external call occurred.

Artifact:

`C:\Users\kimse\Documents\Codex\market-briefing-system.v2\.superpowers\sdd\phase19-provider-routing-recovery\task-2-verification.md`

## Commands and results

- `python -m unittest tests.test_llm_routing.LlmRoutingTests.test_gemini_client_requests_structured_output_for_stable_aliases`
  - Exit `0`; `Ran 1 test`; `OK`.
  - The injected fake transport captured requests for both
    `gemini-2.5-flash` and `gemini-2.5-flash-lite`; each request carried the
    exact URL model ID, JSON response MIME type, and response JSON schema.
- `python -m unittest tests.test_llm_routing tests.test_fixture_loading`
  - Exit `0`; `Ran 105 tests`; `OK`.
- `python -m unittest tests.test_phase15ae_limited_live_rollout`
  - Exit `0`; `Ran 9 tests`; `OK`.
- `python -m market_briefing validate-samples`
  - Exit `0`; all reported schemas, samples, and example configs were `OK`,
    including `configs/model_routing.example.json`.
- `python -m py_compile tests/test_llm_routing.py`
  - Exit `0`; no output.
- Inline local selection-only routing assertion across all routes and
  `primary`/`fallback`/`review`
  - Exit `0`; `10` routes, `30` steps, `0` active
    `github_models_gpt` steps.
  - Primary resolved to `gemini-2.5-flash`; fallback and review resolved to
    `gemini-2.5-flash-lite`.
  - No provider client was constructed; provider call count was `0`.

## Fix round 1

- Added
  `LlmRoutingTests.test_gemini_client_requests_structured_output_for_stable_aliases`
  in `tests/test_llm_routing.py`.
- The test uses the existing `GeminiClient(..., post_json=fake_post)` seam and
  invokes `GeminiClient.generate` once for each stable Gemini model ID.
- It asserts, for both aliases, the generated URL model ID plus
  `generationConfig.responseMimeType` and
  `generationConfig.responseJsonSchema`.
- The fake handles every request locally; provider/API call count remained
  `0`.

## Concerns

- The future provider/Cloud Run dry-run was deliberately not executed. Its
  manifests remain required future evidence, not a current pass claim.
- `market_briefing/phase14b_deployment_hardening.py` still contains a legacy
  `MODEL_GEMINI_FLASH=gemini-3.5-flash` default. The prepared gate therefore
  requires effective Cloud Run model values to be asserted as
  `gemini-2.5-flash` and `gemini-2.5-flash-lite` before deployment; any drift
  blocks the rollout.
- Gemini is the sole active provider. A Gemini `503`, credential/quota issue,
  or quality-gate failure stops the rollout; Lite is model-level fallback, not
  provider-level isolation.
- Image deployment and any live Telegram run remain blocked pending a separate
  explicit operator approval after the provider smoke and dry-run manifest
  gate pass.
