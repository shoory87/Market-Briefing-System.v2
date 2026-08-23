"""Routes for the public teaser host and private subscriber reader host."""
from __future__ import annotations

from datetime import date, datetime, timezone
import hmac
import re
from secrets import token_urlsafe
from typing import Annotated, Any, Literal, NamedTuple, Protocol

from fastapi import FastAPI, Form, Request
from fastapi.responses import RedirectResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from .subscriber_core_client import CoreClientError, PdfPayload
from .subscriber_asset_contract import (
    SubscriberAssetHandoff,
    SubscriberAssetMetadata,
    valid_subscriber_asset_handoff,
)
from .subscriber_models import InviteExchangeForm
from .subscriber_html import sanitize_reader_html

_COOKIE = "__Host-msn_subscriber_session"
_CSRF_COOKIE = "__Host-msn_subscriber_csrf"
_INVITE_CSRF_COOKIE = "__Host-msn_subscriber_invite_csrf"
_SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,255}")


class SessionCookie(NamedTuple):
    value: str
    expires_at: datetime


class LibraryFilter(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["all", "weekly", "monthly", "unread"] = "all"
    page: int = Field(default=1, ge=1, le=10000)
    query: str = Field(default="", max_length=120)


class PublicTeaser(BaseModel):
    model_config = ConfigDict(extra="forbid")
    issue_id: str
    public_version_id: str
    title: str
    summary: str
    briefing_type: Literal["weekly_strategy_report", "monthly_strategy_report"]
    date_kst: date
    cover_url: str


class LibraryPage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: tuple[PublicTeaser, ...]
    page: int
    has_next: bool


class ReaderPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    public_version_id: str
    identity: SubscriberAssetMetadata | None = None
    html: str = ""
    withdrawn: bool = False

    @property
    def title(self) -> str:
        return "" if self.identity is None else self.identity.title

    @property
    def disclosure(self) -> str:
        return "" if self.identity is None else self.identity.disclosure


class SubscriberCoreClient(Protocol):
    def exchange_invite(self, *, token: str, consent_version: str) -> SessionCookie: ...
    def load_public_teaser(self, *, issue_id: str) -> PublicTeaser: ...
    def load_public_sitemap(self) -> tuple[PublicTeaser, ...]: ...
    def load_library(self, *, session_cookie: str, filter: LibraryFilter) -> LibraryPage: ...
    def read_report(self, *, session_cookie: str, public_version_id: str) -> ReaderPayload: ...
    def read_pdf(self, *, session_cookie: str, public_version_id: str) -> PdfPayload: ...
    def load_sessions(self, *, session_cookie: str) -> tuple[dict[str, Any], ...]: ...
    def revoke_session(self, *, session_cookie: str, session_id: str) -> None: ...
    def revoke_current_session(self, *, session_cookie: str) -> None: ...
    def load_activity(self, *, session_cookie: str) -> tuple[dict[str, Any], ...]: ...


def _generic_error(status: int = 404, request: Request | None = None) -> Response:
    if request is not None:
        name = "withdrawn.html" if status == 410 else "error.html"
        return request.app.state.subscriber_templates.TemplateResponse(request, name, {}, status_code=status)
    return Response("not_found" if status == 404 else "invalid_request", status_code=status, media_type="text/plain")


def _session(request: Request) -> str | None:
    return request.cookies.get(_COOKIE)


def _render(request: Request, name: str, **context: Any) -> Response:
    return request.app.state.subscriber_templates.TemplateResponse(request, name, context)


def _core_failure(exc: Exception, request: Request) -> Response:
    if isinstance(exc, CoreClientError) and exc.status_code == 429 and exc.retry_after:
        response = _generic_error(429, request=request)
        response.headers["Retry-After"] = str(exc.retry_after)
        return response
    return _generic_error(request=request)


def install_subscriber_web_routes(app: FastAPI, services: Any) -> None:
    def valid_csrf(request: Request, supplied: str, cookie_name: str) -> bool:
        cookie = request.cookies.get(cookie_name, "")
        origin = request.headers.get("origin", "")
        expected_origin = f"{'https' if services.https_enabled else 'http'}://{services.app_host}"
        return (
            32 <= len(cookie) <= 128
            and 32 <= len(supplied) <= 128
            and hmac.compare_digest(cookie, supplied)
            and hmac.compare_digest(origin, expected_origin)
        )

    def clear_invite_csrf(response: Response) -> None:
        response.delete_cookie(_INVITE_CSRF_COOKIE, secure=True, httponly=True, samesite="strict", path="/")

    def public_teaser(request: Request, issue_id: str) -> Response:
        if not _SAFE_ID.fullmatch(issue_id): return _generic_error(request=request)
        try:
            teaser = services.core.load_public_teaser(issue_id=issue_id)
            return _render(request, "public_teaser.html", teaser=teaser, canonical_url=f"https://{services.public_host}{request.url.path}")
        except Exception: return _generic_error(request=request)

    @app.get("/")
    def home(request: Request) -> Response:
        return _render(request, "public_teaser.html", teaser=None, canonical_url=f"https://{services.public_host}/")

    @app.get("/briefings")
    def briefings(request: Request) -> Response:
        return _render(request, "public_teaser.html", teaser=None, canonical_url=f"https://{services.public_host}/briefings")

    @app.get("/briefings/weekly/{period}")
    def weekly(request: Request, period: str) -> Response: return public_teaser(request, f"weekly-{period}")

    @app.get("/briefings/monthly/{period}")
    def monthly(request: Request, period: str) -> Response: return public_teaser(request, f"monthly-{period}")

    @app.get("/auth/invite")
    def invite(request: Request) -> Response:
        # Token remains in the URL fragment and is submitted by first-party script only.
        csrf_token = token_urlsafe(32)
        response = _render(request, "auth_invite.html", csrf_token=csrf_token)
        response.set_cookie(
            _INVITE_CSRF_COOKIE,
            csrf_token,
            max_age=600,
            secure=True,
            httponly=True,
            samesite="strict",
            path="/",
        )
        return response

    @app.post("/auth/exchange")
    def exchange(
        request: Request,
        form: Annotated[InviteExchangeForm, Form()],
    ) -> Response:
        if not valid_csrf(request, form.csrf_token, _INVITE_CSRF_COOKIE):
            return _generic_error(403, request=request)
        try:
            session = services.core.exchange_invite(
                token=form.token,
                consent_version=form.consent_version,
            )
        except (OSError, RuntimeError, ValueError):
            response = _generic_error(request=request)
            clear_invite_csrf(response)
            return response
        expires = session.expires_at if session.expires_at.tzinfo else session.expires_at.replace(tzinfo=timezone.utc)
        max_age = max(0, int((expires - datetime.now(timezone.utc)).total_seconds()))
        response = RedirectResponse("/app", status_code=303)
        response.set_cookie(_COOKIE, session.value, max_age=max_age, expires=expires, secure=True, httponly=True, samesite="strict", path="/")
        clear_invite_csrf(response)
        response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.get("/app")
    def library(request: Request, kind: Literal["all", "weekly", "monthly", "unread"] = "all", page: int = 1, query: str = "") -> Response:
        try: filter = LibraryFilter(kind=kind, page=page, query=query)
        except ValueError: return _generic_error(400, request=request)
        session = _session(request)
        if not session: return _generic_error(request=request)
        try: library_page = services.core.load_library(session_cookie=session, filter=filter)
        except Exception as exc: return _core_failure(exc, request)
        return _render(request, "library.html", page_data=library_page, filter=filter)

    @app.get("/reports/{public_version_id}")
    def report(public_version_id: str, request: Request) -> Response:
        session = _session(request)
        if not session or not _SAFE_ID.fullmatch(public_version_id): return _generic_error(request=request)
        try: payload = services.core.read_report(session_cookie=session, public_version_id=public_version_id)
        except Exception as exc: return _core_failure(exc, request)
        if payload.public_version_id != public_version_id: return _generic_error(request=request)
        if payload.withdrawn: return _generic_error(410, request=request)
        if not valid_subscriber_asset_handoff(
            getattr(payload, "identity", None),
            SubscriberAssetHandoff(
                public_version_id,
                "html",
                payload.html.encode("utf-8"),
            ),
        ):
            return _generic_error(request=request)
        return _render(request, "reader.html", payload=payload, safe_html=sanitize_reader_html(payload.html))

    @app.get("/reports/{public_version_id}/pdf")
    def pdf(public_version_id: str, request: Request) -> Response:
        session = _session(request)
        if not session or not _SAFE_ID.fullmatch(public_version_id): return _generic_error(request=request)
        try: payload = services.core.read_pdf(session_cookie=session, public_version_id=public_version_id)
        except Exception as exc: return _core_failure(exc, request)
        if payload.withdrawn: return _generic_error(410, request=request)
        if not valid_subscriber_asset_handoff(
            getattr(payload, "identity", None),
            SubscriberAssetHandoff(public_version_id, "pdf", payload.payload),
        ):
            return _generic_error(request=request)
        return Response(payload.payload, media_type=payload.identity.mime_type, headers={"Content-Disposition": f'attachment; filename="{payload.identity.filename}"'})

    @app.post("/logout")
    def logout(request: Request, csrf_token: str = Form(default="", max_length=128)) -> Response:
        if not valid_csrf(request, csrf_token, _CSRF_COOKIE):
            return _generic_error(403, request=request)
        session = _session(request)
        if not session:
            return _generic_error(request=request)
        try:
            services.core.revoke_current_session(session_cookie=session)
        except (OSError, RuntimeError, ValueError) as exc:
            return _core_failure(exc, request)
        response = Response(status_code=204)
        response.delete_cookie(_COOKIE, secure=True, httponly=True, samesite="strict", path="/")
        response.delete_cookie(_CSRF_COOKIE, secure=True, httponly=True, samesite="strict", path="/")
        return response

    @app.get("/sessions")
    def sessions(request: Request) -> Response:
        session = _session(request)
        if not session: return _generic_error(request=request)
        try: items = services.core.load_sessions(session_cookie=session)
        except Exception: return _generic_error(request=request)
        csrf_token = token_urlsafe(32)
        response = _render(request, "sessions.html", items=items, csrf_token=csrf_token)
        response.set_cookie(
            _CSRF_COOKIE,
            csrf_token,
            secure=True,
            httponly=True,
            samesite="strict",
            path="/",
        )
        return response

    @app.post("/sessions/{session_id}/revoke")
    def revoke(session_id: str, request: Request, csrf_token: str = Form(default="", max_length=128)) -> Response:
        session = _session(request)
        if not session or not _SAFE_ID.fullmatch(session_id): return _generic_error(request=request)
        if not valid_csrf(request, csrf_token, _CSRF_COOKIE):
            return _generic_error(403, request=request)
        try: services.core.revoke_session(session_cookie=session, session_id=session_id)
        except Exception: return _generic_error(request=request)
        return Response(status_code=204)

    @app.get("/activity")
    def activity(request: Request) -> Response:
        session = _session(request)
        if not session: return _generic_error(request=request)
        try: items = services.core.load_activity(session_cookie=session)
        except Exception: return _generic_error(request=request)
        return _render(request, "activity.html", items=items)

    @app.get("/robots.txt")
    def robots() -> Response: return Response("User-agent: *\nAllow: /briefings\nDisallow: /app\n", media_type="text/plain")

    @app.get("/sitemap.xml")
    def sitemap() -> Response:
        try: items = services.core.load_public_sitemap()
        except Exception: items = ()
        entries = []
        for item in items:
            prefix = "weekly" if item.briefing_type == "weekly_strategy_report" else "monthly"
            period = item.issue_id.removeprefix(prefix + "-")
            entries.append(f"<url><loc>https://{services.public_host}/briefings/{prefix}/{__import__('html').escape(period, quote=True)}</loc></url>")
        return Response("<?xml version='1.0'?><urlset>{}</urlset>".format("".join(entries)), media_type="application/xml")
