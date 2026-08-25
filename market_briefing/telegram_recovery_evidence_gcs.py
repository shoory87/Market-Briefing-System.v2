from __future__ import annotations

from typing_extensions import override
import hashlib
import hmac
import json
import re
from dataclasses import dataclass
from typing import ClassVar, Final, Literal, Protocol, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .telegram_recovery_gcs_boundary import (
    RecoveryGcsUploadRequest,
    download_blob,
    upload_blob,
    validate_bucket_name,
)
from .telegram_recovery_gcs_documents import RecoveryGcsBucket, RecoveryGcsClient
from .telegram_recovery_identities import CaseId, OriginId
from .telegram_recovery_identity_inputs import PinnedObject
from .telegram_recovery_preview_evidence import RecoveryArtifact
from .telegram_recovery_store import (
    RecoveryStoreConflictError,
    RecoveryStoreNotFoundError,
    RecoveryStoreUnavailableError,
)

PIN_DOCUMENT_PREFIX: Final = "telegram_recovery_evidence/v1/cases/"
_REQUIRED_SCHEDULED: Final = frozenset(
    (
        "final_briefing.json",
        "structured_briefing.json",
        "quality_review.json",
        "analyst_review.json",
        "telegram_send_manifest.json",
        "scheduled_job_run_manifest.json",
        "durable_output_manifest.json",
    )
)
_ID_PATTERN: Final = r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$"
_DIGEST_PATTERN: Final = r"^[0-9a-f]{64}$"
_ID_RE: Final = re.compile(_ID_PATTERN)


