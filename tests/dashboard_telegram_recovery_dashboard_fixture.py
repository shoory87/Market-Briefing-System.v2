from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Literal

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.templating import Jinja2Templates

from market_briefing.dashboard_app import create_dashboard_app
from market_briefing.dashboard_repository import DashboardSnapshot
from market_briefing.dashboard_telegram_recovery_routes import (
    DashboardTelegramRecoveryRouteContext,
    register_dashboard_telegram_recovery_routes,
)
from market_briefing.dashboard_telegram_recovery_ui_routes import (
    DashboardTelegramRecoveryUiContext,
    register_dashboard_telegram_recovery_ui_routes,
)
from market_briefing.telegram_recovery_reconciliation_candidate import (
    ReconciliationCandidateStatus,
)
from tests.dashboard_telegram_recovery_candidate_support import (
    FakeReconciliationCandidate,
)
from tests.task17b_audit_repair_dashboard_fixture import (
    AuditRepairDashboardFixture,
    AuditRepairFixtureMode,
)
from tests.telegram_recovery_dashboard_fixture_support import (
    FIXTURE_CSRF,
    FIXTURE_NOW,
    FixtureCoordinator,
    FixtureIdentityVerifier,
    FixtureRecoveryBackend,
)
from tests.telegram_recovery_dashboard_status_fixtures import AUDIT_REPAIR_CASE
from tests.telegram_recovery_reconciliation_fixture import (
    FixtureReconciliationControls,
)


class _EmptyDashboardReader:
    def load_date(self, date_kst: date) -> DashboardSnapshot:
        return DashboardSnapshot(date_kst, (), ())


def _build_fixture_app(
    *, controls_enabled: bool
) -> tuple[FastAPI, FixtureRecoveryBackend]:
    backend = FixtureRecoveryBackend()
    fixture_app = create_dashboard_app(_EmptyDashboardReader())
    templates = Jinja2Templates(
        directory=Path(__file__).resolve().parents[1]
        / "market_briefing"
        / "dashboard_templates"
    )
    candidate = FakeReconciliationCandidate()
    reconciliation = FixtureReconciliationControls(backend)
    audit_repair = AuditRepairDashboardFixture(
        lambda: backend.mark_audit_verified(AUDIT_REPAIR_CASE)
    )
    routes = DashboardTelegramRecoveryRouteContext(
        enabled=True,
        iap_audience="fixture-audience",
        identity_verifier=FixtureIdentityVerifier(backend.ledger),
        status_reader=backend,
        preview_authority=backend,
        coordinator=FixtureCoordinator(backend),
        reconciliation_candidate=candidate,
        reconciliation_preview=reconciliation,
        reconciliation=reconciliation,
        audit_repair_candidates=audit_repair,
        audit_repair=audit_repair,
        clock=lambda: FIXTURE_NOW,
        csrf_token=FIXTURE_CSRF,
        secure_cookies=False,
    )
    register_dashboard_telegram_recovery_ui_routes(
        fixture_app,
        DashboardTelegramRecoveryUiContext(
            templates,
            routes,
            controls_enabled=controls_enabled,
        ),
    )
    register_dashboard_telegram_recovery_routes(fixture_app, routes)

    @fixture_app.post("/__fixture__/reset")
    def reset_fixture() -> JSONResponse:
        backend.reset()
        candidate.reset()
        reconciliation.reset()
        audit_repair.reset()
        return JSONResponse({"status": "reset"})

    @fixture_app.post("/__fixture__/candidate/{status}")
    def candidate_status(status: ReconciliationCandidateStatus) -> JSONResponse:
        candidate.status = status
        return JSONResponse({"status": status.value})

    @fixture_app.post("/__fixture__/drift/{stage}")
    def reconciliation_drift(
        stage: Literal["preview", "confirm"],
    ) -> JSONResponse:
        reconciliation.arm_drift(stage)
        return JSONResponse({"stage": stage})

    @fixture_app.post("/__fixture__/audit-repair/{mode}")
    def audit_repair_mode(mode: AuditRepairFixtureMode) -> JSONResponse:
        audit_repair.reset()
        audit_repair.set_mode(mode)
        return JSONResponse({"mode": mode.value})

    @fixture_app.post("/__fixture__/stale-next")
    def stale_next() -> JSONResponse:
        backend.stale_next = True
        return JSONResponse({"status": "armed"})

    @fixture_app.post("/__fixture__/outage/{enabled}")
    def set_outage(enabled: bool) -> JSONResponse:
        backend.outage = enabled
        return JSONResponse({"outage": enabled})

    @fixture_app.get("/__fixture__/ledger")
    def fixture_ledger() -> JSONResponse:
        return JSONResponse(
            {
                **backend.ledger.snapshot(),
                **reconciliation.snapshot(len(candidate.calls)),
                **audit_repair.snapshot(),
            }
        )

    _ = (
        reset_fixture,
        candidate_status,
        reconciliation_drift,
        audit_repair_mode,
        stale_next,
        set_outage,
        fixture_ledger,
    )
    return fixture_app, backend


app, backend = _build_fixture_app(controls_enabled=True)
prefeature_app, prefeature_backend = _build_fixture_app(controls_enabled=False)
