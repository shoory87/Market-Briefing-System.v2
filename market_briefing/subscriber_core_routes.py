"""Private Core routes.  They deliberately accept only verified service callers."""
from __future__ import annotations

from datetime import timedelta, timezone
import hashlib
import uuid
from typing import Any, assert_never

from fastapi import FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .subscriber_audit import SubscriberAuditEvent, authorize_protected_delivery, sha256_secret_reference
from .subscriber_audit_storage import SubscriberActivitySummary
from .subscriber_asset_contract import (
    SUBSCRIBER_ASSET_METADATA_HEADER,
    SubscriberAssetMetadata,
    encode_subscriber_asset_metadata,
)
from .subscriber_core_app import CallerKind, LifecycleCommandResult, SubscriberCoreServices, VerifiedAsset, VerifiedCaller, VerifiedRelease
from .subscriber_freshness_scheduled import SubscriberFreshnessScheduleRequest
from .subscriber_models import SubscriberInvite, SubscriberRecord, SubscriberSession
from .subscriber_tokens import issue_opaque_token, verify_token_secret
from .subscriber_rate_limit import APPROVED_RATE_LIMITS, RateLimitDecision

_SAFE_ID = __import__("re").compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,255}")
_CONFIG = ConfigDict(extra="forbid")


def _presented_caller(
    x_core_caller: str | None,
    authorization: str | None,
) -> str | None:
    if authorization is None:
        return x_core_caller
    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    return parts[1]


class SubscriberCreate(BaseModel):
    model_config = _CONFIG
    subscriber_id: str = Field(min_length=1, max_length=256)
    display_label: str = Field(min_length=1, max_length=200)
    access_expires_at: Any

    @field_validator("subscriber_id")
    @classmethod
    def safe_id(cls, value: str) -> str:
        if not _SAFE_ID.fullmatch(value): raise ValueError("invalid")
        return value


class TokenConsume(BaseModel):
    model_config = _CONFIG
    token: str = Field(min_length=3, max_length=1024)
    consent_version: str = Field(min_length=1, max_length=120)


class InviteCreate(BaseModel):
    model_config = _CONFIG
    purpose: str = "initial_login"
    idempotency_key: str = Field(min_length=1, max_length=256)


class Mutation(BaseModel):
    model_config = _CONFIG
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=256)
    reason_code: str | None = Field(default=None, min_length=1, max_length=64)


