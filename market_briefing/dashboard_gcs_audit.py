from __future__ import annotations

import json
import re
from typing import Protocol, Self, assert_never

from google.api_core.exceptions import GoogleAPIError

from .dashboard_channel_release_audit import DashboardChannelReleaseAuditEvent
from .dashboard_dry_run import DryRunAuditEvent
from .dashboard_operation_audit import DashboardOperationAuditEvent
from .dashboard_publication_audit import DashboardPublicationAuditEvent
from .errors import MarketBriefingError


_BUCKET_PATTERN = re.compile(r"[a-z0-9][a-z0-9._-]{1,61}[a-z0-9]")


class DashboardGcsAuditError(MarketBriefingError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class _Blob(Protocol):
    def upload_from_string(
        self,
        data: str,
        *,
        content_type: str,
        if_generation_match: int,
    ) -> None: ...


class _Bucket(Protocol):
    def blob(self, key: str) -> _Blob: ...


class _StorageClient(Protocol):
    def bucket(self, bucket_name: str) -> _Bucket: ...


class GcsDashboardAuditStore:
    def __init__(self, client: _StorageClient, bucket_name: str) -> None:
        if _BUCKET_PATTERN.fullmatch(bucket_name) is None:
            raise DashboardGcsAuditError("invalid_audit_bucket")
        self._bucket = client.bucket(bucket_name)

    @classmethod
    def from_default_credentials(
        cls,
        bucket_name: str,
        *,
        project_id: str | None = None,
    ) -> Self:
        from google.cloud import storage

        client = (
            storage.Client(project=project_id)
            if project_id
            else storage.Client()
        )
        return cls(client, bucket_name)

    def append(
        self,
        event: (
            DryRunAuditEvent
            | DashboardChannelReleaseAuditEvent
            | DashboardOperationAuditEvent
            | DashboardPublicationAuditEvent
        ),
    ) -> None:
        key = _event_key(event)
        payload = json.dumps(
            event.model_dump(mode="json"),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        try:
            self._bucket.blob(key).upload_from_string(
                payload,
                content_type="application/json",
                if_generation_match=0,
            )
        except GoogleAPIError as exc:
            raise OSError("dashboard audit write failed") from exc

    def append_failed(self, event: DashboardChannelReleaseAuditEvent) -> None:
        self.append(event)


def _event_key(
    event: (
        DryRunAuditEvent
        | DashboardChannelReleaseAuditEvent
        | DashboardOperationAuditEvent
        | DashboardPublicationAuditEvent
    ),
) -> str:
    prefix = (
        f"dashboard_audit/{event.created_at.date().isoformat()}/"
        f"{event.request_id}/"
    )
    match event:
        case DryRunAuditEvent():
            return f"{prefix}{event.status}.json"
        case DashboardOperationAuditEvent():
            return f"{prefix}{event.sequence:02d}-{event.status}.json"
        case DashboardPublicationAuditEvent():
            return f"{prefix}publication-access.json"
        case DashboardChannelReleaseAuditEvent():
            suffix = "-failed" if event.status == "failed" else ""
            return f"{prefix}channel-release-{event.transition}{suffix}.json"
        case unreachable:
            assert_never(unreachable)
