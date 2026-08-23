# Phase 19 Provider-Routing Recovery — Final Fix Report

Status: DONE

## Changed files

- `market_briefing/phase14b_deployment_hardening.py`
  - Pins Phase 14B generated Gemini defaults to `gemini-2.5-flash` and `gemini-2.5-flash-lite`.
  - Adds an independent approved-model readiness contract.
  - Makes `command_plan_ready` fail closed when either effective Gemini model ID is missing or mismatched.
- `scripts/setup_llm_env.ps1`
  - Writes the two approved stable Gemini IDs while retaining historical GitHub client settings.
- `docs/LIVE_LLM_TEST.md`
  - Documents the Gemini-only active route, stable IDs, explicit local live-call approval gate, and historical-only GitHub Models compatibility.
- `tests/test_phase14b_deployment_hardening.py`
  - Pins stable generated values and adds a drift-readiness regression test.
- `tests/test_llm_routing.py`
  - Clears ambient `os.environ` in the active route-contract test and asserts repository-resolved stable IDs.
- `tests/test_fixture_loading.py`
  - Asserts resolved stable model IDs for focused morning-intraday and afternoon routes.
- `.superpowers/sdd/phase19-provider-routing-recovery/final-fix-report.md`
  - Records this fix wave and verification evidence.

## RED evidence

Command:

```powershell
python -m unittest tests.test_phase14b_deployment_hardening tests.test_llm_routing tests.test_fixture_loading
```

Result before production/config changes: expected failure, exit code 1.

```text
Ran 114 tests in 0.359s
FAILED (failures=2)
```

Expected failures:

1. `test_generates_hardened_container_and_gcloud_artifacts` received obsolete `gemini-3.5-flash` instead of `gemini-2.5-flash`.
2. `test_command_plan_is_not_ready_when_effective_gemini_models_drift` received `command_plan_ready=True` for the obsolete explicit Flash ID.

## GREEN evidence

Command:

```powershell
python -m unittest tests.test_phase14b_deployment_hardening tests.test_llm_routing tests.test_fixture_loading
```

Result after the minimal implementation/config changes: exit code 0.

```text
Ran 114 tests in 0.275s
OK
```

## Required verification

### Phase 15AE rollout regression

Command:

```powershell
python -m unittest tests.test_phase15ae_limited_live_rollout
```

Result: exit code 0.

```text
Ran 9 tests in 0.575s
OK
```

### Sample and configuration validation

Command:

```powershell
python -m market_briefing validate-samples
```

Result: exit code 0. Every listed schema, sample, and example configuration reported `OK`, including `configs/model_routing.example.json`.

### Python compilation

Command:

```powershell
python -m py_compile market_briefing/phase14b_deployment_hardening.py tests/test_phase14b_deployment_hardening.py tests/test_llm_routing.py tests/test_fixture_loading.py
```

Result: exit code 0 with no output.

## Additional inspection

- Scoped executable/config/documentation paths contain the approved stable IDs.
- Remaining `gemini-3.5-flash` occurrences in `tests/test_llm_routing.py` are isolated test data for generic client, retry, cooldown, and failure behavior; they are not repository defaults or active route-contract assertions.
- Python LSP diagnostics could not run because `basedpyright` is not installed and installation was previously declined.
- The optional programming-skill no-excuse checker was not present at its expected installed-plugin path (`CHECKER_NOT_FOUND`). Required unit, validation, and compile gates supplied the available local evidence.

## Safety and residual concern

- No provider API was called.
- No GCP, Cloud Run, IAM, Secret Manager, Scheduler, or Telegram state was read or mutated.
- Historical GitHub Models client compatibility remains intact, but GitHub Models remains absent from active routes.
- Live provider smoke, deployment, and Telegram delivery remain intentionally unverified and require their separate explicit operator approval gates.
