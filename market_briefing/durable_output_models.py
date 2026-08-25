from __future__ import annotations

from typing_extensions import override
import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .errors import MarketBriefingError
from .json_types import JsonObject


class DurableOutputError(MarketBriefingError):
    """Raised when scheduled output artifacts cannot be persisted."""


@dataclass(frozen=True, slots=True)
class ObjectWriteReceipt:
    relative_path: str
    object_name: str
    generation: str
    payload: bytes
    byte_sha256: str


@dataclass(frozen=True, slots=True)
class StoredObjectEvidence:
    relative_path: str
    object_name: str
    generation: str
    payload: bytes
    byte_sha256: str


class DurableObjectEvidenceReader(Protocol):
    def read_object_evidence(self, relative_path: str) -> StoredObjectEvidence: ...


@dataclass(frozen=True, slots=True)
class DurableOutputResult:
    store_name: str
    manifest_path: Path
    manifest: JsonObject
    uploaded_objects: tuple[ObjectWriteReceipt, ...] = ()
    pinned_objects: tuple[StoredObjectEvidence, ...] = ()
    evidence_verified: bool = False
    reader: DurableObjectEvidenceReader | None = None


@dataclass(frozen=True, slots=True)
class UploadResult:
    relative_path: str
    destination_uri: str
    size_bytes: int
    status: str
    object_name: str | None = None
    generation: str | None = None
    byte_sha256: str | None = None
    error_message: str | None = None
    receipt: ObjectWriteReceipt | None = None


def exact_upload_receipt(result: UploadResult) -> ObjectWriteReceipt | None:
    receipt = result.receipt
    if receipt is None:
        return None
    if (
        result.status != "uploaded"
        or result.relative_path != receipt.relative_path
        or result.object_name != receipt.object_name
        or result.generation != receipt.generation
        or result.byte_sha256 != receipt.byte_sha256
        or result.size_bytes != len(receipt.payload)
        or not receipt.object_name
        or not receipt.generation
        or receipt.byte_sha256 != hashlib.sha256(receipt.payload).hexdigest()
    ):
        return None
    return receipt


class DurableOutputStore(DurableObjectEvidenceReader, Protocol):
    store_name: str
    namespace: str

    def upload_file(self, *, source: Path, relative_path: str) -> UploadResult: ...

    @override
    def read_object_evidence(self, relative_path: str) -> StoredObjectEvidence: ...
