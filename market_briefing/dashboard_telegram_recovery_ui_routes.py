from __future__ import annotations

from dataclasses import dataclass

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from .dashboard_iap import IapIdentity
from .dashboard_telegram_recovery_http import (
    RecoveryHttpError,
    authenticate_recovery_actor,
    set_recovery_csrf_cookie,
)
from .dashboard_telegram_recovery_route_support import (
    ActiveRecoveryRoutes,
    activate_recovery_routes,
    parse_case_id,
)
from .dashboard_telegram_recovery_services import (
    DashboardRecoveryStatusReader,
    DashboardTelegramRecoveryRouteContext,
)
from .dashboard_telegram_recovery_views import build_recovery_case_view
from .telegram_recovery_store import (
    RecoveryStoreNotFoundError,
    RecoveryStoreUnavailableError,
)

RECOVERY_UI_PREFIX = "/operations/telegram-recovery-console"


@dataclass(frozen=True, slots=True)
class DashboardTelegramRecoveryUiContext:
    templates: Jinja2Templates
    routes: DashboardTelegramRecoveryRouteContext
    controls_enabled: bool = True


def register_dashboard_telegram_recovery_ui_routes(
    app: FastAPI,
    context: DashboardTelegramRecoveryUiContext,
) -> None:
    """Register the authenticated, server-rendered recovery workbench."""
    active = activate_recovery_routes(context.routes)

    @app.get(RECOVERY_UI_PREFIX, response_class=HTMLResponse)
    def recovery_list(request: Request) -> HTMLResponse:
        try:
            _, reader = _authorize_ui(request, context.routes, active)
            cases = tuple(
                build_recovery_case_view(
                    status,
                    controls_enabled=context.controls_enabled,
                )
                for status in reader.list_statuses()
            )
            response = context.templates.TemplateResponse(
                request=request,
                name="telegram_recovery_list.html",
                context={
                    "active_nav": "telegram-recovery",
                    "recovery_available": True,
                    "cases": cases,
                    "controls_enabled": context.controls_enabled,
                    "outage": False,
                },
            )
            set_recovery_csrf_cookie(response, context.routes)
            return response
        except RecoveryHttpError as error:
            return _error_page(request, context, error.status_code)
        except (OSError, RecoveryStoreUnavailableError):
            return _error_page(request, context, 503)

    @app.get(RECOVERY_UI_PREFIX + "/{case_id}", response_class=HTMLResponse)
    def recovery_detail(request: Request, case_id: str) -> HTMLResponse:
        try:
            _, reader = _authorize_ui(request, context.routes, active)
            status = reader.read_status(parse_case_id(case_id))
            if status is None:
                return _error_page(request, context, 404)
            response = context.templates.TemplateResponse(
                request=request,
                name="telegram_recovery_detail.html",
                context={
                    "active_nav": "telegram-recovery",
                    "recovery_available": True,
                    "case": build_recovery_case_view(
                        status,
                        controls_enabled=context.controls_enabled,
                    ),
                    "controls_enabled": context.controls_enabled,
                    "csrf_token": context.routes.csrf_token or "",
                    "api_prefix": "/operations/telegram-recovery",
                },
            )
            set_recovery_csrf_cookie(response, context.routes)
            return response
        except RecoveryHttpError as error:
            return _error_page(request, context, error.status_code)
        except RecoveryStoreNotFoundError:
            return _error_page(request, context, 404)
        except (OSError, RecoveryStoreUnavailableError):
            return _error_page(request, context, 503)

    _ = recovery_list, recovery_detail


def _authorize_ui(
    request: Request,
    routes: DashboardTelegramRecoveryRouteContext,
    active: ActiveRecoveryRoutes | None,
) -> tuple[IapIdentity, DashboardRecoveryStatusReader]:
    if active is None:
        raise RecoveryHttpError(503, "recovery_unavailable")
    if request.url.query:
        raise RecoveryHttpError(400, "ambiguous_request")
    actor = authenticate_recovery_actor(request, routes)
    return actor, active.reader


def _error_page(
    request: Request,
    context: DashboardTelegramRecoveryUiContext,
    status_code: int,
) -> HTMLResponse:
    return context.templates.TemplateResponse(
        request=request,
        name="telegram_recovery_unavailable.html",
        context={
            "active_nav": "telegram-recovery",
            "recovery_available": True,
            "status_code": status_code,
        },
        status_code=status_code,
    )
