# Dashboard Operations Controls Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> `superpowers:executing-plans` to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** 인증된 관리자가 9종 브리핑의 운영 상태를 조회하고, 핵심 3종
Telegram 운영을 포함한 승인된 조작을 영향 요약과 2단계 확인으로 안전하게
실행한다.

**Architecture:** 기존 FastAPI/Jinja Dashboard에 서버 정의 operation
catalog, 읽기 전용 GCP inventory, 한 번 사용 가능한 confirmation store,
create-only 감사 로그, 최소 권한 GCP executor를 추가한다. 브라우저는
operation ID와 target만 제출하며 env, args, model, budget을 조립하지 않는다.

**Tech Stack:** Python 3.14, FastAPI, Pydantic v2, Jinja, Google ADC,
Cloud Run Jobs v2 REST, Cloud Scheduler REST, GCS create-only audit, unittest,
Playwright/Chrome.

## Global Constraints

- 핵심 3종만 Telegram live를 허용한다.
- 나머지 6종은 항상 `TELEGRAM_MODE=dry_run`이다.
- IAM, Secret, service account, 결제, 삭제 기능을 Dashboard에 넣지 않는다.
- L2/L3 작업은 영향 요약과 actor-bound single-use confirmation을 요구한다.
- Secret 값, credential path, raw GCP request/response를 기록하지 않는다.
- PC와 모바일은 같은 기능을 제공한다.
- 실제 GCP 권한 적용과 production action enablement는 별도 사용자 승인이다.
- 현재 폴더는 Git 저장소가 아니므로 commit 단계는 수행하지 않는다.

---

### Task 1: Operation Domain And Safety Catalog

**Files:**
- Create: `market_briefing/dashboard_operations.py`
- Create: `tests/test_dashboard_operations.py`
- Modify: `docs/FINAL_COMPLETION_CHECKLIST.md`

**Interfaces:**
- Produces: `DashboardOperationRequest`, `DashboardOperationPlan`,
  `DashboardOperationKind`, `OperationRisk`, `build_operation_plan()`
- Consumes: 9종 `BRIEFING_TYPES`

- [x] **Step 1: Write failing allowlist and core-3 tests**

```python
def test_live_operation_rejects_non_core_briefing() -> None:
    with self.assertRaises(DashboardOperationError):
        build_operation_plan(
            DashboardOperationRequest(
                kind=DashboardOperationKind.RUN_LIVE_DUE,
                briefing_type="morning_briefing",
            )
        )

def test_safe_profile_covers_all_nine_briefings() -> None:
    plan = build_operation_plan(
        DashboardOperationRequest(
            kind=DashboardOperationKind.APPLY_SAFE_PROFILE,
        )
    )
    self.assertEqual(len(plan.targets), 9)
    self.assertTrue(all(item.telegram_mode == "dry_run" for item in plan.targets))
```

- [x] **Step 2: Confirm RED**

Run:

```powershell
python -m unittest tests.test_dashboard_operations
```

Expected: import failure because `dashboard_operations.py` does not exist.

- [x] **Step 3: Implement typed operation catalog**

```python
CORE_LIVE_BRIEFINGS: Final = frozenset(
    {
        "morning_intraday_briefing",
        "afternoon_briefing",
        "closing_briefing",
    }
)

class DashboardOperationKind(StrEnum):
    RUN_SAMPLE = "run_sample"
    RUN_PROVIDER = "run_provider"
    RETRY_FAILED = "retry_failed"
    PAUSE_SCHEDULER = "pause_scheduler"
    RESUME_SCHEDULER = "resume_scheduler"
    APPLY_SAFE_PROFILE = "apply_safe_profile"
    APPLY_CORE3_LIVE_PROFILE = "apply_core3_live_profile"
    RUN_LIVE_DUE = "run_live_due"

class OperationRisk(StrEnum):
    L1 = "l1"
    L2 = "l2"
    L3 = "l3"
```

