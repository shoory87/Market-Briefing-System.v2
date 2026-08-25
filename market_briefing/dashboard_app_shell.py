import hashlib
from dataclasses import asdict, dataclass
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.base import RequestResponseEndpoint

from .dashboard_app_feature_routes import YouTubeAvailability

_PACKAGE_DIR = Path(__file__).resolve().parent
_DASHBOARD_ASSET_VERSION = hashlib.sha256(
    b"".join(
        (_PACKAGE_DIR / "dashboard_static" / filename).read_bytes()
        for filename in ("dashboard.css", "favicon.svg")
    )
).hexdigest()[:12]
_CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "base-uri 'none'; "
    "frame-ancestors 'none'; "
    "frame-src 'none'; "
    "form-action 'self'; "
    "img-src 'self' data:; "
    "object-src 'none'; "
    "style-src 'self'; "
    "script-src 'self'; "
    "connect-src 'self'"
)
_DASHBOARD_SECURITY_HEADERS = {
    "Content-Security-Policy": _CONTENT_SECURITY_POLICY,
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": "camera=(), geolocation=(), microphone=(), payment=(), usb=()",
    "Referrer-Policy": "no-referrer",
    "Strict-Transport-Security": "max-age=31536000",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "X-Robots-Tag": "noindex, nofollow",
}
_PUBLICATION_REPORT_CSP = (
    "default-src 'none'; "
    "base-uri 'none'; "
    "frame-ancestors 'none'; "
    "form-action 'none'; "
    "img-src data:; "
    "object-src 'none'; "
    "style-src 'unsafe-inline'"
)


@dataclass(frozen=True, slots=True)
class DashboardShellFeatures:
    operations_available: bool
    publications_available: bool
    youtube_available: YouTubeAvailability


@dataclass(frozen=True, slots=True)
class _DashboardTemplateContext:
    dashboard_asset_version: str
    operations_available: bool
    publications_available: bool
    youtube_available: YouTubeAvailability


def create_dashboard_shell(
    app: FastAPI,
    features: DashboardShellFeatures,
) -> Jinja2Templates:
    template_context = _DashboardTemplateContext(
        dashboard_asset_version=_DASHBOARD_ASSET_VERSION,
        operations_available=features.operations_available,
        publications_available=features.publications_available,
        youtube_available=features.youtube_available,
    )
    templates = Jinja2Templates(
        directory=[
            _PACKAGE_DIR / "dashboard_templates",
            _PACKAGE_DIR / "subscriber_templates",
        ],
        context_processors=[lambda request: asdict(template_context)],
    )
    app.state.dashboard_templates = templates

    async def secure_dashboard_response(
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        response = await call_next(request)
        response.headers["Cache-Control"] = (
            "public, max-age=3600"
            if request.url.path.startswith("/static/")
            else "no-store"
        )
        for name, value in _DASHBOARD_SECURITY_HEADERS.items():
            response.headers[name] = value
        if request.url.path.startswith("/publications/") and request.url.path.endswith(
            "/report"
        ):
            response.headers["Content-Security-Policy"] = _PUBLICATION_REPORT_CSP
        return response

    async def storage_error(request: Request, error: OSError) -> HTMLResponse:
        del error
        return templates.TemplateResponse(
            request=request,
            name="error.html",
            context={"active_nav": "overview"},
            status_code=503,
        )

    _ = app.middleware("http")(secure_dashboard_response)
    app.mount(
        "/static",
        StaticFiles(directory=_PACKAGE_DIR / "dashboard_static"),
        name="static",
    )
    _ = app.exception_handler(OSError)(storage_error)
    return templates
