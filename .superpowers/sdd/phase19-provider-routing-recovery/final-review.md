# Phase 19 Provider-Routing Recovery — Final Review

## Strengths

- The implemented active graph matches the Phase 19 plan. `configs/model_routing.example.json:24-164` defines exactly ten routes and thirty active steps; every primary is `gemini` / `flash`, every fallback and review step is `gemini` / `lite`, and no active step references `github_models_gpt`.
- The checked-in defaults and routing documentation agree on the intended stable IDs: `.env.example:13-18` and `docs/LLM_PROVIDER_ROUTING.md:89-97` pin `gemini-2.5-flash` and `gemini-2.5-flash-lite`. The documentation also accurately discloses that this is model-level fallback within one provider, not provider-level isolation (`docs/LLM_PROVIDER_ROUTING.md:65-70`).
- The route regression test covers the exact ten-route set and all three steps (`tests/test_llm_routing.py:56-87`). The direct client test invokes `GeminiClient.generate` for both stable IDs through an injected fake transport and asserts the exact endpoint, JSON response MIME type, and response schema (`tests/test_llm_routing.py:172-212`).
- The future Cloud Run smoke is clearly separated from current evidence. `.superpowers/sdd/phase19-provider-routing-recovery/task-2-verification.md:42-94` records the required three targets, live-LLM/dry-run-Telegram values, manifest assertions, stop conditions, and separate operator approval; it does not claim that this gate ran.
- The review package explicitly surfaces the legacy Phase 14B value as deployment drift (`.superpowers/sdd/phase19-provider-routing-recovery/task-2-verification.md:59-69`) instead of presenting the current local pass as deployment readiness.
- Fresh local review evidence was green: the focused structured-output test passed (1 test), the routing/fixture suite passed (105 tests), the Phase 15AE rollout suite passed (9 tests), sample/config validation passed, both Python test files compiled, a direct selection-only check returned 10 routes/30 steps/0 active GitHub Models steps, and a credential-pattern scan of the five owned files found no credential-shaped values. No provider, GCP, Cloud Run, IAM, Secret Manager, Scheduler, or Telegram call was made during this review.

## Issues

### Critical

None.

### Important

1. **Legacy model drift is documented as deployment-blocking but is not enforced by the executable configuration paths.** `market_briefing/phase14b_deployment_hardening.py:21-26` still defaults `MODEL_GEMINI_FLASH` to `gemini-3.5-flash`; `_deployment_config` copies that default into generated jobs (`market_briefing/phase14b_deployment_hardening.py:234-237`), while `_readiness` does not validate either effective Gemini model ID before reporting `command_plan_ready` (`market_briefing/phase14b_deployment_hardening.py:595-638`). The existing test explicitly expects the obsolete value in generated Cloud Run configuration and commands (`tests/test_phase14b_deployment_hardening.py:101-110`, `tests/test_phase14b_deployment_hardening.py:131-138`). Separately, the canonical local setup helper also writes `gemini-3.5-flash` into `.env` (`scripts/setup_llm_env.ps1:69-80`), and `docs/LIVE_LLM_TEST.md:45-54` still directs operators to that helper while repeating the obsolete ID at `docs/LIVE_LLM_TEST.md:113-119`. Because `.env` and process values override `.env.example` (`market_briefing/config.py:45-52`), following the documented setup path can undo the recovery despite the corrected owned files. **Fix:** make both executable generators derive or validate the same stable IDs, update their tests/docs, and make Phase 14B readiness fail closed on any missing or mismatched effective model value. Until that is done, the deployment-blocking statement is a manual instruction rather than an enforced contract.

2. **The new route-contract regression test is not hermetic and can mask a default-model regression.** `tests/test_llm_routing.py:56-87` loads `RuntimeConfig` without clearing `os.environ`. `RuntimeConfig.load` merges `.env.example`, then the requested env file, then non-empty process variables (`market_briefing/config.py:45-52`), so ambient `MODEL_GEMINI_FLASH` / `MODEL_GEMINI_LITE` values can either produce unrelated failures or conceal a bad checked-in default. The focused fixture tests already show the correct isolation pattern at `tests/test_fixture_loading.py:88-104`, but they assert only the environment-variable names, not the resolved stable model IDs. **Fix:** wrap the route-contract load in `patch.dict("os.environ", {}, clear=True)` (and preferably assert both resolved IDs in the focused fixture tests) so the test proves the repository defaults rather than the reviewer's shell state.

### Minor

None.

## Recommendations

1. Align `scripts/setup_llm_env.ps1`, `docs/LIVE_LLM_TEST.md`, `market_briefing/phase14b_deployment_hardening.py`, and its tests with `gemini-2.5-flash` / `gemini-2.5-flash-lite` before treating the recovery as an end-to-end runnable configuration.
2. Add an executable Phase 14B preflight assertion that blocks command-plan readiness when either effective Gemini model ID differs from the approved stable IDs; retain the existing future manifest and operator-approval gates.
3. Make the new default-route tests environment-independent and rerun the same local verification commands.

## Assessment

**Ready to merge: With fixes.**

The five owned files implement the intended ten-route Gemini-only graph, direct mocked structured-output coverage, documentation, and local no-network verification. However, the branch still contains executable setup/deployment paths that reintroduce the obsolete primary model, and the central regression test does not deterministically prove the checked-in defaults. These are root-contract gaps rather than style concerns and should be fixed before merge.

Python LSP diagnostics were invoked for both modified test files, but no Python language server is installed and the workspace records installation as previously declined. Fresh unit tests, direct route selection, sample validation, AST inspection, and `py_compile` supplied the available local evidence; no type-clean claim is made beyond that evidence.
