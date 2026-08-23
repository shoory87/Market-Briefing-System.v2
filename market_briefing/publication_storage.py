from __future__ import annotations

from fnmatch import fnmatchcase
from heapq import nsmallest
import re
from pathlib import Path
from typing import Protocol, Self

from google.api_core.exceptions import (
    GoogleAPIError,
    NotFound,
    PreconditionFailed,
)

from .errors import MarketBriefingError
from .publication_models import PublicationPackage


_BUCKET_PATTERN = re.compile(r"[a-z0-9][a-z0-9._-]{1,61}[a-z0-9]")


class PublicationArtifactReader(Protocol):
    def read_bytes(self, key: str, *, max_bytes: int | None = None) -> bytes: ...

    def read_text(self, key: str) -> str: ...


class PublicationArtifactWriter(Protocol):
    def write_create_only(
        self,
        key: str,
        payload: bytes,
        content_type: str,
    ) -> None: ...


class PublicationStorageError(MarketBriefingError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


def publication_prefix(
    package: PublicationPackage,
    root_prefix: str = "publications",
) -> str:
    validate_publication_object_key(root_prefix)
    identity = package.identity
    return "/".join(
        (
            root_prefix,
            identity.date_kst.isoformat(),
            identity.briefing_type,
            identity.namespace,
            identity.content_hash,
        )
    )


def validate_publication_object_key(key: str) -> None:
    segments = key.split("/")
    if (
        not key
        or key.startswith("/")
        or key.endswith("/")
        or "\\" in key
        or ".." in segments
        or any(not segment for segment in segments)
    ):
        raise ValueError("invalid publication object key")


class LocalPublicationArtifactStore:
    def __init__(self, root: Path) -> None:
        self._root = root.resolve()

    def read_bytes(self, key: str, *, max_bytes: int | None = None) -> bytes:
        path = self._resolve(key)
        _validate_read_limit(max_bytes)
        try:
            if max_bytes is None:
                return path.read_bytes()
            with path.open("rb") as source:
                payload = source.read(max_bytes + 1)
            if len(payload) > max_bytes:
                raise PublicationStorageError("publication_artifact_too_large")
            return payload
        except FileNotFoundError as exc:
            raise PublicationStorageError(
                "missing_publication_artifact"
            ) from exc
        except OSError as exc:
            raise PublicationStorageError("publication_read_failed") from exc

    def list_keys(
        self,
        prefix: str,
        *,
        max_keys: int | None = None,
        match_glob: str | None = None,
    ) -> tuple[str, ...]:
        normalized = prefix.rstrip("/")
        path = self._resolve(normalized)
        if max_keys is not None and not 1 <= max_keys <= 10_000:
            raise ValueError("invalid publication list limit")
        if not path.exists():
            return ()
        try:
            candidates = (path,) if path.is_file() else path.rglob("*")
            def eligible_keys():
                for candidate in candidates:
                    if not candidate.is_file():
                        continue
                    resolved = candidate.resolve()
                    if self._root not in resolved.parents:
                        continue
                    key = resolved.relative_to(self._root).as_posix()
                    if match_glob is None or fnmatchcase(key, match_glob):
                        yield key

            keys = eligible_keys()
            return tuple(sorted(keys) if max_keys is None else nsmallest(max_keys, keys))
        except OSError as exc:
            raise PublicationStorageError("publication_read_failed") from exc

    def read_text(self, key: str) -> str:
        try:
            return self.read_bytes(key).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise PublicationStorageError("publication_read_failed") from exc

    def write_create_only(
        self,
        key: str,
        payload: bytes,
        content_type: str,
    ) -> None:
        del content_type
        path = self._resolve(key)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as output:
                output.write(payload)
        except FileExistsError as exc:
            raise PublicationStorageError("artifact_already_exists") from exc
        except OSError as exc:
            raise PublicationStorageError("publication_write_failed") from exc

    def _resolve(self, key: str) -> Path:
        validate_publication_object_key(key)
        path = (self._root / Path(*key.split("/"))).resolve()
        if self._root not in path.parents:
            raise ValueError("invalid publication object key")
        return path


class _Blob(Protocol):
    def download_as_bytes(
        self,
        *,
        start: int | None = None,
        end: int | None = None,
    ) -> bytes: ...

    def upload_from_string(
        self,
        payload: bytes,
        *,
        content_type: str,
        if_generation_match: int,
    ) -> None: ...


class _Bucket(Protocol):
    def blob(self, key: str) -> _Blob: ...


class _StorageClient(Protocol):
    def bucket(self, bucket_name: str) -> _Bucket: ...


class GcsPublicationArtifactReader:
    def __init__(self, client: _StorageClient, bucket_name: str) -> None:
        _validate_bucket_name(bucket_name)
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

    def read_bytes(self, key: str, *, max_bytes: int | None = None) -> bytes:
        validate_publication_object_key(key)
        _validate_read_limit(max_bytes)
        try:
            blob = self._bucket.blob(key)
            payload = (
                blob.download_as_bytes()
                if max_bytes is None
                else blob.download_as_bytes(start=0, end=max_bytes)
            )
        except NotFound as exc:
            raise PublicationStorageError(
                "missing_publication_artifact"
            ) from exc
        except GoogleAPIError as exc:
            raise PublicationStorageError("publication_read_failed") from exc
        if max_bytes is not None and len(payload) > max_bytes:
            raise PublicationStorageError("publication_artifact_too_large")
        return payload

    def read_text(self, key: str) -> str:
        try:
            return self.read_bytes(key).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise PublicationStorageError("publication_read_failed") from exc


class GcsPublicationArtifactWriter:
    def __init__(self, client: _StorageClient, bucket_name: str) -> None:
        _validate_bucket_name(bucket_name)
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

    def write_create_only(
        self,
        key: str,
        payload: bytes,
        content_type: str,
    ) -> None:
        validate_publication_object_key(key)
        try:
            self._bucket.blob(key).upload_from_string(
                payload,
                content_type=content_type,
                if_generation_match=0,
            )
        except PreconditionFailed as exc:
            raise PublicationStorageError("artifact_already_exists") from exc
        except GoogleAPIError as exc:
            raise PublicationStorageError("publication_write_failed") from exc


def _validate_bucket_name(bucket_name: str) -> None:
    if _BUCKET_PATTERN.fullmatch(bucket_name) is None:
        raise ValueError("invalid GCS bucket name")


def _validate_read_limit(max_bytes: int | None) -> None:
    if max_bytes is not None and not 1 <= max_bytes <= 64 * 1024 * 1024:
        raise ValueError("invalid publication read limit")
