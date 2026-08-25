from __future__ import annotations

import hmac
import re
from dataclasses import dataclass
from typing import Final, TypeVar, final

from pydantic import BaseModel, ValidationError
from typing_extensions import override

from .strict_json import StrictJsonError, require_strict_json
from .telegram_recovery_audit_builders import (
    build_call_started_stage,
    build_event_audit_document,
    build_stage_audit_document,
)
from .telegram_recovery_audit_codec import (
    RecoveryAuditParseError,
    parse_audit_document,
    parse_audit_failure,
)
from .telegram_recovery_audit_documents import (
    AuditEventKind,
    AuditFailureCode,
    RecoveryAuditEventDocument,
    RecoveryAuditFailureDocument,
    build_failure_audit_document,
)
from .telegram_recovery_audit_repair_models import (
    AuditDocumentPoint,
    AuditFailurePoint,
    AuditRepairEvidence,
    AuditRepairIntent,
)
from .telegram_recovery_audit_rules import is_prepared_kind
from .telegram_recovery_audit_store import audit_object_key, failure_object_key
from .telegram_recovery_coordinator_store import RecoveryCoordinatorStore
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
    StorageGeneration,
)

AUDIT_REPAIR_INTENT_PREFIX: Final = "telegram_recovery_audit_repairs/v1/intents/"
AUDIT_REPAIR_CLAIM_PREFIX: Final = "telegram_recovery_audit_repairs/v1/claims/"
_AUDIT_REPAIR_INTENT_MAX_BYTES: Final = 16_384
_DIGEST: Final = re.compile(r"[0-9a-f]{64}")
_Model = TypeVar("_Model", bound=BaseModel)
_RECORD_MAX_BYTES: Final = {
    AuditRepairIntent.__name__: _AUDIT_REPAIR_INTENT_MAX_BYTES,
}


@dataclass(frozen=True, slots=True)
class AuditRepairRepositoryError(OSError):
    code: str

    @override
    def __str__(self) -> str:
        return self.code


@final
class GcsAuditRepairEvidenceReader:
    """Read only deterministic case-derived audit and failure object names."""

    def __init__(
        self,
        coordinator: RecoveryCoordinatorStore,
        client: RecoveryGcsClient,
        bucket_name: str,
    ) -> None:
        validate_bucket_name(bucket_name)
        self._coordinator = coordinator
        self._bucket = client.bucket(bucket_name)

    def read(self, case_id: CaseId) -> AuditRepairEvidence:
        catalog = self._coordinator.read_catalog().catalog
        if case_id not in tuple(item.case_id for item in catalog.cases):
            raise RecoveryStoreNotFoundError("audit_repair_case")
        stored = self._coordinator.read_case(case_id)
        audits: list[AuditDocumentPoint] = []
        failures: list[AuditFailurePoint] = []
        for event in stored.envelope.events:
            source = build_event_audit_document(event)
            point = self._read_audit(source)
            if point is not None:
                audits.append(point)
            if is_prepared_kind(source.audit_kind):
                staged = self._read_audit(build_call_started_stage(source))
                if staged is not None:
                    audits.append(staged)
            repair = self._read_audit(
                build_stage_audit_document(source, AuditEventKind.REPAIR)
            )
            if repair is not None:
                audits.append(repair)
            for code in AuditFailureCode:
                failure = self._read_failure(build_failure_audit_document(source, code))
                if failure is not None:
                    failures.append(failure)
        return AuditRepairEvidence(
            stored,
            stored.envelope.model_dump_json().encode(),
            tuple(audits),
            tuple(failures),
        )

    def _read_audit(
        self, expected: RecoveryAuditEventDocument
    ) -> AuditDocumentPoint | None:
        downloaded = _optional_download(self._bucket, audit_object_key(expected))
        if downloaded is None:
            return None
        payload, generation = downloaded
        try:
            document = parse_audit_document(payload)
        except RecoveryAuditParseError as exc:
            raise AuditRepairRepositoryError("audit_repair_evidence_corrupt") from exc
        if document != expected:
            raise AuditRepairRepositoryError("audit_repair_evidence_mismatch")
        return AuditDocumentPoint(document, generation, payload)

    def _read_failure(
        self, expected: RecoveryAuditFailureDocument
    ) -> AuditFailurePoint | None:
        downloaded = _optional_download(self._bucket, failure_object_key(expected))
        if downloaded is None:
            return None
        payload, generation = downloaded
        try:
            document = parse_audit_failure(payload)
        except RecoveryAuditParseError as exc:
            raise AuditRepairRepositoryError("audit_repair_evidence_corrupt") from exc
        if document != expected:
            raise AuditRepairRepositoryError("audit_repair_evidence_mismatch")
        return AuditFailurePoint(document, generation, payload)


