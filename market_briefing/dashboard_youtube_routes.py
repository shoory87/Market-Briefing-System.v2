from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Literal, Protocol
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from .dashboard_iap import IapIdentity
from .dashboard_publication_audit import (
    DashboardPublicationAuditEvent,
    DashboardPublicationAuditServices,
)
from .dashboard_publication_routes import verify_publication_actor
from .dashboard_publications import DashboardPublicationIdentity
from .dashboard_youtube import DashboardYouTubeBundle, DashboardYouTubeError


_DOWNLOADS = {
    "package": (
        "youtube-package-zip",
        "application/zip",
        "youtube-package.zip",
    ),
    "package-json": (
        "youtube-package-json",
        "application/json",
        "youtube_package.json",
    ),
    "long-script": (
        "long-script",
        "text/markdown; charset=utf-8",
        "long_script.md",
    ),
    "shorts-script": (
        "shorts-script",
        "text/markdown; charset=utf-8",
        "shorts_script.md",
    ),
    "video-prompt": (
        "video-prompt",
        "text/markdown; charset=utf-8",
        "video_prompt.md",
    ),
}
_PREVIEW_ASSET_IDS = ("long-script", "shorts-script", "video-prompt")
_ERROR_STATUS = {
    "youtube_not_available": 404,
    "invalid_asset_id": 404,
    "asset_not_available": 404,
    "invalid_youtube_contract": 409,
    "asset_checksum_mismatch": 409,
    "asset_content_mismatch": 409,
    "invalid_youtube_asset": 409,
    "invalid_youtube_zip": 409,
    "asset_read_failed": 503,
}


class DashboardYouTubeReader(Protocol):
    def load_youtube(
        self,
        identity: DashboardPublicationIdentity,
    ) -> DashboardYouTubeBundle: ...

    def read_youtube_asset_from_bundle(
        self,
        bundle: DashboardYouTubeBundle,
        asset_id: str,
    ) -> bytes: ...


def register_youtube_routes(
    app: FastAPI,
    *,
    templates: Jinja2Templates,
    reader: DashboardYouTubeReader,
    audit_services: DashboardPublicationAuditServices,
) -> None:
    @app.get(
        "/publications/{date_kst}/{briefing_type}/{namespace}/{content_hash}/youtube",
        response_class=HTMLResponse,
    )
    def youtube_detail(
        request: Request,
        date_kst: date,
        briefing_type: str,
        namespace: str,
        content_hash: str,
    ) -> HTMLResponse:
        identity = _identity(date_kst, briefing_type, namespace, content_hash)
        actor = verify_publication_actor(request, audit_services)
        bundle = _load(reader, identity)
        review_text = {
            asset_id: _decode_text(_read(reader, bundle, asset_id))
            for asset_id in _PREVIEW_ASSET_IDS
        }
        package_asset = _manifest_asset(bundle, "youtube-package-json")
        _append_audit(
            audit_services,
            actor,
            identity,
            package_asset.asset_id,
            package_asset.checksum,
            "inline",
        )
        return templates.TemplateResponse(
            request=request,
            name="youtube_detail.html",
            context={
                "bundle": bundle,
                "long_script": review_text["long-script"],
                "shorts_script": review_text["shorts-script"],
                "video_prompt": review_text["video-prompt"],
                "publication_path": _base_path(identity),
                "active_nav": "library",
            },
        )

    @app.get(
        "/publications/{date_kst}/{briefing_type}/{namespace}/{content_hash}/youtube/download/{asset_slug}"
    )
    def youtube_download(
        request: Request,
        date_kst: date,
        briefing_type: str,
        namespace: str,
        content_hash: str,
        asset_slug: str,
    ) -> Response:
        try:
            asset_id, media_type, filename = _DOWNLOADS[asset_slug]
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="asset unavailable") from exc
        identity = _identity(date_kst, briefing_type, namespace, content_hash)
        actor = verify_publication_actor(request, audit_services)
        bundle = _load(reader, identity)
        asset = _manifest_asset(bundle, asset_id)
        payload = _read(reader, bundle, asset_id)
        _append_audit(
            audit_services,
            actor,
            identity,
            asset.asset_id,
            asset.checksum,
            "attachment",
        )
        return Response(
            content=payload,
            media_type=media_type,
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"'
            },
        )


def _load(
    reader: DashboardYouTubeReader,
    identity: DashboardPublicationIdentity,
) -> DashboardYouTubeBundle:
    try:
        return reader.load_youtube(identity)
    except DashboardYouTubeError as exc:
        raise _safe_error(exc) from exc


def _read(
    reader: DashboardYouTubeReader,
    bundle: DashboardYouTubeBundle,
    asset_id: str,
) -> bytes:
    try:
        return reader.read_youtube_asset_from_bundle(bundle, asset_id)
    except DashboardYouTubeError as exc:
        raise _safe_error(exc) from exc


def _manifest_asset(bundle: DashboardYouTubeBundle, asset_id: str):
    try:
        return next(
            asset for asset in bundle.manifest.assets if asset.asset_id == asset_id
        )
    except StopIteration as exc:
        raise HTTPException(status_code=404, detail="asset unavailable") from exc


def _append_audit(
    services: DashboardPublicationAuditServices,
    actor: IapIdentity,
    identity: DashboardPublicationIdentity,
    asset_id: str,
    asset_checksum: str,
    action: Literal["inline", "attachment"],
) -> None:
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
        asset_checksum=asset_checksum,
        action=action,
    )
    try:
        services.audit_store.append(event)
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="publication audit unavailable",
        ) from exc


def _identity(
    date_kst: date,
    briefing_type: str,
    namespace: str,
    content_hash: str,
) -> DashboardPublicationIdentity:
    try:
        return DashboardPublicationIdentity(
            date_kst=date_kst,
            briefing_type=briefing_type,
            namespace=namespace,
            content_hash=content_hash,
        )
    except ValidationError as exc:
        raise HTTPException(status_code=404, detail="publication not found") from exc


def _decode_text(payload: bytes) -> str:
    try:
        return payload.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=409,
            detail="YouTube review asset unavailable",
        ) from exc


def _base_path(identity: DashboardPublicationIdentity) -> str:
    return "/".join(
        (
            "/publications",
            identity.date_kst.isoformat(),
            identity.briefing_type,
            identity.namespace,
            identity.content_hash,
        )
    )


def _safe_error(error: DashboardYouTubeError) -> HTTPException:
    return HTTPException(
        status_code=_ERROR_STATUS.get(error.code, 503),
        detail="YouTube review asset unavailable",
    )
