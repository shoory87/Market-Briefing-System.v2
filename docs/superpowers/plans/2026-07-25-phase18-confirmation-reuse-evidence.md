# Phase 18 Confirmation Reuse Evidence Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add deterministic, no-network Route evidence that a consumed Dashboard L2 confirmation token returns HTTP 409 without a second operation execution, then bind that evidence to the Phase 18 closeout gate.

**Architecture:** The deployed Dashboard keeps the existing authenticated UI pause/resume evidence. A new local probe exercises the real FastAPI Dashboard route, confirmation store, coordinator, and audit sequence with test-local fakes only. Its safe JSON report becomes an additional immutable artifact in the Phase 18 production-smoke report; existing UI confirmation capture remains proof of the deployed L2 surface.

**Tech Stack:** Python 3.14, FastAPI TestClient, Pydantic, unittest, existing JSON artifact helpers.

## Global Constraints

- Do not make Cloud, Telegram, provider, or Secret calls from the probe.
- Do not change Dashboard runtime enablement, IAP, IAM, or Cloud Run Job settings.
- Keep `morning_briefing` as the sole L2 evidence target.
- Do not print or persist tokens, CSRF values, raw payloads, or Secret values.
- Keep `run-scheduled` and all existing adapter behavior unchanged.
- Do not commit, push, or create a PR.

---

### Task 1: Route Reuse Probe

**Files:**
- Create: `market_briefing/dashboard_confirmation_reuse_probe.py`
- Test: `tests/test_dashboard_confirmation_reuse_probe.py`

**Interfaces:**
- Produces `create_confirmation_reuse_contract_report(output_path: Path) -> dict[str, object]`.
- Output schema is `dashboard_confirmation_reuse_contract.v1` with first confirmation `303`, replay `409`, and executor call count `1`.

- [ ] **Step 1: Write the failing test**

```python
def test_probe_reports_one_execution_and_replay_409(self) -> None:
    output = self.root / "confirmation-reuse.json"
    report = create_confirmation_reuse_contract_report(output)
    self.assertEqual(report["first_confirmation_status"], 303)
    self.assertEqual(report["reused_confirmation_status"], 409)
    self.assertEqual(report["executor_call_count"], 1)
```

- [ ] **Step 2: Run the focused test and verify RED**

Run: `python -m unittest tests.test_dashboard_confirmation_reuse_probe`

Expected: import failure because the probe module does not exist.

- [ ] **Step 3: Add the minimal probe**

```python
report = {
    "schema_version": "dashboard_confirmation_reuse_contract.v1",
    "status": "PASS",
    "first_confirmation_status": 303,
    "reused_confirmation_status": 409,
    "executor_call_count": 1,
    "cloud_api_call_count": 0,
    "telegram_api_call_count": 0,
    "secret_output": False,
    "raw_payload_persisted": False,
}
```

The implementation must obtain the CSRF and transient confirmation token only in memory, submit the same confirmation twice to the real Route with a TestClient, and persist only the safe report.

- [ ] **Step 4: Run the focused test and verify GREEN**

Run: `python -m unittest tests.test_dashboard_confirmation_reuse_probe`

Expected: PASS with no Cloud, Telegram, provider, or Secret calls.

### Task 2: Bind Probe Evidence To Phase 18 Smoke Validation

**Files:**
- Modify: `market_briefing/dashboard_operations_closeout_models.py`
- Modify: `market_briefing/dashboard_operations_evidence.py`
- Modify: `market_briefing/dashboard_operations_smoke_validation.py`
- Modify: `market_briefing/cli_parser_phase18.py`
- Test: `tests/test_dashboard_operations_evidence.py`

**Interfaces:**
- `ProductionSmokeEvidence` moves to `dashboard_operations_production_smoke_report.v3`.
- It includes `duplicate_confirmation_contract: ArtifactReference`.
- `validate_production_smoke()` accepts duplicate confirmation only when the UI capture, HTTP status `409`, artifact hash, and parsed contract report all pass.

- [ ] **Step 1: Write the failing evidence test**

```python
def test_smoke_validation_rejects_missing_or_invalid_reuse_contract(self) -> None:
    report = create_production_smoke_report(request_without_valid_contract)
    validation = validate_production_smoke(report)
    self.assertIn("duplicate_confirmation_not_rejected", validation.issues)
```

- [ ] **Step 2: Run the focused test and verify RED**

Run: `python -m unittest tests.test_dashboard_operations_evidence`

Expected: failure because v2 evidence has no contract artifact requirement.

- [ ] **Step 3: Add the minimal v3 artifact binding**

```python
duplicate_confirmation_pass = (
    artifacts_valid
    and evidence.duplicate_confirmation_status_code == 409
    and evidence.duplicate_confirmation_capture.surface == "confirmation_reuse_error"
    and _duplicate_confirmation_contract_passes(
        evidence.duplicate_confirmation_contract
    )
)
```

The parser must require `--duplicate-confirmation-contract` when generating new v3 smoke evidence. Existing v2 reports remain readable only as historical evidence and cannot close the current gate.

- [ ] **Step 4: Run focused evidence tests and verify GREEN**

Run: `python -m unittest tests.test_dashboard_operations_evidence tests.test_dashboard_operations_closeout`

Expected: PASS.

### Task 3: Generate Current Evidence And Close Phase 18

**Files:**
- Create: `outputs/phase18_dashboard_operations_closeout/2026-07-25/confirmation_reuse_contract_report.json`
- Create: `outputs/phase18_dashboard_operations_closeout/2026-07-25/dashboard_operations_production_smoke_report.json`
- Modify: `docs/PHASE18_DASHBOARD_OPERATIONS.md`
- Modify: `docs/PROJECT_HANDOFF.md`
- Modify: `docs/FINAL_COMPLETION_CHECKLIST.md`

**Interfaces:**
- Uses current deployed L2 pause/resume audit events, current runtime before/after snapshots, the existing duplicate-send manifest, authenticated PC/mobile QA, and the generated local contract report.
- Produces Phase 18 closeout `PASS` only if every evidence validator passes.

- [ ] **Step 1: Generate the no-network contract report**

Run: `python -m market_briefing phase18-dashboard-confirmation-reuse-contract --output outputs/phase18_dashboard_operations_closeout/2026-07-25/confirmation_reuse_contract_report.json`

- [ ] **Step 2: Generate v3 production smoke and closeout reports**

Run the existing Phase 18 smoke and closeout CLIs with exact local artifact paths. Do not call Cloud or Telegram from the report generators.

- [ ] **Step 3: Verify the report and update handoff**

Run: `python -m unittest`, `python -m market_briefing validate-samples`, and `python -m market_briefing eval-report`.

Expected: Phase 18 report `PASS`, no Telegram API call, no Secret output, and scheduler/runtime restored.

## Review Checklist

- The probe does not import runtime credentials or use HTTP clients beyond FastAPI TestClient.
- The replay assertion invokes the actual `/operations/confirm` Route twice with the same in-memory token.
- The first confirmation returns `303`, replay returns `409`, and executor count remains `1`.
- Current closeout accepts only v3 smoke evidence with a valid probe artifact.
- Phase 19 is not widened or re-armed by this work.