def install_subscriber_core_routes(app: FastAPI, services: SubscriberCoreServices) -> None:
    @app.exception_handler(RequestValidationError)
    async def malformed_request(_request: Request, _exc: RequestValidationError) -> Response:
        # FastAPI's default includes rejected input; never reflect opaque values.
        return Response('{"detail":"invalid_request"}', status_code=400, media_type="application/json")

    def caller(value: str | None) -> VerifiedCaller:
        actor = services.caller_verifier.verify(value)
        if not actor:
            raise HTTPException(401, "unauthorized")
        if actor.audience != services.expected_audience or actor.expires_at <= services.clock():
            raise HTTPException(401, "unauthorized")
        match actor.kind:
            case "dashboard_admin":
                allowed = services.dashboard_service_accounts
            case "subscriber_web":
                allowed = services.web_service_accounts
            case "subscriber_scheduler":
                allowed = services.scheduler_service_accounts
            case unreachable:
                assert_never(unreachable)
        if actor.service_account not in allowed:
            raise HTTPException(401, "unauthorized")
        return actor

    def require(kind: CallerKind, value: str | None) -> VerifiedCaller:
        actor = caller(value)
        if actor.kind != kind or (kind == "dashboard_admin" and not actor.actor_ref):
            raise HTTPException(403, "forbidden")
        return actor

    def require_any(kinds: frozenset[CallerKind], value: str | None) -> VerifiedCaller:
        actor = caller(value)
        if actor.kind not in kinds or (actor.kind == "dashboard_admin" and not actor.actor_ref):
            raise HTTPException(403, "forbidden")
        return actor

    @app.get("/core/ops/publication-freshness")
    def publication_freshness(
        x_core_caller: str | None = Header(default=None),
        authorization: str | None = Header(default=None),
    ) -> JSONResponse:
        require("dashboard_admin", _presented_caller(x_core_caller, authorization))
        if services.freshness_monitor is None:
            raise HTTPException(503, "freshness_unavailable")
        return JSONResponse(
            status_code=200,
            content=services.freshness_monitor().model_dump(mode="json"),
        )

    @app.post("/core/ops/publication-freshness/scheduled")
    def scheduled_publication_freshness(
        body: SubscriberFreshnessScheduleRequest,
        x_core_caller: str | None = Header(default=None),
        authorization: str | None = Header(default=None),
    ) -> JSONResponse:
        require_any(
            frozenset({"dashboard_admin", "subscriber_scheduler"}),
            _presented_caller(x_core_caller, authorization),
        )
        if services.freshness_scheduler is None:
            raise HTTPException(503, "freshness_schedule_unavailable")
        return JSONResponse(
            status_code=200,
            content=services.freshness_scheduler(body).model_dump(mode="json"),
        )

    def safe_id(value: str) -> str:
        if not _SAFE_ID.fullmatch(value): raise HTTPException(404, "not_found")
        return value

    def audit(action: str, actor_type: str, actor_ref: str, *, result: str = "success", reason_code: str | None = None, subscriber_id: str | None = None, asset_id: str | None = None, asset_checksum: str | None = None) -> None:
        try:
            services.audit.append_create_only(SubscriberAuditEvent(event_id=str(uuid.uuid4()), occurred_at=services.clock(),
                request_id=uuid.uuid4().hex, actor_type=actor_type, actor_ref_hash=sha256_secret_reference(actor_type, actor_ref),
                action=action, result=result, reason_code=reason_code, subscriber_id=subscriber_id, asset_id=asset_id, asset_checksum=asset_checksum))
        except Exception:
            raise HTTPException(503, "audit_failed") from None

    def failure_audit(action: str, actor_type: str, actor_ref: str, subscriber_id: str | None = None) -> None:
        try:
            audit(action, actor_type, actor_ref, result="failure", subscriber_id=subscriber_id)
        except HTTPException:
            pass

    def lifecycle_audit(action: str, actor: VerifiedCaller, command_id: str, *, idempotency_key: str | None = None, subscriber_id: str | None = None) -> JSONResponse | None:
        try:
            audit(action, "admin" if actor.kind == "dashboard_admin" else "subscriber", actor.actor_ref or actor.kind, subscriber_id=subscriber_id)
            return None
        except HTTPException:
            if action == "withdrawal":
                try:
                    audit("withdrawal", "admin", actor.actor_ref or "", result="pending", reason_code="AUDIT_PENDING")
                except HTTPException:
                    pass
            result = LifecycleCommandResult(command=action, command_id=command_id, idempotency_key=idempotency_key, status="AUDIT_PENDING")
            try:
                result = services.lifecycle_outcomes.record_pending(result)
            except Exception:
                # A committed operation without a durable retry result is not a success.
                raise HTTPException(503, "outcome_record_failed") from None
            return outcome_response(result)

    def outcome_response(result: LifecycleCommandResult) -> JSONResponse:
        status_code = {
            "IN_PROGRESS": 202,
            "SUCCEEDED": 200,
            "AUDIT_PENDING": 202,
            "FAILED": 503,
        }[result.status]
        content: dict[str, Any] = {
            "status": result.status,
            "command": result.command,
            "command_id": result.command_id,
            "idempotency_key": result.idempotency_key,
        }
        if result.command == "invite_created":
            content["secret_disposition"] = (
                "NOT_REPLAYED" if result.status == "SUCCEEDED" else "NOT_AVAILABLE"
            )
        return JSONResponse(status_code=status_code, content=content)

    def prior_pending(action: str, command_id: str, idempotency_key: str | None = None) -> JSONResponse | None:
        try:
            result = services.lifecycle_outcomes.get_pending(command=action, command_id=command_id, idempotency_key=idempotency_key)
        except Exception:
            raise HTTPException(503, "outcome_lookup_failed") from None
        if result is None:
            return None
        return outcome_response(result)

    def claim_invite(subscriber_id: str, idempotency_key: str) -> JSONResponse | None:
        claim = LifecycleCommandResult(
            command="invite_created",
            command_id=subscriber_id,
            idempotency_key=idempotency_key,
            status="IN_PROGRESS",
        )
        try:
            acquired = services.lifecycle_outcomes.claim(claim)
            if acquired:
                return None
            found = services.lifecycle_outcomes.get_outcome(
                command=claim.command,
                command_id=claim.command_id,
                idempotency_key=claim.idempotency_key,
            )
        except Exception:
            raise HTTPException(503, "outcome_lookup_failed") from None
        if found is None:
            raise HTTPException(503, "outcome_lookup_failed")
        return outcome_response(found)

    def finish_invite(subscriber_id: str, idempotency_key: str, status: str) -> LifecycleCommandResult:
        result = LifecycleCommandResult(
            command="invite_created",
            command_id=subscriber_id,
            idempotency_key=idempotency_key,
            status=status,
        )
        try:
            return services.lifecycle_outcomes.record_terminal(result)
        except Exception:
            raise HTTPException(503, "outcome_record_failed") from None

    def split(token: str) -> tuple[str, str] | None:
        if token.count(".") != 1: return None
        token_id, _ = token.split(".")
        return (token_id, token) if _SAFE_ID.fullmatch(token_id) else None

    def key(key_id: str, *, session: bool = False) -> bytes | None:
        ring = services.session_token_keys if session and services.session_token_keys is not None else services.token_keys
        return next((material for found, material in ring.verify_keys() if found == key_id), None)

    def session(request: Request) -> tuple[Any, str]:
        presented = request.headers.get("X-Core-Session")
        parts = split(presented or "")
        if not parts: raise HTTPException(404, "not_found")
        stored = services.state.get_session(parts[0])
        if not stored:
            raise HTTPException(404, "not_found")
        material = key(stored.record.key_id, session=True)
        if material is None or not verify_token_secret(presented=parts[1], stored_hmac=stored.secret_hmac, key=material):
            raise HTTPException(404, "not_found")
        return stored, parts[1]

    def release(version: str) -> VerifiedRelease:
        safe_id(version)
        try: item = services.publication.get(version, services.clock().date())
        except Exception: raise HTTPException(503, "unavailable") from None
        if not item or item.public_version_id != version or item.state != "PUBLISHED" or not _recent_issue(item.issue_date, services.clock().date()):
            raise HTTPException(404, "not_found")
        return item

    def enforce_rate_limit(name: str, subscriber_id: str) -> None:
        try:
            decision = services.rate_limiter.check(
                rule=APPROVED_RATE_LIMITS[name],
                subject_key=subscriber_id,
                now=services.clock(),
            )
            if not isinstance(decision, RateLimitDecision):
                raise ValueError("invalid_rate_limit_decision")
        except Exception:
            raise HTTPException(503, "unavailable") from None
        if not decision.allowed:
            raise HTTPException(
                429,
                "rate_limited",
                headers={"Retry-After": str(decision.retry_after)},
            )

    @app.post("/core/subscribers", status_code=201)
    def create_subscriber(body: SubscriberCreate, x_core_caller: str | None = Header(default=None)) -> dict[str, str]:
        actor = require("dashboard_admin", x_core_caller)
        prior = prior_pending("subscriber_created", body.subscriber_id)
        if prior: return prior
        try:
            services.state.create_subscriber(SubscriberRecord(subscriber_id=body.subscriber_id, display_label=body.display_label, status="ACTIVE", access_expires_at=body.access_expires_at))
        except Exception:
            failure_audit("subscriber_created", "admin", actor.actor_ref or "", body.subscriber_id)
            raise HTTPException(400, "invalid_request") from None
        pending = lifecycle_audit("subscriber_created", actor, body.subscriber_id, subscriber_id=body.subscriber_id)
        if pending: return pending
        return {"subscriber_id": body.subscriber_id}

    @app.post("/core/subscribers/{subscriber_id}/invites", status_code=201)
    def create_invite(subscriber_id: str, body: InviteCreate, x_core_caller: str | None = Header(default=None)) -> dict[str, str]:
        actor = require("dashboard_admin", x_core_caller); safe_id(subscriber_id)
        if body.purpose not in {"initial_login", "re_login"}:
            failure_audit("invite_created", "admin", actor.actor_ref or "", subscriber_id)
            raise HTTPException(400, "invalid_request")
        prior = claim_invite(subscriber_id, body.idempotency_key)
        if prior: return prior
        try:
            record = services.state.get_subscriber(subscriber_id)
            if not record:
                raise LookupError("unknown_subscriber")
            now = services.clock(); key_id, material = services.token_keys.current()
            issued = issue_opaque_token(now=now, expires_at=now + timedelta(hours=24), purpose=body.purpose, key_id=key_id, key=material)
            services.state.create_invite(SubscriberInvite(invite_id=issued.token_id, subscriber_id=subscriber_id, key_id=issued.key_id, purpose=body.purpose, expires_at=issued.expires_at), issued.secret_hmac)
        except Exception:
            failure_audit("invite_created", "admin", actor.actor_ref or "", subscriber_id)
            return outcome_response(finish_invite(subscriber_id, body.idempotency_key, "FAILED"))
        pending = lifecycle_audit("invite_created", actor, subscriber_id, idempotency_key=body.idempotency_key, subscriber_id=subscriber_id)
        if pending: return pending
        terminal = finish_invite(subscriber_id, body.idempotency_key, "SUCCEEDED")
        if terminal.status != "SUCCEEDED":
            return outcome_response(terminal)
        return {"invite_token": issued.token}

    @app.post("/core/invites/consume")
    def consume_invite(body: TokenConsume, response: Response, x_core_caller: str | None = Header(default=None)) -> dict[str, str]:
        actor = require("subscriber_web", x_core_caller); parts = split(body.token)
        if not parts: raise HTTPException(404, "not_found")
        prior = prior_pending("invite_consumed", parts[0])
        if prior: return prior
        # State store compares the keyed HMAC atomically; no raw secret is persisted.
        session_keys = services.session_token_keys if services.session_token_keys is not None else services.token_keys
        now = services.clock(); key_id, material = session_keys.current()
        try:
            issued = issue_opaque_token(now=now, expires_at=now + timedelta(days=30), purpose="re_login", key_id=key_id, key=material)
            _consume_with_verify_keys(parts[0], body.token, services, issued, body.consent_version, now)
        except Exception:
            failure_audit("invite_consumed", "subscriber", actor.actor_ref or "web")
            raise HTTPException(404, "not_found") from None
        pending = lifecycle_audit("invite_consumed", actor, parts[0])
        if pending:
            pending.set_cookie("__Host-msn_subscriber_session", issued.token, max_age=30 * 24 * 60 * 60, expires=issued.expires_at.astimezone(timezone.utc), secure=True, httponly=True, samesite="strict", path="/")
            return pending
        response.set_cookie("__Host-msn_subscriber_session", issued.token, max_age=30 * 24 * 60 * 60, expires=issued.expires_at.astimezone(timezone.utc), secure=True, httponly=True, samesite="strict", path="/")
        return {"consent_version": body.consent_version, "session_expires_at": issued.expires_at.isoformat()}

    def protected(version: str, asset: str, request: Request, x_core_caller: str | None) -> Response:
        require("subscriber_web", x_core_caller); stored, raw = session(request)
        enforce_rate_limit(
            "protected_html" if asset == "html" else "pdf",
            stored.record.subscriber_id,
        )
        safe_id(version)
        try: item = services.publication.get(version, services.clock().date())
        except Exception: raise HTTPException(503, "unavailable") from None
        if not item or item.public_version_id != version or not _recent_issue(item.issue_date, services.clock().date()):
            raise HTTPException(404, "not_found")
        if item.state in {"WITHDRAWN", "WITHDRAWING"}:
            return JSONResponse({"public_version_id": version, "withdrawn": True}, headers={"Cache-Control": "private, no-store", "X-Robots-Tag": "noindex, nofollow, noarchive"})
        if item.state != "PUBLISHED": raise HTTPException(404, "not_found")
        expected = item.html_checksum if asset == "html" else item.pdf_checksum
        try: verified = services.publication.read_verified_asset(item, "html" if asset == "html" else "pdf")
        except Exception: raise HTTPException(503, "unavailable") from None
        wanted_mime = "text/html; charset=utf-8" if asset == "html" else "application/pdf"
        if (not isinstance(verified, VerifiedAsset) or verified.public_version_id != version or verified.asset_id != asset
                or verified.mime_type != wanted_mime or verified.checksum != expected
                or hashlib.sha256(verified.payload).hexdigest() != verified.checksum):
            raise HTTPException(503, "unavailable")
        payload = verified.payload
        try:
            metadata = SubscriberAssetMetadata(
                issue_id=item.issue_id,
                public_version_id=item.public_version_id,
                release_state="PUBLISHED",
                asset_id="html" if asset == "html" else "pdf",
                mime_type=verified.mime_type,
                checksum=verified.checksum,
                content_length=len(payload),
                filename=f"{version}.{'html' if asset == 'html' else 'pdf'}",
                title=item.title,
                disclosure=item.disclosure,
            )
            encoded_metadata = encode_subscriber_asset_metadata(metadata)
        except Exception:
            raise HTTPException(503, "unavailable") from None
        event = SubscriberAuditEvent(event_id=str(uuid.uuid4()), occurred_at=services.clock(), request_id=uuid.uuid4().hex, actor_type="subscriber", actor_ref_hash=sha256_secret_reference("subscriber", stored.record.subscriber_id), action="access_authorized", result="success", subscriber_id=stored.record.subscriber_id, session_ref_hash=sha256_secret_reference("session", raw), asset_id="html" if asset == "html" else "pdf", asset_checksum=verified.checksum)
        result = authorize_protected_delivery(services.audit, event, payload)
        if result.status != "authorized": raise HTTPException(503, "audit_failed")
        try:
            services.read_state.mark_read(subscriber_id=stored.record.subscriber_id, issue_id=item.issue_id)
        except Exception:
            # The audit already authorized access, but delivery fails closed if the
            # required subscriber read-state write cannot complete.
            raise HTTPException(503, "unavailable") from None
        return Response(
            result.payload,
            media_type=verified.mime_type,
            headers={
                "Cache-Control": "private, no-store",
                "X-Robots-Tag": "noindex, nofollow, noarchive",
                SUBSCRIBER_ASSET_METADATA_HEADER: encoded_metadata,
            },
        )

    @app.get("/core/reports/{public_version_id}")
    def report(public_version_id: str, request: Request, x_core_caller: str | None = Header(default=None)) -> Response:
        return protected(public_version_id, "html", request, x_core_caller)

    @app.get("/core/reports/{public_version_id}/pdf")
    def pdf(public_version_id: str, request: Request, x_core_caller: str | None = Header(default=None)) -> Response:
        return protected(public_version_id, "pdf", request, x_core_caller)

    @app.get("/core/public-teaser/{issue_id}")
    def teaser(issue_id: str, x_core_caller: str | None = Header(default=None)) -> dict[str, Any]:
        require("subscriber_web", x_core_caller); safe_id(issue_id)
        # Fakes may resolve an issue by its public version; no storage enumeration is exposed.
        try: item = services.publication.current(issue_id, services.clock().date())
        except Exception: raise HTTPException(503, "unavailable") from None
        if not item or item.state != "PUBLISHED" or not _recent_issue(item.issue_date, services.clock().date()): raise HTTPException(404, "not_found")
        briefing_type = _briefing_type(item)
        if briefing_type is None: raise HTTPException(404, "not_found")
        return {"issue_id": item.issue_id, "public_version_id": item.public_version_id, "title": item.title,
                "summary": item.summary, "briefing_type": briefing_type, "date_kst": item.issue_date.isoformat(), "cover_url": item.cover}

    @app.get("/core/public-sitemap")
    def public_sitemap(x_core_caller: str | None = Header(default=None)) -> dict[str, Any]:
        require("subscriber_web", x_core_caller)
        try: items = services.publication.recent(services.clock().date(), 100)
        except Exception: raise HTTPException(503, "unavailable") from None
        result = []
        for item in items:
            briefing_type = _briefing_type(item)
            if item.state != "PUBLISHED" or not _recent_issue(item.issue_date, services.clock().date()) or briefing_type is None:
                continue
            result.append({"issue_id": item.issue_id, "public_version_id": item.public_version_id, "title": item.title, "summary": item.summary, "briefing_type": briefing_type, "date_kst": item.issue_date.isoformat(), "cover_url": item.cover})
        return {"items": result}

    @app.get("/core/library")
    def library(request: Request, kind: str = Query(default="all", pattern="^(all|weekly|monthly|unread)$"), page: int = Query(default=1, ge=1, le=10000), query: str = Query(default="", max_length=120), x_core_caller: str | None = Header(default=None)) -> dict[str, Any]:
        require("subscriber_web", x_core_caller); stored, _ = session(request)
        if query:
            enforce_rate_limit("search", stored.record.subscriber_id)
        try: items = services.publication.recent(services.clock().date(), 100)
        except Exception: raise HTTPException(503, "unavailable") from None
        if len(items) > 100 or any(item.state != "PUBLISHED" or not _recent_issue(item.issue_date, services.clock().date()) for item in items): raise HTTPException(503, "unavailable")
        candidates: list[dict[str, Any]] = []
        needle = query.casefold()
        for item in items:
            briefing_type = _briefing_type(item)
            if briefing_type is None: continue
            category = "weekly" if briefing_type == "weekly_strategy_report" else "monthly"
            if kind != "all" and kind != "unread" and kind != category:
                continue
            if needle and needle not in f"{item.title} {item.summary}".casefold(): continue
            if kind == "unread":
                try: already_read = services.read_state.is_read(subscriber_id=stored.record.subscriber_id, issue_id=item.issue_id)
                except Exception: raise HTTPException(503, "unavailable") from None
                if already_read: continue
            candidates.append({"issue_id": item.issue_id, "public_version_id": item.public_version_id, "title": item.title, "summary": item.summary,
                               "briefing_type": briefing_type, "date_kst": item.issue_date.isoformat(), "cover_url": item.cover})
        start, end = (page - 1) * 20, page * 20
        return {"items": candidates[start:end], "page": page, "has_next": end < len(candidates)}

    @app.get("/core/activity")
    def activity(request: Request, x_core_caller: str | None = Header(default=None)) -> dict[str, Any]:
        require("subscriber_web", x_core_caller); stored, _ = session(request)
        now = services.clock()
        try:
            items = services.activity.activity_for_subscriber(
                subscriber_id=stored.record.subscriber_id,
                now=now,
                limit=100,
            )
        except Exception:
            raise HTTPException(503, "unavailable") from None
        earliest = now - timedelta(days=90)
        if len(items) > 100 or any(
            not isinstance(item, SubscriberActivitySummary)
            or item.subscriber_id != stored.record.subscriber_id
            or item.last_seen.tzinfo is None
            or item.last_seen.utcoffset() is None
            or not earliest <= item.last_seen <= now
            for item in items
        ):
            raise HTTPException(503, "unavailable")
        return {
            "items": [
                {
                    "action": item.action,
                    "publication_id": item.publication_id,
                    "event_count": item.event_count,
                    "last_seen": item.last_seen.isoformat(),
                }
                for item in items
            ]
        }

    @app.get("/core/sessions")
    def sessions(request: Request, x_core_caller: str | None = Header(default=None)) -> dict[str, Any]:
        require("subscriber_web", x_core_caller); stored, _ = session(request)
        try: items = services.state.list_subscriber_sessions(stored.record.subscriber_id, limit=100)
        except Exception: raise HTTPException(503, "unavailable") from None
        return {"items": [{"session_id": item.session_id, "created_at": item.created_at.isoformat(), "expires_at": item.expires_at.isoformat()} for item in items]}

    @app.post("/core/sessions/{session_id}/revoke", status_code=204)
    def revoke_named_session(session_id: str, request: Request, x_core_caller: str | None = Header(default=None)) -> Response:
        actor = require("subscriber_web", x_core_caller); stored, _raw = session(request); safe_id(session_id)
        target = services.state.get_session(session_id)
        if target is None or target.record.subscriber_id != stored.record.subscriber_id: raise HTTPException(404, "not_found")
        prior = prior_pending("session_revoked", session_id)
        if prior: return prior
        try: services.state.revoke_session(session_id, services.clock())
        except Exception:
            failure_audit("session_revoked", "subscriber", actor.actor_ref or "web", stored.record.subscriber_id)
            raise HTTPException(503, "unavailable") from None
        pending = lifecycle_audit("session_revoked", actor, session_id, subscriber_id=stored.record.subscriber_id)
        if pending: return pending
        return Response(status_code=204)

    @app.post("/core/sessions/revoke", status_code=204)
    def revoke_session(request: Request, x_core_caller: str | None = Header(default=None)) -> Response:
        actor = require("subscriber_web", x_core_caller)
        stored, _raw = session(request)
        prior = prior_pending("session_revoked", stored.record.session_id)
        if prior: return prior
        try: services.state.revoke_session(stored.record.session_id, services.clock())
        except Exception:
            failure_audit("session_revoked", "subscriber", actor.actor_ref or "web", stored.record.subscriber_id)
            raise HTTPException(503, "unavailable") from None
        pending = lifecycle_audit("session_revoked", actor, stored.record.session_id, subscriber_id=stored.record.subscriber_id)
        if pending: return pending
        return Response(status_code=204)

    @app.post("/core/sessions/revoke-all", status_code=204)
    def revoke_all(body: dict[str, str], x_core_caller: str | None = Header(default=None)) -> Response:
        actor = require("dashboard_admin", x_core_caller)
        subscriber_id = body.get("subscriber_id", "")
        safe_id(subscriber_id)
        prior = prior_pending("sessions_revoked", subscriber_id)
        if prior: return prior
        try: services.state.revoke_all_sessions(subscriber_id, services.clock())
        except Exception:
            failure_audit("sessions_revoked", "admin", actor.actor_ref or "", subscriber_id)
            raise HTTPException(404, "not_found") from None
        pending = lifecycle_audit("sessions_revoked", actor, subscriber_id, subscriber_id=subscriber_id)
        if pending: return pending
        return Response(status_code=204)

    @app.post("/core/releases/{approval_id}/publish")
    def publish(approval_id: str, body: Mutation, x_core_caller: str | None = Header(default=None)) -> Any:
        actor = require("dashboard_admin", x_core_caller); safe_id(approval_id)
        if not body.idempotency_key: raise HTTPException(400, "invalid_request")
        prior = prior_pending("release_publish", approval_id, body.idempotency_key)
        if prior: return prior
        try: result = services.publication.publish(actor=actor.actor_ref or "", approval_id=approval_id, idempotency_key=body.idempotency_key)
        except Exception:
            failure_audit("release_publish", "admin", actor.actor_ref or "")
            raise HTTPException(503, "unavailable") from None
        pending = lifecycle_audit("release_publish", actor, approval_id, idempotency_key=body.idempotency_key)
        if pending: return pending
        return result

    @app.post("/core/releases/{public_version_id}/withdraw")
    def withdraw(public_version_id: str, body: Mutation, x_core_caller: str | None = Header(default=None)) -> Any:
        actor = require("dashboard_admin", x_core_caller); safe_id(public_version_id)
        if not body.reason_code: raise HTTPException(400, "invalid_request")
        prior = prior_pending("withdrawal", public_version_id)
        if prior: return prior
        try: result = services.publication.withdraw(actor=actor.actor_ref or "", public_version_id=public_version_id, reason_code=body.reason_code)
        except Exception:
            failure_audit("withdrawal", "admin", actor.actor_ref or "")
            raise HTTPException(503, "unavailable") from None
        pending = lifecycle_audit("withdrawal", actor, public_version_id)
        if pending: return pending
        return result


