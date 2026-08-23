from __future__ import annotations

from fastapi import Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from .dashboard_channel_release_confirmation import ChannelReleaseIntent
from .dashboard_publication_routes import (
    DashboardPublicationReader,
    RELEASE_CHANNEL_LABELS,
    RELEASE_STATE_LABELS,
    RELEASE_TRANSITION_LABELS,
    instagram_is_available,
)
from .dashboard_publications import DashboardPublication


def render_release_confirmation(
    request: Request,
    templates: Jinja2Templates,
    reader: DashboardPublicationReader,
    briefing_labels: dict[str, str],
    publication: DashboardPublication,
    confirmation: ChannelReleaseIntent,
    token: str,
) -> HTMLResponse:
    return templates.TemplateResponse(
        request=request,
        name="publication_detail.html",
        context={
            "publication": publication,
            "publication_path": publication_url(publication),
            "briefing_label": briefing_labels.get(
                publication.identity.briefing_type,
                publication.identity.briefing_type,
            ),
            "publication_status_label": publication.status,
            "instagram_available": instagram_is_available(
                reader, publication.identity
            ),
            "release_enabled": True,
            "release_confirmation": confirmation,
            "release_confirmation_token": token,
            "release_transition_labels": RELEASE_TRANSITION_LABELS,
            "release_state_labels": RELEASE_STATE_LABELS,
            "release_channel_labels": RELEASE_CHANNEL_LABELS,
            "active_nav": "library",
        },
    )


def safe_release_status(
    request: Request,
    templates: Jinja2Templates,
    status: int,
) -> HTMLResponse:
    return templates.TemplateResponse(
        request=request,
        name="error.html",
        context={"active_nav": "library"},
        status_code=status,
    )


def publication_url(publication: DashboardPublication) -> str:
    identity = publication.identity
    return "/".join(
        (
            "/publications",
            identity.date_kst.isoformat(),
            identity.briefing_type,
            identity.namespace,
            identity.content_hash,
        )
    )
