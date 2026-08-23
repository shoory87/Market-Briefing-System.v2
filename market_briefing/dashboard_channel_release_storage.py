from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
import re
from typing import Protocol, Self

from google.api_core.exceptions import GoogleAPIError, PreconditionFailed

from .errors import MarketBriefingError


_BUCKET_PATTERN = re.compile(r"[a-z0-9][a-z0-9._-]{1,61}[a-z0-9]")
_RELEASE_PREFIX_PATTERN = re.compile(
    r"channel_releases/\d{4}-\d{2}-\d{2}/"
    r"(?:weekly_strategy_report|monthly_strategy_report)/"
    r"[A-Za-z0-9][A-Za-z0-9._-]{0,255}/[a-f0-9]{64}/"
)
_RELEASE_FILE_PATTERN = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-"
    r"[0-9a-f]{4}-[0-9a-f]{12}\.json"
)
_AUDIT_RECOVERY_PREFIX_PATTERN = re.compile(
    r"channel_release_audit_recovery/\d{4}-\d{2}-\d{2}/"
    r"(?:weekly_strategy_report|monthly_strategy_report)/"
    r"[A-Za-z0-9][A-Za-z0-9._-]{0,255}/[a-f0-9]{64}/"
)


class ChannelReleaseStorageError(MarketBriefingError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class ChannelReleaseStoreConflictError(ChannelReleaseStorageError):
    pass


@dataclass(frozen=True, slots=True)
class StoredChannelReleaseObject:
    object_key: str
    payload: str


class _Blob(Protocol):
    name: str

    def download_as_text(self) -> str: ...

    def upload_from_string(
        self,
        data: str,
        *,
        content_type: str,
        if_generation_match: int,
    ) -> None: ...


class _Bucket(Protocol):
    def blob(self, key: str) -> _Blob: ...

    def list_blobs(self, *, prefix: str) -> Iterable[_Blob]: ...


class _Client(Protocol):
    def bucket(self, bucket_name: str) -> _Bucket: ...


class GcsChannelReleaseStore:
    def __init__(self, client: _Client, bucket_name: str) -> None:
        if _BUCKET_PATTERN.fullmatch(bucket_name) is None:
            raise ChannelReleaseStorageError("invalid_release_bucket")
        self._bucket = client.bucket(bucket_name)

    @classmethod
    def from_default_credentials(
        cls,
        bucket_name: str,
        *,
        project_id: str | None = None,
    ) -> Self:
        from google.cloud import storage

        client = storage.Client(project=project_id) if project_id else storage.Client()
        return cls(client, bucket_name)

    def list_objects(self, prefix: str) -> tuple[StoredChannelReleaseObject, ...]:
        if _RELEASE_PREFIX_PATTERN.fullmatch(prefix) is None:
            raise ChannelReleaseStorageError("invalid_release_prefix")
        try:
            blobs = sorted(
                self._bucket.list_blobs(prefix=prefix),
                key=lambda blob: blob.name,
            )
            return tuple(
                StoredChannelReleaseObject(blob.name, blob.download_as_text())
                for blob in blobs
                if blob.name.endswith(".json")
            )
        except GoogleAPIError as exc:
            raise OSError("channel release read failed") from exc

    def create_text(self, key: str, data: str) -> None:
        prefix, separator, filename = key.rpartition("/")
        if (
            not separator
            or (
                _RELEASE_PREFIX_PATTERN.fullmatch(f"{prefix}/") is None
                and _AUDIT_RECOVERY_PREFIX_PATTERN.fullmatch(f"{prefix}/") is None
            )
            or _RELEASE_FILE_PATTERN.fullmatch(filename) is None
        ):
            raise ChannelReleaseStorageError("invalid_release_key")
        try:
            self._bucket.blob(key).upload_from_string(
                data,
                content_type="application/json",
                if_generation_match=0,
            )
        except PreconditionFailed as exc:
            raise ChannelReleaseStoreConflictError(
                "release_create_conflict"
            ) from exc
        except GoogleAPIError as exc:
            raise OSError("channel release write failed") from exc
