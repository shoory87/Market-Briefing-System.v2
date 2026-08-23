from __future__ import annotations

from collections.abc import Iterable
import re
from typing import Protocol, Self

from google.api_core.exceptions import GoogleAPIError


_BUCKET_PATTERN = re.compile(r"[a-z0-9][a-z0-9._-]{1,61}[a-z0-9]")


class _Blob(Protocol):
    @property
    def name(self) -> str: ...

    def download_as_text(self, encoding: str = "utf-8") -> str: ...

    def download_as_bytes(
        self,
        *,
        start: int | None = None,
        end: int | None = None,
    ) -> bytes: ...


class _Bucket(Protocol):
    def blob(self, key: str) -> _Blob: ...


class _StorageClient(Protocol):
    def list_blobs(
        self,
        bucket_name: str,
        *,
        prefix: str,
        max_results: int | None = None,
        match_glob: str | None = None,
    ) -> Iterable[_Blob]: ...

    def bucket(self, bucket_name: str) -> _Bucket: ...


class GcsDashboardArtifactStore:
    def __init__(self, client: _StorageClient, bucket_name: str) -> None:
        if _BUCKET_PATTERN.fullmatch(bucket_name) is None:
            raise ValueError("invalid GCS bucket name")
        self._client = client
        self._bucket_name = bucket_name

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

    def list_keys(
        self,
        prefix: str,
        *,
        max_keys: int | None = None,
        match_glob: str | None = None,
    ) -> tuple[str, ...]:
        _validate_object_key(prefix)
        if max_keys is not None and not 1 <= max_keys <= 10_000:
            raise ValueError("invalid GCS list limit")
        try:
            return tuple(
                blob.name
                for blob in self._client.list_blobs(
                    self._bucket_name,
                    prefix=prefix,
                    max_results=max_keys,
                    match_glob=match_glob,
                )
            )
        except GoogleAPIError as exc:
            raise OSError("dashboard artifact read failed") from exc

    def read_text(self, key: str) -> str:
        _validate_object_key(key)
        try:
            blob = self._client.bucket(self._bucket_name).blob(key)
            return blob.download_as_text(encoding="utf-8")
        except GoogleAPIError as exc:
            raise OSError("dashboard artifact read failed") from exc

    def read_bytes(self, key: str, *, max_bytes: int | None = None) -> bytes:
        _validate_object_key(key)
        if max_bytes is not None and not 1 <= max_bytes <= 64 * 1024 * 1024:
            raise ValueError("invalid GCS byte limit")
        try:
            blob = self._client.bucket(self._bucket_name).blob(key)
            payload = (
                blob.download_as_bytes()
                if max_bytes is None
                else blob.download_as_bytes(start=0, end=max_bytes)
            )
        except GoogleAPIError as exc:
            raise OSError("dashboard artifact read failed") from exc
        if max_bytes is not None and len(payload) > max_bytes:
            raise OSError("dashboard artifact exceeds read limit")
        return payload


def _validate_object_key(key: str) -> None:
    segments = key.split("/")
    if not key or key.startswith("/") or "\\" in key or ".." in segments:
        raise ValueError("invalid GCS object key")
