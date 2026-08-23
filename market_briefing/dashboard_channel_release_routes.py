from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, assert_never
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from .dashboard_channel_release_audit import DashboardChannelReleaseAuditError
from .dashboard_channel_release_confirmation import (
    CONFIRMATION_TTL, ChannelReleaseConfirmationError, ChannelReleaseIntent,
    ChannelReleaseTransitionService,
)
from .dashboard_channel_releases import (
    ChannelName,
    ChannelReleaseSnapshot,
    ChannelReleaseState,
    ChannelReleaseTransition,
    DashboardChannelReleaseError,
    DashboardChannelReleaseRepository,
)
from .dashboard_publication_audit import DashboardPublicationAuditServices
from .dashboard_publication_routes import (
    DashboardPublicationReader,
    PublicationPath,
    parse_publication_path,
    verify_publication_actor,
)
from .dashboard_channel_release_route_views import (
    publication_url,
    render_release_confirmation,
    safe_release_status,
)
from .dashboard_iap import IapIdentity
from .dashboard_publications import DashboardPublication, DashboardPublicationError


_KST = ZoneInfo("Asia/Seoul")
_PERSISTENCE_ERRORS = {"release_state_read_failed", "release_create_failed"}
_TRANSITIONS: dict[str, ChannelReleaseTransition] = {value: value for value in ("REQUEST_REVIEW", "APPROVE", "RESET")}


@dataclass(frozen=True, slots=True)
class DashboardChannelReleaseRouteContext:
    templates: Jinja2Templates
    reader: DashboardPublicationReader
    repository: DashboardChannelReleaseRepository
    service: ChannelReleaseTransitionService
    audit_services: DashboardPublicationAuditServices
    briefing_labels: dict[str, str]


def register_channel_release_routes(
    app: FastAPI,
    context: DashboardChannelReleaseRouteContext,
) -> None:
    route = (
        "/publications/{date_kst}/{briefing_type}/{namespace}/{content_hash}"
        "/release"
    )

    @app.post(route + "/confirm", response_class=HTMLResponse)
    async def confirm_release(
        request: Request,
        date_kst: str,
        briefing_type: str,
        namespace: str,
        content_hash: str,
    ) -> HTMLResponse:
        authenticated = _authenticated_path(request, context, date_kst, briefing_type, namespace, content_hash)
        if isinstance(authenticated, HTMLResponse):
            return authenticated
        actor, path = authenticated
        publication = _load_publication(request, context, path)
        if isinstance(publication, HTMLResponse):
            return publication
        form = await request.form()
        try:
            transition = _transition(str(form.get("transition", "")))
            snapshot = context.repository.load_latest(publication)
            channels = _channels(
                transition, form.getlist("channels"), publication, snapshot
            )
            note = str(form.get("review_note", "")).strip() or None
            now = datetime.now(_KST)
            checksum = publication.package_checksum
            if checksum is None:
                raise DashboardChannelReleaseError("release_not_eligible")
            intent = ChannelReleaseIntent(
                request_id=uuid4().hex,
                actor_id=actor.subject,
                transition=transition,
                identity=publication.identity,
                expected_release_id=snapshot.current.release_id
                if snapshot.current is not None else None,
                package_checksum=checksum,
                channels=channels,
                review_note=note,
                expires_at=now + CONFIRMATION_TTL,
            )
            token = context.service.issue(intent, now=now)
        except (DashboardChannelReleaseError, ValidationError) as exc:
            del exc
            return safe_release_status(request, context.templates, 409)
        publication = publication.model_copy(update={"release_snapshot": snapshot})
        return render_release_confirmation(
            request, context.templates, context.reader, context.briefing_labels,
            publication, intent, token
        )

    @app.post(route + "/request-review", response_model=None)
    async def request_review(
        request: Request,
        date_kst: str,
        briefing_type: str,
        namespace: str,
        content_hash: str,
    ) -> HTMLResponse | RedirectResponse:
        return await _execute_raw(
            request, context, date_kst, briefing_type, namespace, content_hash,
            "REQUEST_REVIEW",
        )

    @app.post(route + "/approve", response_model=None)
    async def approve(
        request: Request,
        date_kst: str,
        briefing_type: str,
        namespace: str,
        content_hash: str,
    ) -> HTMLResponse | RedirectResponse:
        return await _execute_raw(
            request, context, date_kst, briefing_type, namespace, content_hash,
            "APPROVE",
        )

    @app.post(route + "/reset", response_model=None)
    async def reset(
        request: Request,
        date_kst: str,
        briefing_type: str,
        namespace: str,
        content_hash: str,
    ) -> HTMLResponse | RedirectResponse:
        return await _execute_raw(
            request, context, date_kst, briefing_type, namespace, content_hash,
            "RESET",
        )


