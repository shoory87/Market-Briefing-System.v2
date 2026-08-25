from __future__ import annotations

from typing_extensions import override
import re
from dataclasses import dataclass
from typing import ClassVar, Final, Protocol

from google.cloud.storage import Blob, Bucket, Client
from pydantic import BaseModel, ConfigDict, Field

from .telegram_recovery_identities import (
    CaseId,
    EventSequence,
    IdempotencyKeyDigest,
    OriginId,
)
from .telegram_recovery_store import (
    RecoveryCaseCatalog,
    RecoveryCatalogCase,
    RecoveryOwnerIndex,
)

_MODEL_CONFIG: Final = ConfigDict(extra="forbid", frozen=True)
_ID_PATTERN: Final = r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$"
_DIGEST_PATTERN: Final = r"^[0-9a-f]{64}$"
_PREFIX: Final = "telegram_recovery/"
_ID_RE: Final = re.compile(_ID_PATTERN)
_DIGEST_RE: Final = re.compile(_DIGEST_PATTERN)


@dataclass(frozen=True, slots=True)
class RecoveryGcsObjectNameError(ValueError):
    kind: str

    @override
    def __str__(self) -> str:
        return f"invalid recovery GCS {self.kind} object name"


class RecoveryGcsBlob(Protocol):
    @property
    def generation(self) -> int | str | None: ...

    def reload(self) -> None: ...

    def download_as_bytes(self, *, if_generation_match: int | str) -> bytes: ...

    def upload_from_string(
        self,
        data: bytes,
        *,
        content_type: str,
        if_generation_match: int | str,
    ) -> None: ...


class RecoveryGcsBucket(Protocol):
    def blob(self, key: str) -> RecoveryGcsBlob: ...


class RecoveryGcsClient(Protocol):
    def bucket(self, bucket_name: str) -> RecoveryGcsBucket: ...


class GoogleStorageBlobAdapter:
    def __init__(self, blob: Blob) -> None:
        self._blob: Blob = blob

    @property
    def generation(self) -> int | str | None:
        return self._blob.generation

    def reload(self) -> None:
        self._blob.reload()

    def download_as_bytes(self, *, if_generation_match: int | str) -> bytes:
        return self._blob.download_as_bytes(if_generation_match=if_generation_match)

    def upload_from_string(
        self,
        data: bytes,
        *,
        content_type: str,
        if_generation_match: int | str,
    ) -> None:
        self._blob.upload_from_string(
            data,
            content_type=content_type,
            if_generation_match=if_generation_match,
        )


class GoogleStorageBucketAdapter:
    def __init__(self, bucket: Bucket) -> None:
        self._bucket: Bucket = bucket

    def blob(self, key: str) -> GoogleStorageBlobAdapter:
        return GoogleStorageBlobAdapter(self._bucket.blob(key))


class GoogleStorageClientAdapter:
    def __init__(self, client: Client) -> None:
        self._client: Client = client

    def bucket(self, bucket_name: str) -> GoogleStorageBucketAdapter:
        return GoogleStorageBucketAdapter(self._client.bucket(bucket_name))


class _OwnerDocument(BaseModel):
    model_config: ClassVar[ConfigDict] = _MODEL_CONFIG

    idempotency_key_digest: IdempotencyKeyDigest = Field(pattern=_DIGEST_PATTERN)
    case_id: CaseId = Field(pattern=_ID_PATTERN)
    origin_id: OriginId = Field(pattern=_ID_PATTERN)


class _CatalogCaseDocument(BaseModel):
    model_config: ClassVar[ConfigDict] = _MODEL_CONFIG

    case_id: CaseId = Field(pattern=_ID_PATTERN)


class _CatalogDocument(BaseModel):
    model_config: ClassVar[ConfigDict] = _MODEL_CONFIG

    cases: tuple[_CatalogCaseDocument, ...]


class RecoveryGcsObjectPaths:
    """Construct allowlisted exact recovery object names."""

    @staticmethod
    def catalog() -> str:
        return f"{_PREFIX}catalog.json"

    @staticmethod
    def case(case_id: CaseId) -> str:
        RecoveryGcsObjectPaths._require_case_id(case_id)
        return f"{_PREFIX}cases/{case_id}.json"

    @staticmethod
    def owner(digest: IdempotencyKeyDigest) -> str:
        if _DIGEST_RE.fullmatch(str(digest)) is None:
            raise RecoveryGcsObjectNameError("owner")
        return f"{_PREFIX}owners/{digest}.json"

    @staticmethod
    def event(case_id: CaseId, sequence: EventSequence) -> str:
        RecoveryGcsObjectPaths._require_case_id(case_id)
        if int(sequence) < 1:
            raise RecoveryGcsObjectNameError("event")
        return f"{_PREFIX}cases/{case_id}/events/{int(sequence):08d}.json"

    @staticmethod
    def _require_case_id(case_id: CaseId) -> None:
        if _ID_RE.fullmatch(str(case_id)) is None:
            raise RecoveryGcsObjectNameError("case")


class RecoveryGcsDocumentCodec:
    """Serialize the non-Pydantic recovery store values at the cloud boundary."""

    @staticmethod
    def encode_owner(owner: RecoveryOwnerIndex) -> bytes:
        return (
            _OwnerDocument(
                idempotency_key_digest=owner.idempotency_key_digest,
                case_id=owner.case_id,
                origin_id=owner.origin_id,
            )
            .model_dump_json()
            .encode()
        )

    @staticmethod
    def decode_owner(payload: bytes) -> RecoveryOwnerIndex:
        owner = _OwnerDocument.model_validate_json(payload)
        return RecoveryOwnerIndex(
            owner.idempotency_key_digest,
            owner.case_id,
            owner.origin_id,
        )

    @staticmethod
    def encode_catalog(catalog: RecoveryCaseCatalog) -> bytes:
        return (
            _CatalogDocument(
                cases=tuple(
                    _CatalogCaseDocument(case_id=item.case_id) for item in catalog.cases
                )
            )
            .model_dump_json()
            .encode()
        )

    @staticmethod
    def decode_catalog(payload: bytes) -> RecoveryCaseCatalog:
        document = _CatalogDocument.model_validate_json(payload)
        return RecoveryCaseCatalog(
            tuple(RecoveryCatalogCase(item.case_id) for item in document.cases)
        )