class RecoveryPinDocument(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["telegram_recovery_pins.v1"]
    case_id: CaseId = Field(pattern=_ID_PATTERN)
    origin_id: OriginId = Field(pattern=_ID_PATTERN)
    scheduled_objects: tuple[PinnedObject, ...] = Field(min_length=7, max_length=7)
    versioned_idempotency: PinnedObject
    document_digest: str = Field(pattern=_DIGEST_PATTERN)

    @model_validator(mode="after")
    def verify_contract(self) -> Self:
        pins = self.pins()
        names = tuple(pin.object_name for pin in pins)
        scheduled_names = frozenset(
            pin.object_name.rsplit("/", maxsplit=1)[-1]
            for pin in self.scheduled_objects
        )
        if (
            len(names) != len(set(names))
            or scheduled_names != _REQUIRED_SCHEDULED
            or self.versioned_idempotency.object_name.startswith("scheduled_outputs/")
            or not hmac.compare_digest(
                self.document_digest,
                _document_digest(
                    self.case_id,
                    self.origin_id,
                    self.scheduled_objects,
                    self.versioned_idempotency,
                ),
            )
        ):
            raise RecoveryEvidenceError("pin_document_corrupt")
        return self

    def pins(self) -> tuple[PinnedObject, ...]:
        return tuple(
            sorted(
                (*self.scheduled_objects, self.versioned_idempotency),
                key=lambda pin: pin.object_name,
            )
        )


@dataclass(frozen=True, slots=True)
class RecoveryEvidenceError(OSError):
    code: str

    @override
    def __str__(self) -> str:
        return self.code


class RecoveryPinDocumentWriter(Protocol):
    def create(self, document: RecoveryPinDocument) -> None: ...


class GcsRecoveryPinDocumentWriter:
    """Create exactly one immutable pin document before recovery case creation."""

    def __init__(self, client: RecoveryGcsClient, bucket_name: str) -> None:
        validate_bucket_name(bucket_name)
        self._bucket: RecoveryGcsBucket = client.bucket(bucket_name)

    def create(self, document: RecoveryPinDocument) -> None:
        try:
            _ = upload_blob(
                self._bucket.blob(pin_document_object_key(document.case_id)),
                RecoveryGcsUploadRequest(
                    document.model_dump_json().encode("utf-8"),
                    0,
                    "pin_document_create",
                ),
            )
        except RecoveryStoreConflictError:
            failure = RecoveryEvidenceError("pin_document_exists")
        except RecoveryStoreUnavailableError:
            failure = RecoveryEvidenceError("pin_document_unavailable")
        else:
            return
        raise failure from None


class GcsRecoveryEvidencePointReader:
    """Read one case-addressed pin document and its exact immutable objects."""

    def __init__(self, client: RecoveryGcsClient, bucket_name: str) -> None:
        validate_bucket_name(bucket_name)
        self._bucket: RecoveryGcsBucket = client.bucket(bucket_name)

    def read_pins(
        self,
        case_id: CaseId,
        origin_id: OriginId,
    ) -> tuple[PinnedObject, ...]:
        try:
            payload, _ = download_blob(
                self._bucket.blob(pin_document_object_key(case_id)),
                "pin_document",
                "pin_document_read",
            )
        except RecoveryStoreNotFoundError:
            failure = RecoveryEvidenceError("pin_document_not_found")
        except (RecoveryStoreConflictError, RecoveryStoreUnavailableError):
            failure = RecoveryEvidenceError("pin_document_unavailable")
        else:
            try:
                document = RecoveryPinDocument.model_validate_json(payload)
            except (ValidationError, RecoveryEvidenceError):
                corrupt = RecoveryEvidenceError("pin_document_corrupt")
            else:
                if document.case_id == case_id and document.origin_id == origin_id:
                    return document.pins()
                corrupt = RecoveryEvidenceError("pin_document_identity_mismatch")
            raise corrupt from None
        raise failure from None

    def read_exact(self, object_name: str) -> RecoveryArtifact:
        _require_exact_object_name(object_name)
        try:
            payload, generation = download_blob(
                self._bucket.blob(object_name),
                "pinned_object",
                "pinned_object_read",
            )
        except RecoveryStoreNotFoundError:
            failure = RecoveryEvidenceError("pinned_object_not_found")
        except (RecoveryStoreConflictError, RecoveryStoreUnavailableError):
            failure = RecoveryEvidenceError("pinned_object_unavailable")
        else:
            return RecoveryArtifact(object_name, generation, payload)
        raise failure from None


def build_pin_document(
    case_id: CaseId,
    origin_id: OriginId,
    pins: tuple[PinnedObject, ...],
) -> RecoveryPinDocument:
    scheduled = tuple(
        sorted(
            (
                pin
                for pin in pins
                if pin.object_name.rsplit("/", maxsplit=1)[-1] in _REQUIRED_SCHEDULED
            ),
            key=lambda pin: pin.object_name,
        )
    )
    idempotency = tuple(
        pin
        for pin in pins
        if pin not in scheduled and pin.object_name.endswith(".json")
    )
    if len(idempotency) != 1:
        raise RecoveryEvidenceError("pin_document_inputs_invalid")
    digest = _document_digest(case_id, origin_id, scheduled, idempotency[0])
    return RecoveryPinDocument(
        schema_version="telegram_recovery_pins.v1",
        case_id=case_id,
        origin_id=origin_id,
        scheduled_objects=scheduled,
        versioned_idempotency=idempotency[0],
        document_digest=digest,
    )


def pin_document_object_key(case_id: CaseId) -> str:
    if _ID_RE.fullmatch(str(case_id)) is None:
        raise RecoveryEvidenceError("pin_document_case_invalid")
    digest = hashlib.sha256(str(case_id).encode("utf-8")).hexdigest()
    return f"{PIN_DOCUMENT_PREFIX}{digest}.json"


def _document_digest(
    case_id: CaseId,
    origin_id: OriginId,
    scheduled: tuple[PinnedObject, ...],
    idempotency: PinnedObject,
) -> str:
    value = {
        "case_id": case_id,
        "origin_id": origin_id,
        "scheduled_objects": [pin.model_dump(mode="json") for pin in scheduled],
        "schema_version": "telegram_recovery_pins.v1",
        "versioned_idempotency": idempotency.model_dump(mode="json"),
    }
    encoded = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _require_exact_object_name(object_name: str) -> None:
    segments = object_name.split("/")
    if (
        not object_name
        or object_name.startswith("/")
        or "\\" in object_name
        or "\x00" in object_name
        or any(segment in {"", ".", ".."} for segment in segments)
    ):
        raise RecoveryEvidenceError("pinned_object_name_invalid")