`build_operation_plan()`은 각 kind를 exhaustive `match`로 분기하고 고정된
budget, retry, Telegram mode만 반환한다. 임의 숫자나 model string 필드는
요청 모델에 두지 않는다.

- [x] **Step 4: Run focused tests**

```powershell
python -m unittest tests.test_dashboard_operations
```

Expected: PASS.

### Task 2: Read-only Runtime Inventory

**Files:**
- Create: `market_briefing/dashboard_runtime_inventory.py`
- Create: `market_briefing/dashboard_gcp_inventory.py`
- Create: `tests/test_dashboard_runtime_inventory.py`
- Create: `tests/test_dashboard_gcp_inventory.py`

**Interfaces:**
- Produces: `BriefingRuntimeState`, `DashboardRuntimeSnapshot`,
  `DashboardRuntimeInventory`
- Consumes: Cloud Run Job and Scheduler safe metadata

- [x] **Step 1: Write failing parse tests**

```python
def test_inventory_marks_non_core_live_as_unsafe() -> None:
    state = parse_runtime_state(
        briefing_type="morning_briefing",
        job_payload=_job_payload(telegram_mode="live"),
        scheduler_payload=_scheduler_payload(state="ENABLED"),
    )
    self.assertTrue(state.safety_violation)

def test_inventory_does_not_keep_secret_values() -> None:
    state = parse_runtime_state(
        briefing_type="closing_briefing",
        job_payload=_job_payload_with_secret_refs(),
        scheduler_payload=_scheduler_payload(state="ENABLED"),
    )
    self.assertNotIn("secretKeyRef", state.model_dump_json())
```

- [x] **Step 2: Confirm RED**

```powershell
python -m unittest tests.test_dashboard_runtime_inventory
```

- [x] **Step 3: Implement typed safe metadata parser**

`BriefingRuntimeState`에는 다음 필드만 둔다.

```python
briefing_type: str
job_name: str
scheduler_name: str
llm_mode: Literal["sample", "live", "unknown"]
llm_run_call_budget: int | None
llm_max_retries: int | None
telegram_mode: Literal["dry_run", "live", "unknown"]
scheduler_state: Literal["enabled", "paused", "unknown"]
next_run_time: datetime | None
safety_violation: bool
```

- [x] **Step 4: Implement ADC boundary with injected session**

`DashboardRuntimeInventory.load()`은 Cloud Run Jobs v2와 Cloud Scheduler의
필요 필드만 요청하고 raw payload를 반환하지 않는다. HTTP status, JSON parse,
missing resource는 typed error category로 변환한다.

- [x] **Step 5: Run focused tests**

```powershell
python -m unittest tests.test_dashboard_runtime_inventory tests.test_dashboard_gcp_inventory
```

Expected: PASS with no network calls.

### Task 3: General Audit Events And Confirmation Store

**Files:**
- Create: `market_briefing/dashboard_confirmation.py`
- Create: `market_briefing/dashboard_operation_audit.py`
- Create: `tests/test_dashboard_confirmation.py`
- Create: `tests/test_dashboard_operation_audit.py`
- Modify: `market_briefing/dashboard_gcs_audit.py`

**Interfaces:**
- Produces: `ConfirmationStore.issue()`, `ConfirmationStore.consume()`,
  `DashboardOperationAuditEvent`
- Consumes: actor ID, operation plan digest, current-state fingerprint

- [x] **Step 1: Write failing expiry, single-use and actor-binding tests**

```python
def test_confirmation_is_single_use() -> None:
    token = store.issue(intent, now=NOW)
    self.assertEqual(store.consume(token, actor_id=ACTOR, now=NOW), intent)
    with self.assertRaises(ConfirmationError):
        store.consume(token, actor_id=ACTOR, now=NOW)

def test_confirmation_rejects_other_actor() -> None:
    token = store.issue(intent, now=NOW)
    with self.assertRaises(ConfirmationError):
        store.consume(token, actor_id="other", now=NOW)
```

- [x] **Step 2: Confirm RED**

```powershell
python -m unittest tests.test_dashboard_confirmation
```

