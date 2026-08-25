from __future__ import annotations

from typing_extensions import override
import re
from dataclasses import dataclass
from ipaddress import ip_address
from typing import Final

from google.api_core.exceptions import GoogleAPIError, NotFound, PreconditionFailed

from .telegram_recovery_gcs_documents import RecoveryGcsBlob
from .telegram_recovery_store import (
    RecoveryStoreConflictError,
    RecoveryStoreNotFoundError,
    RecoveryStoreUnavailableError,
    StorageGeneration,
)

_BUCKET_CHARACTERS: Final = re.compile(r"[a-z0-9][a-z0-9._-]*[a-z0-9]")
_BUCKET_FORBIDDEN_ADJACENCY: Final = ("..", ".-", "-.")


@dataclass(frozen=True, slots=True)
class RecoveryGcsConfigurationError(ValueError):
    field: str

    @override
    def __str__(self) -> str:
        return f"invalid recovery GCS {self.field}"


@dataclass(frozen=True, slots=True)
class RecoveryGcsUploadRequest:
    payload: bytes
    expected_generation: int | str
    conflict_resource: str


def validate_bucket_name(bucket_name: str) -> None:
    maximum_length = 222 if "." in bucket_name else 63
    components = bucket_name.split(".")
    if (
        not 3 <= len(bucket_name) <= maximum_length
        or _BUCKET_CHARACTERS.fullmatch(bucket_name) is None
        or any(fragment in bucket_name for fragment in _BUCKET_FORBIDDEN_ADJACENCY)
        or any(not 1 <= len(component) <= 63 for component in components)
        or _is_ip_literal(bucket_name)
    ):
        raise RecoveryGcsConfigurationError("bucket")


def download_blob(
    blob: RecoveryGcsBlob,
    missing_resource: str,
    operation: str,
) -> tuple[bytes, StorageGeneration]:
    try:
        blob.reload()
        opaque_generation = blob.generation
        if opaque_generation is None:
            raise RecoveryStoreUnavailableError(operation)
        payload = blob.download_as_bytes(if_generation_match=opaque_generation)
        return payload, StorageGeneration(str(opaque_generation))
    except NotFound:
        failure: (
            RecoveryStoreNotFoundError
            | RecoveryStoreConflictError
            | RecoveryStoreUnavailableError
        ) = RecoveryStoreNotFoundError(missing_resource)
    except PreconditionFailed:
        failure = RecoveryStoreConflictError(operation)
    except GoogleAPIError:
        failure = RecoveryStoreUnavailableError(operation)
    raise failure from None


def upload_blob(
    blob: RecoveryGcsBlob,
    request: RecoveryGcsUploadRequest,
) -> StorageGeneration:
    try:
        blob.upload_from_string(
            request.payload,
            content_type="application/json",
            if_generation_match=request.expected_generation,
        )
        generation = blob.generation
        if generation is None:
            raise RecoveryStoreUnavailableError(request.conflict_resource)
        return StorageGeneration(str(generation))
    except PreconditionFailed:
        failure: RecoveryStoreConflictError | RecoveryStoreUnavailableError = (
            RecoveryStoreConflictError(request.conflict_resource)
        )
    except GoogleAPIError:
        failure = RecoveryStoreUnavailableError(request.conflict_resource)
    raise failure from None


def _is_ip_literal(bucket_name: str) -> bool:
    try:
        _ = ip_address(bucket_name)
    except ValueError:
        return False
    return True
