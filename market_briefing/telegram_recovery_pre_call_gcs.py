from __future__ import annotations

from typing import TypeAlias, TypeVar, final

from pydantic import BaseModel, ValidationError

from .telegram_recovery_audit import (
    RecoveryPreCallAuditError,
    RecoveryPreCallAuditEvent,
    RecoveryTargetCheckPassed,
    RecoveryTargetCheckStarted,
    RecoveryTransportCallStarted,
)
from .telegram_recovery_gcs_boundary import (
    RecoveryGcsUploadRequest,
    download_blob,
    upload_blob,
)
from .telegram_recovery_gcs_documents import RecoveryGcsClient
from .telegram_recovery_identities import CaseId
from .telegram_recovery_store import (
    RecoveryStoreConflictError,
    RecoveryStoreNotFoundError,
    RecoveryStoreUnavailableError,
)

_AuditRecord: TypeAlias = (
    RecoveryPreCallAuditEvent
    | RecoveryTargetCheckStarted
    | RecoveryTargetCheckPassed
    | RecoveryTransportCallStarted
)
_RecordT = TypeVar("_RecordT", bound=BaseModel)
_PREFIX = "telegram_recovery_pre_call/v1/"


@final
class GcsRecoveryPreCallAuditStore:
    """Persist exact call authority and restart-safe target poison records."""

    def __init__(self, client: RecoveryGcsClient, bucket_name: str) -> None:
        self._bucket = client.bucket(bucket_name)

    def append_pre_call(self, event: RecoveryPreCallAuditEvent) -> None:
        self._create(f"pre-call/{event.audit_id}.json", event)

    def append_target_check_started(
        self,
        record: RecoveryTargetCheckStarted,
    ) -> None:
        self._create(f"target-started/{record.check_id}.json", record)
        self._write_case_pointer(record)

    def read_target_check_started(
        self,
        check_id: str,
    ) -> RecoveryTargetCheckStarted | None:
        return self._read_optional(
            f"target-started/{check_id}.json",
            RecoveryTargetCheckStarted,
        )

    def append_target_check_passed(
        self,
        record: RecoveryTargetCheckPassed,
    ) -> None:
        self._create(f"target-passed/{record.check_id}.json", record)

    def read_target_check_passed(
        self,
        check_id: str,
    ) -> RecoveryTargetCheckPassed | None:
        return self._read_optional(
            f"target-passed/{check_id}.json",
            RecoveryTargetCheckPassed,
        )

    def read_incomplete_target_check(
        self,
        case_id: CaseId,
    ) -> RecoveryTargetCheckStarted | None:
        started = self._read_optional(
            f"cases/{case_id}/current-target-check.json",
            RecoveryTargetCheckStarted,
        )
        if started is None:
            return None
        passed = self.read_target_check_passed(started.check_id)
        return None if _target_check_matches(started, passed) else started

    def append_transport_call_started(
        self,
        record: RecoveryTransportCallStarted,
    ) -> None:
        self._create(f"transport-started/{record.call_id}.json", record)

    def read_transport_call_started(
        self,
        call_id: str,
    ) -> RecoveryTransportCallStarted | None:
        return self._read_optional(
            f"transport-started/{call_id}.json",
            RecoveryTransportCallStarted,
        )

    def _create(self, relative_key: str, record: _AuditRecord) -> None:
        key = _PREFIX + relative_key
        try:
            _ = upload_blob(
                self._bucket.blob(key),
                RecoveryGcsUploadRequest(
                    record.model_dump_json().encode("utf-8"),
                    0,
                    "pre_call_audit_create",
                ),
            )
        except RecoveryStoreConflictError:
            existing = self._read_required(key, type(record))
            if existing != record:
                raise RecoveryPreCallAuditError("pre_call_audit_conflict") from None
        except RecoveryStoreUnavailableError:
            raise RecoveryPreCallAuditError("pre_call_audit_unavailable") from None

    def _write_case_pointer(self, record: RecoveryTargetCheckStarted) -> None:
        key = _PREFIX + f"cases/{record.case_id}/current-target-check.json"
        try:
            _, generation = download_blob(
                self._bucket.blob(key),
                "target_check_pointer",
                "target_check_pointer_read",
            )
        except RecoveryStoreNotFoundError:
            generation: int | str = 0
        try:
            _ = upload_blob(
                self._bucket.blob(key),
                RecoveryGcsUploadRequest(
                    record.model_dump_json().encode("utf-8"),
                    generation,
                    "target_check_pointer",
                ),
            )
        except (RecoveryStoreConflictError, RecoveryStoreUnavailableError):
            raise RecoveryPreCallAuditError(
                "target_check_pointer_unavailable"
            ) from None

    def _read_optional(
        self,
        relative_key: str,
        record_type: type[_RecordT],
    ) -> _RecordT | None:
        key = _PREFIX + relative_key
        try:
            return self._read_required(key, record_type)
        except RecoveryStoreNotFoundError:
            return None

    def _read_required(
        self,
        key: str,
        record_type: type[_RecordT],
    ) -> _RecordT:
        try:
            payload, _ = download_blob(
                self._bucket.blob(key),
                "pre_call_audit",
                "pre_call_audit_read",
            )
            return record_type.model_validate_json(payload)
        except ValidationError:
            raise RecoveryPreCallAuditError("pre_call_audit_corrupt") from None
        except RecoveryStoreUnavailableError:
            raise RecoveryPreCallAuditError("pre_call_audit_unavailable") from None


def _target_check_matches(
    started: RecoveryTargetCheckStarted,
    passed: RecoveryTargetCheckPassed | None,
) -> bool:
    return (
        passed is not None
        and passed.check_id == started.check_id
        and passed.case_id == started.case_id
        and passed.origin_id == started.origin_id
        and passed.confirmation_digest == started.confirmation_digest
        and passed.logical_revision == started.logical_revision
        and passed.expected_target_fingerprint == started.expected_target_fingerprint
        and passed.observed_target_fingerprint == started.expected_target_fingerprint
        and passed.request_id == started.request_id
        and passed.plan_digest == started.plan_digest
    )