- [x] **Step 3: Implement memory-only token digest store**

토큰 원문은 브라우저에 한 번 반환하고 서버에는 SHA-256 digest만 저장한다.
TTL은 120초, consume은 lock 안에서 삭제 후 반환한다. process restart 시
모든 intent가 폐기된다.

- [x] **Step 4: Generalize create-only audit**

감사 이벤트 상태는 다음으로 제한한다.

```text
requested
confirmed
accepted
failed
recovery_started
recovered
```

저장 key:

```text
dashboard_audit/<date>/<request_id>/<sequence>-<status>.json
```

GCS write는 계속 `if_generation_match=0`을 사용한다.

- [x] **Step 5: Run focused tests**

```powershell
python -m unittest tests.test_dashboard_confirmation tests.test_dashboard_operation_audit tests.test_dashboard_gcs_audit
```

Expected: PASS.

### Task 4: GCP Operation Executor And Safe Recovery

**Files:**
- Create: `market_briefing/dashboard_operation_executor.py`
- Create: `market_briefing/dashboard_gcp_executor.py`
- Create: `tests/test_dashboard_operation_executor.py`
- Create: `tests/test_dashboard_gcp_executor.py`

**Interfaces:**
- Produces: `DashboardOperationCoordinator.preview()`,
  `DashboardOperationCoordinator.execute()`
- Consumes: operation plan, inventory fingerprint, audit store, GCP executor

- [x] **Step 1: Write failing stale-state and audit-first tests**

```python
def test_execute_rejects_changed_runtime_fingerprint() -> None:
    preview = coordinator.preview(request, actor_id=ACTOR)
    inventory.replace(snapshot_with_changed_job_mode())
    with self.assertRaises(DashboardOperationConflict):
        coordinator.execute(preview.token, actor_id=ACTOR)
    self.assertEqual(executor.calls, [])

def test_audit_failure_blocks_gcp_call() -> None:
    audit.fail_on("confirmed")
    preview = coordinator.preview(request, actor_id=ACTOR)
    with self.assertRaises(DashboardOperationAuditError):
        coordinator.execute(preview.token, actor_id=ACTOR)
    self.assertEqual(executor.calls, [])
```

- [x] **Step 2: Confirm RED**

```powershell
python -m unittest tests.test_dashboard_operation_executor
```

- [x] **Step 3: Implement execution-only operations**

Cloud Run `:run` overrides are built only from `DashboardOperationPlan`.
L1 sample/provider와 L3 due-live 실행은 Job 기본 설정을 변경하지 않는다.
L3는 core-3 allowlist, quality/source/durable eligibility를 coordinator에서
재확인한다.

- [x] **Step 4: Implement Scheduler/profile operations**

Scheduler pause/resume와 Job profile update는 exact resource name을 사용한다.
부분 실패 시 9종 safe profile 복구를 시도하고 `recovery_started`와
`recovered`를 기록한다. 복구 실패는 success로 보고하지 않는다.

- [x] **Step 5: Run focused tests**

```powershell
python -m unittest tests.test_dashboard_operation_executor tests.test_dashboard_gcp_executor
```

Expected: PASS, network calls 0 with injected fake session.

### Task 5: Routes And Two-step UI

**Files:**
- Create: `market_briefing/dashboard_operation_routes.py`
- Create: `market_briefing/dashboard_templates/operations.html`
- Create: `market_briefing/dashboard_templates/operation_confirm.html`
- Create: `tests/test_dashboard_operation_routes.py`
- Modify: `market_briefing/dashboard_app.py`
- Modify: `market_briefing/dashboard_templates/base.html`
- Modify: `market_briefing/dashboard_static/dashboard.css`
- Modify: `DESIGN.md`

**Interfaces:**
- Produces: `/operations`, `/operations/preview`, `/operations/confirm`
- Consumes: inventory, coordinator, IAP verifier, CSRF token

- [x] **Step 1: Write failing route security tests**

