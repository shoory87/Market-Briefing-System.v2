from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
import hmac
import os
from typing import Annotated, Literal, Protocol
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from .dashboard_iap import DashboardIapError, IapIdentity
from .dashboard_publication_audit import (
    DashboardPublicationAuditEvent,
    DashboardPublicationAuditServices,
)
from .dashboard_publications import (
    DashboardPublication,
    DashboardPublicationError,
    DashboardPublicationIdentity,
    DashboardPublicationSnapshot,
)
from .dashboard_channel_releases import (
    ChannelReleaseState,
    DashboardChannelReleaseError,
    DashboardChannelReleaseRepository,
)


_STATUS_LABELS = {
    "QA_PASS": "검수 통과",
    "APPROVED": "승인 완료",
    "NEEDS_REVIEW": "검수 필요",
}
_ERROR_STATUS = {
    "publication_not_found": 404,
    "asset_not_available": 404,
    "invalid_asset_id": 404,
    "asset_checksum_mismatch": 409,
    "asset_not_downloadable": 409,
    "invalid_asset_contract": 409,
    "invalid_publication_contract": 409,
    "asset_read_failed": 503,
}
_MANIFEST_ASSET_IDS = {"html": "report_html", "pdf": "report_pdf"}
RELEASE_STATE_LABELS = {
    ChannelReleaseState.NEEDS_REVIEW: "검토 요청됨",
    ChannelReleaseState.APPROVED: "수동 배포 승인",
    ChannelReleaseState.REVIEW_RESET: "승인 철회됨",
}
RELEASE_CHANNEL_LABELS = {
    "html_pdf": "HTML / PDF",
    "instagram": "Instagram 검토 패키지",
    "youtube": "YouTube 검토 패키지",
}
RELEASE_TRANSITION_LABELS = {
    "REQUEST_REVIEW": "검토 요청",
    "APPROVE": "수동 배포 승인",
    "RESET": "승인 철회",
}


class DashboardPublicationReader(Protocol):
    def load_date(self, date_kst: date) -> DashboardPublicationSnapshot: ...

    def load_detail(
        self,
        identity: DashboardPublicationIdentity,
    ) -> DashboardPublication: ...

    def read_asset(
        self,
        identity: DashboardPublicationIdentity,
        asset_id: Literal["html", "pdf"],
    ) -> bytes: ...


@dataclass(frozen=True, slots=True)
class DashboardPublicationRouteContext:
    templates: Jinja2Templates
    reader: DashboardPublicationReader
    briefing_labels: dict[str, str]
    audit_services: DashboardPublicationAuditServices | None = None
    release_repository: DashboardChannelReleaseRepository | None = None


@dataclass(frozen=True, slots=True)
class PublicationPath:
    identity: DashboardPublicationIdentity


def register_publication_routes(
    app: FastAPI,
    context: DashboardPublicationRouteContext,
) -> None:
    @app.get("/library", response_class=HTMLResponse)
    def library(
        request: Request,
        date_kst: date | None = None,
    ) -> HTMLResponse:
        selected_date = date_kst or datetime.now(ZoneInfo("Asia/Seoul")).date()
        snapshot = context.reader.load_date(selected_date)
        publications = tuple(
            _with_release_snapshot(publication, context.release_repository)
            for publication in snapshot.publications
        )
        return context.templates.TemplateResponse(
            request=request,
            name="library.html",
            context={
                "selected_date": selected_date,
                "publications": publications,
                "load_issues": snapshot.issues,
                "briefing_labels": context.briefing_labels,
                "publication_status_labels": _STATUS_LABELS,
                "release_enabled": context.release_repository is not None,
                "release_state_labels": RELEASE_STATE_LABELS,
                "active_nav": "library",
            },
        )

    @app.get(
        "/publications/{date_kst}/{briefing_type}/{namespace}/{content_hash}",
        response_class=HTMLResponse,
    )
    def publication_detail(
        request: Request,
        path: Annotated[PublicationPath, Depends(publication_path)],
    ) -> HTMLResponse:
        publication = _with_release_snapshot(
            _load_detail(context.reader, path.identity),
            context.release_repository,
        )
        return context.templates.TemplateResponse(
            request=request,
            name="publication_detail.html",
            context={
                "publication": publication,
                "publication_path": _route_path(path.identity),
                "briefing_label": context.briefing_labels.get(
                    path.identity.briefing_type,
                    path.identity.briefing_type,
                ),
                "publication_status_label": _STATUS_LABELS[publication.status],
                "instagram_available": instagram_is_available(
                    context.reader,
                    path.identity,
                ),
                "release_enabled": context.release_repository is not None,
                "release_confirmation": None,
                "release_state_labels": RELEASE_STATE_LABELS,
                "release_channel_labels": RELEASE_CHANNEL_LABELS,
                "active_nav": "library",
            },
        )

    @app.get(
        "/publications/{date_kst}/{briefing_type}/{namespace}/{content_hash}/report"
    )
    def publication_report(
        request: Request,
        path: Annotated[PublicationPath, Depends(publication_path)],
    ) -> Response:
        payload = _read_audited_asset(
            request,
            context,
            path.identity,
            "html",
            "inline",
        )
        filename = _download_filename(path.identity, "html")
        return Response(
            content=payload,
            media_type="text/html",
            headers={"Content-Disposition": f'inline; filename="{filename}"'},
        )

    @app.get(
        "/publications/{date_kst}/{briefing_type}/{namespace}/{content_hash}/download/{asset_id}"
    )
    def publication_download(
        request: Request,
        path: Annotated[PublicationPath, Depends(publication_path)],
        asset_id: Literal["html", "pdf"],
    ) -> Response:
        payload = _read_audited_asset(
            request,
            context,
            path.identity,
            asset_id,
            "attachment",
        )
        media_type = (
            "text/html" if asset_id == "html" else "application/pdf"
        )
        filename = _download_filename(path.identity, asset_id)
        return Response(
            content=payload,
            media_type=media_type,
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"'
            },
        )


