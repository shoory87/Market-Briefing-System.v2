from __future__ import annotations

from typing_extensions import override
import hmac
import re
from dataclasses import dataclass
from typing import Final

from pydantic import ValidationError

from .telegram_recovery_gcs_boundary import (
    RecoveryGcsUploadRequest,
    download_blob,
    upload_blob,
    validate_bucket_name,
)
from .telegram_recovery_gcs_documents import RecoveryGcsBucket, RecoveryGcsClient
from .telegram_recovery_reconciliation_models import (
    ReconciliationIntent,
    ReconciliationIntentError,
)
from .telegram_recovery_store import (
    RecoveryStoreConflictError,
    RecoveryStoreNotFoundError,
    RecoveryStoreUnavailableError,
)

RECONCILIATION_INTENT_GCS_PREFIX: Final = (
    "telegram_recovery_reconciliations/v1/intents/"
)
_DIGEST_PATTERN: Final = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True, slots=True)
class ReconciliationIntentRepositoryError(OSError):
    code: str

    @override
    def __str__(self) -> str:
        return self.code


class GcsReconciliationIntentRepository:
    """Store dedicated ATTEST_REMOTE_SENT intents in an exact GCS namespace."""

    def __init__(
        self,
        client: RecoveryGcsClient,
        bucket_name: str,
        *,
        prefix: str = RECONCILIATION_INTENT_GCS_PREFIX,
    ) -> None:
        validate_bucket_name(bucket_name)
        if prefix != RECONCILIATION_INTENT_GCS_PREFIX:
            raise ReconciliationIntentRepositoryError(
                "reconciliation_intent_prefix_invalid"
            )
        self._bucket: RecoveryGcsBucket = client.bucket(bucket_name)

    def create(self, intent: ReconciliationIntent) -> None:
        key = _object_key(intent.token_digest)
        try:
            _ = upload_blob(
                self._bucket.blob(key),
                RecoveryGcsUploadRequest(
                    intent.model_dump_json().encode("utf-8"),
                    0,
                    "reconciliation_intent_create",
                ),
            )
        except RecoveryStoreConflictError:
            failure = ReconciliationIntentRepositoryError(
                "reconciliation_intent_collision"
            )
        except RecoveryStoreUnavailableError:
            failure = ReconciliationIntentRepositoryError(
                "reconciliation_intent_unavailable"
            )
        else:
            return
        raise failure from None

    def read(self, token_digest: str) -> ReconciliationIntent | None:
        key = _object_key(token_digest)
        try:
            payload, _ = download_blob(
                self._bucket.blob(key),
                "reconciliation_intent",
                "reconciliation_intent_read",
            )
        except RecoveryStoreNotFoundError:
            return None
        except (RecoveryStoreConflictError, RecoveryStoreUnavailableError):
            failure = ReconciliationIntentRepositoryError(
                "reconciliation_intent_unavailable"
            )
        else:
            try:
                intent = ReconciliationIntent.model_validate_json(payload)
            except (ValidationError, ReconciliationIntentError):
                corrupt = ReconciliationIntentRepositoryError(
                    "reconciliation_intent_corrupt"
                )
            else:
                if hmac.compare_digest(token_digest, intent.token_digest):
                    return intent
                corrupt = ReconciliationIntentRepositoryError(
                    "reconciliation_intent_corrupt"
                )
            raise corrupt from None
        raise failure from None


def _object_key(token_digest: str) -> str:
    if _DIGEST_PATTERN.fullmatch(token_digest) is None:
        raise ReconciliationIntentRepositoryError(
            "reconciliation_intent_digest_invalid"
        )
    return f"{RECONCILIATION_INTENT_GCS_PREFIX}{token_digest}.json"