```python
def test_non_core_live_preview_is_rejected() -> None:
    response = client.post(
        "/operations/preview",
        data=valid_form(
            operation_kind="run_live_due",
            briefing_type="morning_briefing",
        ),
    )
    self.assertEqual(response.status_code, 422)
    self.assertEqual(executor.calls, [])

def test_l3_requires_second_confirmation() -> None:
    preview = client.post("/operations/preview", data=core_live_form())
    self.assertEqual(preview.status_code, 200)
    self.assertEqual(executor.calls, [])
```

- [x] **Step 2: Confirm RED**

```powershell
python -m unittest tests.test_dashboard_operation_routes
```

- [x] **Step 3: Implement routes**

`/operations`는 9종 상태와 허용 조작을 표시한다. preview는 영향 요약만
생성한다. confirm만 operation을 실행한다. cloud mode에서는 signed IAP
identity가 없으면 403이다.

- [x] **Step 4: Implement responsive templates**

Desktop은 inventory table과 action panel, mobile은 9종 status list와 한 열
confirmation flow를 사용한다. 모든 input은 label을 갖고 44px 이상이며
disabled/loading/error 상태가 layout을 흔들지 않는다.

- [x] **Step 5: Consolidate CSS tokens**

기존 raw foreground 색을 `--text-on-accent` token으로 옮기고 새 spacing,
color, radius를 임의 추가하지 않는다. 재사용된 confirmation pattern은
`DESIGN.md` Components에 기록한다.

- [x] **Step 6: Run route and app regression**

```powershell
python -m unittest tests.test_dashboard_operation_routes tests.test_dashboard_app_actions tests.test_dashboard_app
```

Expected: PASS.

### Task 6: Deployment Gate And Browser QA

**Files:**
- Create: `market_briefing/dashboard_operations_deployment_plan.py`
- Create: `tests/test_dashboard_operations_deployment_plan.py`
- Create: `docs/PHASE18_DASHBOARD_OPERATIONS.md`
- Modify: `docs/PROJECT_HANDOFF.md`
- Modify: `docs/ROADMAP.md`
- Modify: `docs/PLANS.md`
- Modify: `docs/FINAL_COMPLETION_CHECKLIST.md`

**Interfaces:**
- Produces: separate read-only precheck, Cloud Build, IAM enablement, image-only
  deploy and strict verify scripts

- [x] **Step 1: Write failing deployment-boundary tests**

```python
def test_plan_separates_build_from_iam_and_action_enablement() -> None:
    report = generate_dashboard_operations_deployment_plan(request)
    self.assertFalse(report["gcp_mutation_performed"])
    self.assertFalse(report["telegram_api_call_performed"])
    self.assertIn("ConfirmBuild", read(report.build_script))
    self.assertIn("ConfirmIam", read(report.iam_script))
    self.assertNotIn("secrets versions access", read(report.verify_script))
```

- [x] **Step 2: Implement approval-separated scripts**

로컬 계획 생성은 GCP를 변경하지 않는다. action IAM과 enablement는 별도
스크립트로 분리한다. verifier는 9종 target scope, core-3 live boundary,
audit create-only permission, Dashboard max instance 1만 안전한 boolean으로
기록한다.

- [x] **Step 3: Run complete local regression**

```powershell
python -m unittest
python -m market_briefing validate-samples
python -m market_briefing eval-report
python -m market_briefing collector-secrets --env-file .env
```

Expected: all tests PASS, samples PASS, eval 70/70, collectors 21/21.

- [x] **Step 4: Run local production-equivalent browser QA**

Chrome stable로 `/`, `/actions`, `/operations`, confirmation, error, disabled
상태를 375px, 768px, 1280px에서 검증한다. horizontal overflow 0, console
error 0, keyboard focus, labels, reduced motion을 확인한다.

- [x] **Step 5: Stop at IAM approval gate**

Cloud Build는 active goal에서 승인됐지만 GCP operation IAM과 Dashboard action
enablement는 별도 사용자 승인 전 실행하지 않는다. production에서 Telegram
API를 호출하지 않는다.