def _consume_with_verify_keys(token_id: str, token: str, services: SubscriberCoreServices, issued: Any, consent_version: str, now: Any) -> None:
    """Try durable verify keys; failed compares are non-mutating, success is atomic."""
    for _key_id, material in services.token_keys.verify_keys():
        candidate = __import__("hmac").new(material, token.encode("utf-8"), __import__("hashlib").sha256).hexdigest()
        try:
            # The extension writes invite use, consent, and session in one store transaction.
            services.state.consume_invite_and_create_session(invite_id=token_id, invite_secret_hmac=candidate,
                session_id=issued.token_id, key_id=issued.key_id, session_expires_at=issued.expires_at,
                session_secret_hmac=issued.secret_hmac, consent_version=consent_version, now=now)
            return
        except ValueError:
            continue
    raise ValueError("invalid_invite")


def _recent_issue(issue_date: Any, now: Any) -> bool:
    """Calendar-year archive bound; adapters must additionally resolve one current release."""
    try:
        cutoff = now.replace(year=now.year - 1)
    except ValueError:  # Feb 29
        cutoff = now.replace(year=now.year - 1, day=28)
    return cutoff <= issue_date <= now


def _briefing_type(item: VerifiedRelease) -> str | None:
    if item.issue_id.startswith("weekly-"):
        return "weekly_strategy_report"
    if item.issue_id.startswith("monthly-"):
        return "monthly_strategy_report"
    return None