@final
class GcsAuditRepairIntentRepository:
    def __init__(self, client: RecoveryGcsClient, bucket_name: str) -> None:
        validate_bucket_name(bucket_name)
        self._bucket = client.bucket(bucket_name)

    def create(self, intent: AuditRepairIntent) -> None:
        _create(
            self._bucket, _key(AUDIT_REPAIR_INTENT_PREFIX, intent.token_digest), intent
        )

    def read(self, token_digest: str) -> AuditRepairIntent | None:
        intent = _read(
            self._bucket,
            _key(AUDIT_REPAIR_INTENT_PREFIX, token_digest),
            AuditRepairIntent,
        )
        if intent is not None and not hmac.compare_digest(
            intent.token_digest, token_digest
        ):
            raise AuditRepairRepositoryError("audit_repair_intent_corrupt")
        return intent

    def claim(self, token_digest: str) -> bool:
        key = _key(AUDIT_REPAIR_CLAIM_PREFIX, token_digest)
        try:
            _ = upload_blob(
                self._bucket.blob(key),
                RecoveryGcsUploadRequest(b"{}", 0, "audit_repair_claim"),
            )
        except RecoveryStoreConflictError:
            return False
        except RecoveryStoreUnavailableError as exc:
            raise AuditRepairRepositoryError("audit_repair_claim_unavailable") from exc
        return True


def _key(prefix: str, digest: str) -> str:
    if _DIGEST.fullmatch(digest) is None:
        raise AuditRepairRepositoryError("audit_repair_identity_invalid")
    return f"{prefix}{digest}.json"


def _optional_download(
    bucket: RecoveryGcsBucket,
    key: str,
) -> tuple[bytes, StorageGeneration] | None:
    try:
        return download_blob(bucket.blob(key), "audit_repair", "audit_repair_read")
    except RecoveryStoreNotFoundError:
        return None
    except (RecoveryStoreConflictError, RecoveryStoreUnavailableError) as exc:
        raise AuditRepairRepositoryError("audit_repair_read_unavailable") from exc


def _create(bucket: RecoveryGcsBucket, key: str, model: BaseModel) -> None:
    try:
        _ = upload_blob(
            bucket.blob(key),
            RecoveryGcsUploadRequest(
                model.model_dump_json().encode(), 0, "audit_repair_create"
            ),
        )
    except (RecoveryStoreConflictError, RecoveryStoreUnavailableError) as exc:
        raise AuditRepairRepositoryError("audit_repair_create_unavailable") from exc


def _read(bucket: RecoveryGcsBucket, key: str, model: type[_Model]) -> _Model | None:
    downloaded = _optional_download(bucket, key)
    if downloaded is None:
        return None
    payload = downloaded[0]
    try:
        require_strict_json(payload, max_bytes=_RECORD_MAX_BYTES[model.__name__])
        return model.model_validate_json(payload)
    except (KeyError, StrictJsonError, ValidationError) as exc:
        raise AuditRepairRepositoryError("audit_repair_record_corrupt") from exc
