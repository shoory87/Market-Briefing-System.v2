from __future__ import annotations

import hmac
import re
from typing import Final

from pydantic import ValidationError

from .telegram_recovery_confirmation import (
    RecoveryConfirmationError,
    RecoveryConfirmationIntent,
)
from .telegram_recovery_gcs_boundary import (
    RecoveryGcsUploadRequest,
    download_blob,
    upload_blob,
    validate_bucket_name,
)
from .telegram_recovery_gcs_documents import RecoveryGcsBucket, RecoveryGcsClient
from .telegram_recovery_store import (
    RecoveryStoreConflictError,
    RecoveryStoreNotFoundError,
    RecoveryStoreUnavailableError,
)


CONFIRMATION_GCS_PREFIX: Final = "telegram_recovery_confirmations/v1/intents/"
_DIGEST_PATTERN: Final = re.compile(r"[0-9a-f]{64}")


class GcsRecoveryConfirmationIntentRepository:
    """Create-only durable confirmation lookups in an exact GCS namespace."""

    def __init__(
        self,
        client: RecoveryGcsClient,
        bucket_name: str,
        *,
        prefix: str = CONFIRMATION_GCS_PREFIX,
    ) -> None:
        validate_bucket_name(bucket_name)
        if prefix != CONFIRMATION_GCS_PREFIX:
            raise RecoveryConfirmationError("confirmation_store_prefix_invalid")
        self._bucket: RecoveryGcsBucket = client.bucket(bucket_name)

    def create(self, intent: RecoveryConfirmationIntent) -> None:
        key = _object_key(intent.token_digest)
        request = RecoveryGcsUploadRequest(
            intent.model_dump_json().encode("utf-8"),
            0,
            "confirmation_create",
        )
        try:
            _ = upload_blob(self._bucket.blob(key), request)
        except RecoveryStoreConflictError:
            failure = RecoveryConfirmationError("confirmation_token_collision")
        except RecoveryStoreUnavailableError:
            failure = RecoveryConfirmationError("confirmation_store_unavailable")
        else:
            return
        raise failure from None

    def read(self, token_digest: str) -> RecoveryConfirmationIntent | None:
        key = _object_key(token_digest)
        try:
            payload, _ = download_blob(
                self._bucket.blob(key),
                "confirmation_intent",
                "confirmation_read",
            )
        except RecoveryStoreNotFoundError:
            return None
        except (RecoveryStoreConflictError, RecoveryStoreUnavailableError):
            failure = RecoveryConfirmationError("confirmation_store_unavailable")
        else:
            try:
                intent = RecoveryConfirmationIntent.model_validate_json(payload)
            except ValidationError:
                corrupt = RecoveryConfirmationError("confirmation_store_corrupt")
            else:
                if hmac.compare_digest(token_digest, intent.token_digest):
                    return intent
                corrupt = RecoveryConfirmationError("confirmation_store_corrupt")
            raise corrupt from None
        raise failure from None


def _object_key(token_digest: str) -> str:
    if _DIGEST_PATTERN.fullmatch(token_digest) is None:
        raise RecoveryConfirmationError("confirmation_token_digest_invalid")
    return f"{CONFIRMATION_GCS_PREFIX}{token_digest}.json"