async def _execute_raw(
    request: Request,
    context: DashboardChannelReleaseRouteContext,
    date_kst: str,
    briefing_type: str,
    namespace: str,
    content_hash: str,
    transition: ChannelReleaseTransition,
) -> HTMLResponse | RedirectResponse:
    authenticated = _authenticated_path(request, context, date_kst, briefing_type, namespace, content_hash)
    if isinstance(authenticated, HTMLResponse):
        return authenticated
    actor, path = authenticated
    publication = _load_publication(request, context, path)
    if isinstance(publication, HTMLResponse):
        return publication
    form = await request.form()
    token = str(form.get("confirmation_token", ""))
    if not token:
        return safe_release_status(request, context.templates, 409)
    try:
        now = datetime.now(_KST)
        match transition:
            case "REQUEST_REVIEW":
                context.service.request_review(
                    token, expected_identity=path.identity, actor=actor, now=now
                )
            case "APPROVE":
                context.service.approve(
                    token, expected_identity=path.identity, actor=actor, now=now
                )
            case "RESET":
                context.service.reset(
                    token, expected_identity=path.identity, actor=actor, now=now
                )
            case unreachable:
                assert_never(unreachable)
    except DashboardChannelReleaseAuditError:
        return safe_release_status(request, context.templates, 503)
    except DashboardChannelReleaseError as exc:
        status = 503 if exc.code in _PERSISTENCE_ERRORS else 409
        return safe_release_status(request, context.templates, status)
    except ChannelReleaseConfirmationError:
        return safe_release_status(request, context.templates, 409)
    return RedirectResponse(
        url=publication_url(publication) + "?release_updated=true", status_code=303
    )


def _authenticated_path(
    request: Request,
    context: DashboardChannelReleaseRouteContext,
    date_kst: str,
    briefing_type: str,
    namespace: str,
    content_hash: str,
) -> tuple[IapIdentity, PublicationPath] | HTMLResponse:
    actor = _actor(request, context)
    if isinstance(actor, HTMLResponse):
        return actor
    try:
        path = parse_publication_path(
            date_kst, briefing_type, namespace, content_hash
        )
    except HTTPException:
        return safe_release_status(request, context.templates, 409)
    return actor, path


def _actor(
    request: Request,
    context: DashboardChannelReleaseRouteContext,
) -> IapIdentity | HTMLResponse:
    try:
        return verify_publication_actor(request, context.audit_services)
    except HTTPException:
        return safe_release_status(request, context.templates, 403)


def _load_publication(
    request: Request,
    context: DashboardChannelReleaseRouteContext,
    path: PublicationPath,
) -> DashboardPublication | HTMLResponse:
    try:
        publication = context.reader.load_detail(path.identity)
        context.repository.eligibility(publication)
        return publication
    except (DashboardPublicationError, DashboardChannelReleaseError):
        return safe_release_status(request, context.templates, 409)


def _channels(
    transition: ChannelReleaseTransition,
    selected: list[str],
    publication: DashboardPublication,
    snapshot: ChannelReleaseSnapshot,
) -> tuple[ChannelName, ...]:
    match transition:
        case "REQUEST_REVIEW":
            channels = tuple(dict.fromkeys(selected))
            if not channels or not set(channels).issubset(
                publication.available_release_channels
            ):
                raise DashboardChannelReleaseError("invalid_release_channels")
            return channels
        case "APPROVE" | "RESET":
            if snapshot.current is None:
                raise DashboardChannelReleaseError("invalid_release_transition")
            return snapshot.current.channels
        case unreachable:
            assert_never(unreachable)


def _transition(value: str) -> ChannelReleaseTransition:
    try:
        return _TRANSITIONS[value]
    except KeyError as exc:
        raise DashboardChannelReleaseError("invalid_release_transition") from exc
