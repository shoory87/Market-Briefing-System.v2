from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from market_briefing.dashboard_telegram_recovery_routes import (
    DashboardTelegramRecoveryRouteContext,
    register_dashboard_telegram_recovery_routes,
)
from tests.dashboard_telegram_recovery_route_support import (
    CSRF,
    NOW,
    FakeCoordinator,
    FakeIdentityVerifier,
    FakePreviewAuthority,
    FakeReconciliation,
    FakeReconciliationPreview,
    FakeStatusReader,
)

status_reader = FakeStatusReader()
preview_authority = FakePreviewAuthority()
coordinator = FakeCoordinator()
reconciliation_preview = FakeReconciliationPreview()
reconciliation = FakeReconciliation()
identity_verifier = FakeIdentityVerifier()

app = FastAPI()
register_dashboard_telegram_recovery_routes(
    app,
    DashboardTelegramRecoveryRouteContext(
        enabled=True,
        iap_audience="manual-http-audience",
        identity_verifier=identity_verifier,
        status_reader=status_reader,
        preview_authority=preview_authority,
        coordinator=coordinator,
        reconciliation_preview=reconciliation_preview,
        reconciliation=reconciliation,
        clock=lambda: NOW,
        csrf_token=CSRF,
        secure_cookies=False,
    ),
)


@app.get("/__test__/counts")
def service_call_counts() -> JSONResponse:
    return JSONResponse(
        {
            "iap_calls": len(identity_verifier.calls),
            "status_list_calls": status_reader.list_calls,
            "status_exact_reads": len(status_reader.read_calls),
            "preview_calls": len(preview_authority.calls),
            "confirm_calls": len(coordinator.requests),
            "telegram_calls": coordinator.telegram_calls,
            "reconciliation_preview_calls": len(reconciliation_preview.requests),
            "reconciliation_confirm_calls": len(reconciliation.requests),
        }
    )