def publication_path(
    date_kst: date,
    briefing_type: str,
    namespace: str,
    content_hash: str,
) -> PublicationPath:
    return parse_publication_path(
        date_kst.isoformat(),
        briefing_type,
        namespace,
        content_hash,
    )


def parse_publication_path(
    date_kst: str,
    briefing_type: str,
    namespace: str,
    content_hash: str,
) -> PublicationPath:
    try:
        identity = DashboardPublicationIdentity(
            date_kst=date.fromisoformat(date_kst),
            briefing_type=briefing_type,
            namespace=namespace,
            content_hash=content_hash,
        )
    except (ValidationError, ValueError) as exc:
        raise HTTPException(status_code=404, detail="publication not found") from exc
    return PublicationPath(identity)


def _load_detail(
    reader: DashboardPublicationReader,
    identity: DashboardPublicationIdentity,
) -> DashboardPublication:
    try:
        return reader.load_detail(identity)
    except DashboardPublicationError as exc:
        raise _safe_http_error(exc) from exc


def _with_release_snapshot(
    publication: DashboardPublication,
    repository: DashboardChannelReleaseRepository | None,
) -> DashboardPublication:
    if repository is None:
        return publication
    try:
        snapshot = repository.load_latest(publication)
    except DashboardChannelReleaseError:
        return publication
    return publication.model_copy(update={"release_snapshot": snapshot})


def _read_asset(
    reader: DashboardPublicationReader,
    identity: DashboardPublicationIdentity,
    asset_id: Literal["html", "pdf"],
) -> bytes:
    try:
        return reader.read_asset(identity, asset_id)
    except DashboardPublicationError as exc:
        raise _safe_http_error(exc) from exc


def _read_audited_asset(
    request: Request,
    context: DashboardPublicationRouteContext,
    identity: DashboardPublicationIdentity,
    asset_id: Literal["html", "pdf"],
    action: Literal["inline", "attachment"],
) -> bytes:
    services = context.audit_services
    if services is None:
        return _read_asset(context.reader, identity, asset_id)
    actor = verify_publication_actor(request, services)
    publication = _load_detail(context.reader, identity)
    checksum = _asset_checksum(publication, asset_id)
    payload = _read_asset(context.reader, identity, asset_id)
    event = DashboardPublicationAuditEvent(
        request_id=uuid4().hex,
        created_at=datetime.now(UTC),
        actor_id=actor.subject,
        actor_email=actor.email,
        date_kst=identity.date_kst,
        briefing_type=identity.briefing_type,
        namespace=identity.namespace,
        content_hash=identity.content_hash,
        asset_id=asset_id,
        asset_checksum=checksum,
        action=action,
    )
    try:
        services.audit_store.append(event)
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="publication audit unavailable",
        ) from exc
    return payload


def verify_publication_actor(
    request: Request,
    services: DashboardPublicationAuditServices,
) -> IapIdentity:
    token = request.headers.get("X-Goog-IAP-JWT-Assertion", "")
    audience = os.environ.get("DASHBOARD_IAP_AUDIENCE", "").strip()
    if not token or not audience:
        raise HTTPException(status_code=403, detail="IAP identity required")
    try:
        identity = services.identity_verifier.verify(token, audience)
    except DashboardIapError as exc:
        raise HTTPException(status_code=403, detail="invalid IAP identity") from exc
    header_identity = request.headers.get("X-Goog-Authenticated-User-Email")
    expected_identity = f"accounts.google.com:{identity.email}"
    if header_identity is not None and not hmac.compare_digest(
        header_identity,
        expected_identity,
    ):
        raise HTTPException(status_code=403, detail="IAP identity mismatch")
    return identity


def instagram_is_available(
    reader: object,
    identity: DashboardPublicationIdentity,
) -> bool:
    loader = getattr(reader, "load_instagram", None)
    if not callable(loader):
        return False
    try:
        loader(identity)
    except Exception:
        return False
    return True


def _asset_checksum(
    publication: DashboardPublication,
    asset_id: Literal["html", "pdf"],
) -> str:
    manifest_asset_id = _MANIFEST_ASSET_IDS[asset_id]
    try:
        return next(
            asset.checksum
            for asset in publication.assets
            if asset.asset_id == manifest_asset_id
        )
    except StopIteration as exc:
        raise _safe_http_error(
            DashboardPublicationError("asset_not_available")
        ) from exc


def _safe_http_error(error: DashboardPublicationError) -> HTTPException:
    return HTTPException(
        status_code=_ERROR_STATUS.get(error.code, 503),
        detail="publication asset unavailable",
    )


def _route_path(identity: DashboardPublicationIdentity) -> str:
    return "/".join(
        (
            "/publications",
            identity.date_kst.isoformat(),
            identity.briefing_type,
            identity.namespace,
            identity.content_hash,
        )
    )


def _download_filename(
    identity: DashboardPublicationIdentity,
    asset_id: Literal["html", "pdf"],
) -> str:
    briefing = identity.briefing_type.replace("_", "-")
    return f"{identity.date_kst.isoformat()}-{briefing}.{asset_id}"
