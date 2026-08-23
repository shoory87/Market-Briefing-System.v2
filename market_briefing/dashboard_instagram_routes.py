from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Literal, Protocol
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from .dashboard_iap import IapIdentity
from .dashboard_instagram import (
    DashboardInstagramBundle,
    DashboardInstagramError,
)
from .dashboard_publication_audit import (
    DashboardPublicationAuditEvent,
    DashboardPublicationAuditServices,
)
from .dashboard_publication_routes import verify_publication_actor
from .dashboard_publications import DashboardPublicationIdentity


_LAYOUTS = {"4x5", "1x1", "9x16"}
_DOWNLOADS = {
    "package": (
        "instagram-package-zip",
        "application/zip",
        "instagram-package.zip",
    ),
    "caption": ("caption", "text/plain", "caption.txt"),
    "hashtags": ("hashtags", "text/plain", "hashtags.txt"),
    "alt-text": ("alt-text", "application/json", "alt-text.json"),
}
_ERROR_STATUS = {
    "instagram_not_available": 404,
    "invalid_asset_id": 404,
    "asset_not_available": 404,
    "invalid_instagram_contract": 409,
    "asset_checksum_mismatch": 409,
    "asset_read_failed": 503,
}


class DashboardInstagramReader(Protocol):
    def load_instagram(
        self, identity: DashboardPublicationIdentity
    ) -> DashboardInstagramBundle: ...

    def read_instagram_asset(
        self,
        identity: DashboardPublicationIdentity,
        asset_id: str,
    ) -> bytes: ...


def register_instagram_routes(
    app: FastAPI,
    *,
    templates: Jinja2Templates,
    reader: DashboardInstagramReader,
    audit_services: DashboardPublicationAuditServices | None,
) -> None:
    @app.get(
        "/publications/{date_kst}/{briefing_type}/{namespace}/{content_hash}/instagram",
        response_class=HTMLResponse,
    )
    def instagram_detail(
        request: Request,
        date_kst: date,
        briefing_type: str,
        namespace: str,
        content_hash: str,
    ) -> HTMLResponse:
        identity = _identity(date_kst, briefing_type, namespace, content_hash)
        actor = (
            verify_publication_actor(request, audit_services)
            if audit_services
            else None
        )
        bundle = _load(reader, identity)
        if audit_services is not None and actor is not None:
            package_asset = _manifest_asset(
                bundle,
                "instagram-package-json",
            )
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
            name="instagram_detail.html",
            context={
                "bundle": bundle,
                "publication_path": _base_path(identity),
                "active_nav": "library",
            },
        )

    @app.get(
        "/publications/{date_kst}/{briefing_type}/{namespace}/{content_hash}/instagram/card/{layout}/{sequence}"
    )
    def instagram_card(
        request: Request,
        date_kst: date,
        briefing_type: str,
        namespace: str,
        content_hash: str,
        layout: str,
        sequence: int,
    ) -> Response:
        identity = _identity(date_kst, briefing_type, namespace, content_hash)
        asset_id = _card_asset_id(layout, sequence)
        payload = _read_audited(
            request,
            reader,
            audit_services,
            identity,
            asset_id,
            "inline",
        )
        return Response(
            content=payload,
            media_type="image/png",
            headers={
                "Content-Disposition": (
                    f'inline; filename="{layout}-carousel-{sequence:02d}.png"'
                )
            },
        )

    @app.get(
        "/publications/{date_kst}/{briefing_type}/{namespace}/{content_hash}/instagram/download/{asset_slug}"
    )
    def instagram_download(
        request: Request,
        date_kst: date,
        briefing_type: str,
        namespace: str,
        content_hash: str,
        asset_slug: str,
    ) -> Response:
        identity = _identity(date_kst, briefing_type, namespace, content_hash)
        try:
            asset_id, media_type, filename = _DOWNLOADS[asset_slug]
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="asset unavailable") from exc
        payload = _read_audited(
            request,
            reader,
            audit_services,
            identity,
            asset_id,
            "attachment",
        )
        return Response(
            content=payload,
            media_type=media_type,
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"'
            },
        )

    @app.get(
        "/publications/{date_kst}/{briefing_type}/{namespace}/{content_hash}/instagram/download/card/{layout}/{sequence}"
    )
    def instagram_card_download(
        request: Request,
        date_kst: date,
        briefing_type: str,
        namespace: str,
        content_hash: str,
        layout: str,
        sequence: int,
    ) -> Response:
        identity = _identity(date_kst, briefing_type, namespace, content_hash)
        asset_id = _card_asset_id(layout, sequence)
        payload = _read_audited(
            request,
            reader,
            audit_services,
            identity,
            asset_id,
            "attachment",
        )
        return Response(
            content=payload,
            media_type="image/png",
            headers={
                "Content-Disposition": (
                    f'attachment; filename="{layout}-carousel-{sequence:02d}.png"'
                )
            },
        )


def _read_audited(
    request: Request,
    reader: DashboardInstagramReader,
    services: DashboardPublicationAuditServices | None,
    identity: DashboardPublicationIdentity,
    asset_id: str,
    action: Literal["inline", "attachment"],
) -> bytes:
    actor = verify_publication_actor(request, services) if services else None
    bundle = _load(reader, identity)
    asset = _manifest_asset(bundle, asset_id)
    try:
        payload = reader.read_instagram_asset(identity, asset_id)
    except DashboardInstagramError as exc:
        raise _safe_error(exc) from exc
    if services is not None and actor is not None:
        _append_audit(
            services,
            actor,
            identity,
            asset_id,
            asset.checksum,
            action,
        )
    return payload


def _manifest_asset(
    bundle: DashboardInstagramBundle,
    asset_id: str,
):
    try:
        return next(
            item for item in bundle.manifest.assets if item.asset_id == asset_id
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


def _load(
    reader: DashboardInstagramReader,
    identity: DashboardPublicationIdentity,
) -> DashboardInstagramBundle:
    try:
        return reader.load_instagram(identity)
    except DashboardInstagramError as exc:
        raise _safe_error(exc) from exc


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


def _card_asset_id(layout: str, sequence: int) -> str:
    if layout not in _LAYOUTS or sequence not in range(1, 6):
        raise HTTPException(status_code=404, detail="asset unavailable")
    return f"{layout}-card-{sequence:02d}"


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


def _safe_error(error: DashboardInstagramError) -> HTTPException:
    return HTTPException(
        status_code=_ERROR_STATUS.get(error.code, 503),
        detail="Instagram asset unavailable",
    )
