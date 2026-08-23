# Task 1 Implementation Report

Status: DONE

## Changed files

- `configs/model_routing.example.json`
  - Preserved the `model_routing.v1` provider schema and existing Gemini/GitHub aliases.
  - Changed all ten routes so `primary` uses Gemini `flash` and `fallback`/`review` use Gemini `lite`.
  - Removed `github_models_gpt` from all active route steps while retaining its historical provider definition.
- `.env.example`
  - Set `MODEL_GEMINI_FLASH=gemini-2.5-flash`.
  - Kept `MODEL_GEMINI_LITE=gemini-2.5-flash-lite`.
  - Clarified that GPT aliases are retained only for historical client compatibility.
- `docs/LLM_PROVIDER_ROUTING.md`
  - Documented the Gemini-only active graph, stable model IDs, single-provider failure limitation, and explicit live gate.
- `tests/test_llm_routing.py`
  - Added a complete ten-route/three-step assertion that rejects any non-Gemini active route and pins Flash primary versus Lite fallback/review.
  - Updated the step-scoped cooldown fixture for same-provider, different-model routing.
- `tests/test_fixture_loading.py`
  - Updated focused resolved-route assertions to require Gemini Lite fallback.

## RED

Command:

```text
python -m unittest tests.test_llm_routing tests.test_fixture_loading
```

Result before config/documentation changes: expected failure, exit code 1.

```text
Ran 104 tests in 0.201s
FAILED (failures=33)
```

The failures were caused by active `github_models_gpt` route steps, the retired
`gemini-3.5-flash` default, and Flash being used where Lite is required for
fallback/review.

## GREEN

Command:

```text
python -m unittest tests.test_llm_routing tests.test_fixture_loading
```

Result after the minimal routing and test-fixture changes: exit code 0.

```text
Ran 104 tests in 0.072s
OK
```

## Sample validation

Command:

```text
python -m market_briefing validate-samples
```

Result: exit code 0. All listed schemas, expected samples, and example configs
reported `OK`, including `configs/model_routing.example.json`.

Additional local diagnostic:

```text
python -m py_compile tests/test_llm_routing.py tests/test_fixture_loading.py
```

Result: exit code 0.

## Concerns

- Gemini is now the only active provider, so provider-level authentication,
  quota, or availability failure can affect primary, fallback, and review at
  the same time. Lite fallback is model-level mitigation, not cross-provider
  failover.
- This is a local-only recovery and does not authorize live execution. No
  external provider API was called. Live use remains gated on a valid
  `GEMINI_API_KEY`, successful local validation, explicit operator approval,
  and explicit `--llm-mode live` selection.
- The basedpyright language server is not installed in this workspace; the
  focused unit suite and `py_compile` supplied local Python validation instead.
