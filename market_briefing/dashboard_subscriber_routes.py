"""IAP-protected, opt-in Dashboard controls for Subscriber Core."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import hmac
from secrets import token_urlsafe
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from .dashboard_iap import DashboardIapError, IapIdentity, IapIdentityVerifier
from .dashboard_subscriber_client import DashboardSubscriberClient, OneTimeInvite, PublishPreview


_MAX_LABEL_LENGTH = 200
_MAX_ID_LENGTH = 256
_MAX_REASON_LENGTH = 64
_HASH_LENGTH = 64


@dataclass(frozen=True, slots=True)
class DashboardSubscriberRouteContext:
    client: DashboardSubscriberClient
    identity_verifier: IapIdentityVerifier
    iap_audience: str
    now: Callable[[], datetime] = lambda: datetime.now(UTC)


def register_dashboard_subscriber_routes(
    app: FastAPI, context: DashboardSubscriberRouteContext
) -> None:
    def actor(request: Request) -> IapIdentity:
        assertion = request.headers.get("X-Goog-IAP-JWT-Assertion", "")
        if not assertion:
            raise HTTPException(status_code=401, detail="unauthorized")
        try:
            identity = context.identity_verifier.verify(assertion, context.iap_audience)
        except DashboardIapError as exc:
            raise HTTPException(status_code=403, detail="forbidden") from exc
        asserted_email = request.headers.get("X-Goog-Authenticated-User-Email")
        expected = f"accounts.google.com:{identity.email}"
        if asserted_email is not None and not hmac.compare_digest(asserted_email, expected):
            raise HTTPException(status_code=403, detail="forbidden")
        return identity

    def validate_csrf(request: Request, supplied: object) -> None:
        cookie = request.cookies.get("msn_subscriber_csrf", "")
        if not cookie or not isinstance(supplied, str) or not hmac.compare_digest(cookie, supplied):
            raise HTTPException(status_code=403, detail="invalid_request")

    def page(request: Request, name: str, **values: object) -> HTMLResponse:
        csrf_token = token_urlsafe(32)
        response = request.app.state.dashboard_templates.TemplateResponse(
            request=request,
            name=name,
            context={"active_nav": "subscribers", "csrf_token": csrf_token, **values},
        )
        response.set_cookie(
            "msn_subscriber_csrf", csrf_token, httponly=True,
            secure=request.url.scheme == "https", samesite="strict",
        )
        return response

    @app.get("/subscribers", response_class=HTMLResponse)
    def subscribers(request: Request) -> HTMLResponse:
        actor(request)
        return page(request, "admin_subscribers.html", invite=None, message=None)

    @app.post("/subscribers/invites", response_class=HTMLResponse)
    async def create_invite(request: Request) -> HTMLResponse:
        verified_actor = actor(request)
        form = await request.form()
        validate_csrf(request, form.get("csrf_token"))
        label = str(form.get("label", "")).strip()
        expires_text = str(form.get("expires_at", ""))
        try:
            expires_at = datetime.fromisoformat(expires_text)
        except ValueError:
            raise HTTPException(status_code=400, detail="invalid_request") from None
        # HTML datetime-local intentionally has no UTC offset. Dashboard is a KST
        # operations surface, so preserve the administrator's local wall time.
        if expires_at.tzinfo is None or expires_at.utcoffset() is None:
            expires_at = expires_at.replace(tzinfo=ZoneInfo("Asia/Seoul"))
        now = context.now()
        if not (label and len(label) <= _MAX_LABEL_LENGTH and now < expires_at <= now + timedelta(hours=24)):
            raise HTTPException(status_code=400, detail="invalid_request")
        try:
            invite = context.client.create_subscriber_invite(label=label, expires_at=expires_at, actor=verified_actor)
        except Exception:
            raise HTTPException(status_code=503, detail="subscriber_service_unavailable") from None
        return page(request, "admin_subscribers.html", invite=invite, message="invite_created")

    @app.get("/releases", response_class=HTMLResponse)
    def releases(request: Request, approval_id: str | None = None) -> HTMLResponse:
        verified_actor = actor(request)
        preview: PublishPreview | None = None
        if approval_id is not None:
            if not _safe_value(approval_id, _MAX_ID_LENGTH):
                raise HTTPException(status_code=400, detail="invalid_request")
            try:
                preview = context.client.get_publish_preview(
                    approval_id=approval_id, actor=verified_actor
                )
            except Exception:
                raise HTTPException(status_code=503, detail="subscriber_service_unavailable") from None
        return page(request, "admin_release.html", release=None, preview=preview, message=None)

    @app.post("/releases/publish", response_class=HTMLResponse)
    async def publish(request: Request) -> HTMLResponse:
        verified_actor = actor(request)
        form = await request.form()
        validate_csrf(request, form.get("csrf_token"))
        approval_id = str(form.get("approval_id", "")).strip()
        confirmed_hash = str(form.get("confirm_hash", "")).strip()
        idempotency_key = str(form.get("idempotency_key", "")).strip()
        if not (_safe_value(approval_id, _MAX_ID_LENGTH) and _sha256(confirmed_hash) and _safe_value(idempotency_key, _MAX_ID_LENGTH) and form.get("confirm_publish") == "yes"):
            raise HTTPException(status_code=400, detail="invalid_request")
        try:
            preview = context.client.get_publish_preview(
                approval_id=approval_id, actor=verified_actor
            )
            if not hmac.compare_digest(preview.content_hash, confirmed_hash):
                raise ValueError("checksum_confirmation_mismatch")
            release = context.client.publish_release(approval_id=approval_id, idempotency_key=idempotency_key, actor=verified_actor)
        except ValueError:
            raise HTTPException(status_code=400, detail="invalid_request") from None
        except Exception:
            raise HTTPException(status_code=503, detail="subscriber_service_unavailable") from None
        return page(request, "admin_release.html", release=release, preview=preview, message="release_published")

    @app.post("/releases/withdraw", response_class=HTMLResponse)
    async def withdraw(request: Request) -> HTMLResponse:
        verified_actor = actor(request)
        form = await request.form()
        validate_csrf(request, form.get("csrf_token"))
        version = str(form.get("public_version_id", "")).strip()
        reason = str(form.get("reason_code", "")).strip()
        if not (_safe_value(version, _MAX_ID_LENGTH) and _safe_value(reason, _MAX_REASON_LENGTH) and reason.replace("_", "").isalnum() and form.get("confirm_withdraw") == "yes"):
            raise HTTPException(status_code=400, detail="invalid_request")
        try:
            release = context.client.withdraw_release(public_version_id=version, reason_code=reason, actor=verified_actor)
        except Exception:
            raise HTTPException(status_code=503, detail="subscriber_service_unavailable") from None
        return page(request, "admin_release.html", release=release, preview=None, message="release_withdrawn")


def _safe_value(value: str, maximum: int) -> bool:
    return bool(value) and len(value) <= maximum and all(character.isalnum() or character in "._-" for character in value)


def _sha256(value: str) -> bool:
    return len(value) == _HASH_LENGTH and all(character in "0123456789abcdef" for character in value)
