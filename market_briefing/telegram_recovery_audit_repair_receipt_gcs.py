from __future__ import annotations

import hmac
import re
from typing import Final, final

from pydantic import ValidationError

from .strict_json import StrictJsonError, require_strict_json
from .telegram_recovery_audit_repair_gcs import AuditRepairRepositoryError
from .telegram_recovery_audit_repair_models import (
    AuditRepairReceipt,
    AuditRepairReceiptPoint,
)
from .telegram_recovery_audit_repair_receipt import (
    serialize_audit_repair_receipt,
)
from .telegram_recovery_gcs_boundary import (
    RecoveryGcsUploadRequest,
    download_blob,
    upload_blob,
    validate_bucket_name,
)
from .telegram_recovery_gcs_documents import RecoveryGcsClient
from .telegram_recovery_store import (
    RecoveryStoreConflictError,
    RecoveryStoreNotFoundError,
    RecoveryStoreUnavailableError,
)

AUDIT_REPAIR_RECEIPT_PREFIX: Final = (
    "telegram_recovery_audit_repair_receipts/v1/receipts/"
)
_RECEIPT_GENERATION_MAX_BYTES: Final = 2 * 256 * 4
_RECEIPT_FIXED_FIELDS_MAX_BYTES: Final = 2_048
_RECEIPT_CANONICAL_MAX_BYTES: Final = (
    _RECEIPT_GENERATION_MAX_BYTES + _RECEIPT_FIXED_FIELDS_MAX_BYTES
)
AUDIT_REPAIR_RECEIPT_MAX_BYTES: Final = 2 * _RECEIPT_CANONICAL_MAX_BYTES
_DIGEST: Final = re.compile(r"[0-9a-f]{64}")


@final
class GcsAuditRepairReceiptStore:
    """Create and point-read immutable canonical repair receipt bytes."""

    def __init__(self, client: RecoveryGcsClient, bucket_name: str) -> None:
        validate_bucket_name(bucket_name)
        self._bucket = client.bucket(bucket_name)

    def create(self, receipt: AuditRepairReceipt) -> None:
        try:
            _ = upload_blob(
                self._bucket.blob(_key(receipt.receipt_id)),
                RecoveryGcsUploadRequest(
                    serialize_audit_repair_receipt(receipt),
                    0,
                    "audit_repair_create",
                ),
            )
        except (RecoveryStoreConflictError, RecoveryStoreUnavailableError) as exc:
            raise AuditRepairRepositoryError("audit_repair_create_unavailable") from exc

    def read(self, receipt_id: str) -> AuditRepairReceiptPoint | None:
        try:
            payload, generation = download_blob(
                self._bucket.blob(_key(receipt_id)),
                "audit_repair",
                "audit_repair_read",
            )
        except RecoveryStoreNotFoundError:
            return None
        except (RecoveryStoreConflictError, RecoveryStoreUnavailableError) as exc:
            raise AuditRepairRepositoryError("audit_repair_read_unavailable") from exc
        try:
            require_strict_json(payload, max_bytes=AUDIT_REPAIR_RECEIPT_MAX_BYTES)
            receipt = AuditRepairReceipt.model_validate_json(payload)
        except (StrictJsonError, ValidationError) as exc:
            raise AuditRepairRepositoryError("audit_repair_record_corrupt") from exc
        if not hmac.compare_digest(receipt.receipt_id, receipt_id):
            raise AuditRepairRepositoryError("audit_repair_receipt_corrupt")
        return AuditRepairReceiptPoint(receipt, generation, payload)


def _key(receipt_id: str) -> str:
    if _DIGEST.fullmatch(receipt_id) is None:
        raise AuditRepairRepositoryError("audit_repair_identity_invalid")
    return f"{AUDIT_REPAIR_RECEIPT_PREFIX}{receipt_id}.json"
