# Phase 19 Provider-Routing Recovery — Final Scoped Re-review

## FINDINGS

1. **ADDRESSED — executable stable-model defaults and fail-closed deployment readiness.** `market_briefing/phase14b_deployment_hardening.py:21-29` defines both approved stable IDs and uses them as the generated deployment defaults. `_readiness` evaluates both effective Gemini values and includes that result in `command_plan_ready` (`market_briefing/phase14b_deployment_hardening.py:620-656`). The positive artifact test now pins both generated values and the command text (`tests/test_phase14b_deployment_hardening.py:101-110`, `tests/test_phase14b_deployment_hardening.py:130-138`), while the drift regression proves an obsolete explicit Flash value makes readiness false (`tests/test_phase14b_deployment_hardening.py:154-189`). A separate local assertion confirmed that both Flash drift and Lite drift are rejected.

   `scripts/setup_llm_env.ps1:69-80` now writes `gemini-2.5-flash` and `gemini-2.5-flash-lite`. `docs/LIVE_LLM_TEST.md:23-27`, `docs/LIVE_LLM_TEST.md:45-74`, and `docs/LIVE_LLM_TEST.md:104-115` document the retired GitHub Models boundary, stable Gemini setup, explicit approval before a local live call, and Phase 14B fail-closed behavior.

2. **ADDRESSED — environment-hermetic active-route contract.** `tests/test_llm_routing.py:56-90` clears ambient `os.environ`, asserts both repository-resolved stable IDs, and verifies every primary/fallback/review selection across the exact ten-route set. The test also passed when the parent process deliberately supplied invalid ambient Flash and Lite values, confirming that ambient state cannot mask or corrupt the checked-in default contract. Focused fixture coverage additionally asserts resolved model IDs under a cleared environment (`tests/test_fixture_loading.py:88-118`).

3. **New breakage: none found.** Scoped source, test, script, documentation, compile, sample-validation, route, and rollout checks were green. Remaining `gemini-3.5-flash` occurrences in the scoped tests are explicit negative/generic routing fixtures, including the Phase 14B drift rejection case; none is an active default or operator setup value.

## VERDICT

**PASS. Ready to merge: Yes.** Both prior Important findings are addressed. This verdict covers the local provider-routing recovery and its fail-closed deployment-plan contract; it does not authorize or claim completion of provider smoke, Cloud Run deployment, or Telegram delivery.

## VERIFICATION

- `python -m unittest -v tests.test_llm_routing.LlmRoutingTests.test_gemini_client_requests_structured_output_for_stable_aliases` — exit 0; 1 test; OK.
- `python -m unittest tests.test_phase14b_deployment_hardening tests.test_llm_routing tests.test_fixture_loading` — exit 0; 114 tests; OK.
- `python -m unittest tests.test_phase15ae_limited_live_rollout` — exit 0; 9 tests; OK.
- `python -m market_briefing validate-samples` — exit 0; all listed schemas, samples, and example configurations reported `OK`, including `configs/model_routing.example.json`.
- `python -m py_compile market_briefing/phase14b_deployment_hardening.py tests/test_phase14b_deployment_hardening.py tests/test_llm_routing.py tests/test_fixture_loading.py` — exit 0.
- Hostile ambient-model run of `test_all_briefing_routes_use_gemini_only_active_steps` — exit 0; 1 test; OK.
- Direct `_gemini_model_readiness` checks — stable pair accepted; Flash mismatch rejected; Lite mismatch rejected.
- PowerShell parser check for `scripts/setup_llm_env.ps1` — no syntax errors.
- Credential-pattern scan across the six fix-wave code/config/documentation files — no credential-shaped values.
- AST scans across the four Python files — no broad/bare exception handlers or silent `return None` fallbacks.
- LSP diagnostics were invoked for all four Python files, but `basedpyright` is not installed and the workspace records installation as previously declined. The passing compile and runtime gates are the available local evidence.
- No provider API, GCP, Cloud Run, IAM, Secret Manager, Scheduler, or Telegram operation was invoked during this re-review.
