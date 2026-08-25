from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum, unique
from typing import Final, Protocol, final

from typing_extensions import override

from .telegram_recovery_audit_codec import (
    RecoveryAuditParseError,
    parse_audit_document,
    serialize_audit_document,
    serialize_audit_failure,
)
from .telegram_recovery_audit_models import (
    AuditFailureCode,
    RecoveryAuditEventDocument,
    RecoveryAuditFailureDocument,
    build_failure_audit_document,
)
from .telegram_recovery_gcs_boundary import (
    RecoveryGcsUploadRequest,
    download_blob,
    upload_blob,
    validate_bucket_name,
)
from .telegram_recovery_gcs_documents import RecoveryGcsBucket, RecoveryGcsClient
from .telegram_recovery_identities import CaseId
from .telegram_recovery_store import (
    RecoveryStoreConflictError,
    RecoveryStoreNotFoundError,
    RecoveryStoreUnavailableError,
)

_AUDIT_PREFIX: Final = "telegram_recovery_audit/v1/cases/"
_FAILURE_PREFIX: Final = "telegram_recovery_audit_recovery/v1/cases/"
_ID_RE: Final = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_DIGEST_RE: Final = re.compile(r"^[0-9a-f]{64}$")


@unique
class _CreateResult(StrEnum):
    CREATED = "CREATED"
    CONFLICT = "CONFLICT"
    UNAVAILABLE = "UNAVAILABLE"


@unique
class RecoveryAuditPersistenceStatus(StrEnum):
    RECORDED = "RECORDED"
    ALREADY_RECORDED = "ALREADY_RECORDED"
    FAILURE_RECORDED = "FAILURE_RECORDED"


@dataclass(frozen=True, slots=True)
class RecoveryAuditStoreConflictError(OSError):
    code: str

    @override
    def __str__(self) -> str:
        return self.code


@dataclass(frozen=True, slots=True)
class RecoveryAuditStoreUnavailableError(OSError):
    code: str

    @override
    def __str__(self) -> str:
        return self.code


class RecoveryAuditStore(Protocol):
    def create(self, document: RecoveryAuditEventDocument) -> None: ...

    def read(
        self,
        case_id: CaseId,
        audit_event_id: str,
    ) -> RecoveryAuditEventDocument: ...

    def create_failure(self, document: RecoveryAuditFailureDocument) -> None: ...


@final
class GcsRecoveryAuditStore:
    """Create-only audit documents with exact point reads."""

    def __init__(self, client: RecoveryGcsClient, bucket_name: str) -> None:
        validate_bucket_name(bucket_name)
        self._bucket: RecoveryGcsBucket = client.bucket(bucket_name)

    def create(self, document: RecoveryAuditEventDocument) -> None:
        payload = _event_payload(document)
        if payload is None:
            raise RecoveryAuditStoreUnavailableError("audit_create_invalid") from None
        self._create(audit_object_key(document), payload)

    def read(
        self,
        case_id: CaseId,
        audit_event_id: str,
    ) -> RecoveryAuditEventDocument:
        payload = self._read_payload(_audit_key(case_id, audit_event_id))
        if payload is None:
            raise RecoveryAuditStoreUnavailableError("audit_read_unavailable") from None
        document = _parsed_document(payload)
        if document is None:
            raise RecoveryAuditStoreUnavailableError("audit_read_unavailable") from None
        return document

    def create_failure(self, document: RecoveryAuditFailureDocument) -> None:
        payload = _failure_payload(document)
        if payload is None:
            raise RecoveryAuditStoreUnavailableError("audit_failure_invalid") from None
        self._create(failure_object_key(document), payload)

    def _read_payload(self, key: str) -> bytes | None:
        try:
            payload, _ = download_blob(self._bucket.blob(key), "audit", "audit_read")
        except (
            RecoveryStoreConflictError,
            RecoveryStoreNotFoundError,
            RecoveryStoreUnavailableError,
        ):
            return None
        return payload

    def _create(self, key: str, payload: bytes) -> None:
        result = self._upload(key, payload)
        failures: dict[
            _CreateResult,
            RecoveryAuditStoreConflictError | RecoveryAuditStoreUnavailableError,
        ] = {
            _CreateResult.CONFLICT: RecoveryAuditStoreConflictError(
                "audit_create_conflict"
            ),
            _CreateResult.UNAVAILABLE: RecoveryAuditStoreUnavailableError(
                "audit_create_unavailable"
            ),
        }
        failure = failures.get(result)
        if failure is not None:
            raise failure from None

    def _upload(self, key: str, payload: bytes) -> _CreateResult:
        try:
            _ = upload_blob(
                self._bucket.blob(key),
                RecoveryGcsUploadRequest(payload, 0, "audit_create"),
            )
        except RecoveryStoreConflictError:
            return _CreateResult.CONFLICT
        except RecoveryStoreUnavailableError:
            return _CreateResult.UNAVAILABLE
        return _CreateResult.CREATED


def _parsed_document(payload: bytes) -> RecoveryAuditEventDocument | None:
    try:
        return parse_audit_document(payload)
    except RecoveryAuditParseError:
        return None


def _event_payload(document: RecoveryAuditEventDocument) -> bytes | None:
    try:
        return serialize_audit_document(document)
    except RecoveryAuditParseError:
        return None


def _failure_payload(document: RecoveryAuditFailureDocument) -> bytes | None:
    try:
        return serialize_audit_failure(document)
    except RecoveryAuditParseError:
        return None


def persist_recovery_audit(
    store: RecoveryAuditStore,
    document: RecoveryAuditEventDocument,
) -> RecoveryAuditPersistenceStatus:
    try:
        store.create(document)
    except RecoveryAuditStoreConflictError:
        try:
            existing = store.read(document.case_id, document.audit_event_id)
        except RecoveryAuditStoreUnavailableError:
            _record_failure(store, document, AuditFailureCode.APPEND_CONFLICT)
            return RecoveryAuditPersistenceStatus.FAILURE_RECORDED
        if existing == document:
            return RecoveryAuditPersistenceStatus.ALREADY_RECORDED
        _record_failure(store, document, AuditFailureCode.APPEND_CONFLICT)
        return RecoveryAuditPersistenceStatus.FAILURE_RECORDED
    except RecoveryAuditStoreUnavailableError:
        _record_failure(store, document, AuditFailureCode.STORE_OUTAGE)
        return RecoveryAuditPersistenceStatus.FAILURE_RECORDED
    return RecoveryAuditPersistenceStatus.RECORDED


def _record_failure(
    store: RecoveryAuditStore,
    document: RecoveryAuditEventDocument,
    code: AuditFailureCode,
) -> None:
    store.create_failure(build_failure_audit_document(document, code))


def audit_object_key(document: RecoveryAuditEventDocument) -> str:
    return _audit_key(document.case_id, document.audit_event_id)


def failure_object_key(document: RecoveryAuditFailureDocument) -> str:
    _require_identity(document.case_id, document.failure_id)
    return f"{_FAILURE_PREFIX}{document.case_id}/{document.failure_id}.json"


def _audit_key(case_id: CaseId, audit_event_id: str) -> str:
    _require_identity(case_id, audit_event_id)
    return f"{_AUDIT_PREFIX}{case_id}/events/{audit_event_id}.json"


def _require_identity(case_id: CaseId, digest: str) -> None:
    if _ID_RE.fullmatch(str(case_id)) is None or _DIGEST_RE.fullmatch(digest) is None:
        raise RecoveryAuditStoreUnavailableError("audit_object_name_invalid")
