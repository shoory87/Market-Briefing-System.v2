from __future__ import annotations

import hmac
import re
from typing import Final, final

from pydantic import ValidationError

from .telegram_recovery_gcs_boundary import (
    RecoveryGcsUploadRequest,
    download_blob,
    upload_blob,
    validate_bucket_name,
)
from .telegram_recovery_gcs_documents import RecoveryGcsClient
from .telegram_recovery_response_evidence import (
    StoredTransportResponseEvidence,
    TransportResponseEvidence,
    TransportResponseEvidenceConflictError,
    TransportResponseEvidenceIdentity,
    TransportResponseEvidenceIntegrityError,
    TransportResponseEvidenceUnavailableError,
    encode_transport_response_evidence,
    stored_transport_response_evidence,
)
from .telegram_recovery_store import (
    RecoveryStoreConflictError,
    RecoveryStoreNotFoundError,
    RecoveryStoreUnavailableError,
)

TRANSPORT_RESPONSE_EVIDENCE_PREFIX: Final = (
    "telegram_recovery_transport_evidence/v1/cases/"
)
_SAFE_ID: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")


@final
class GcsTransportResponseEvidenceStore:
    """Create-only GCS evidence storage with exact generation-pinned reads."""

    def __init__(
        self,
        client: RecoveryGcsClient,
        bucket_name: str,
        *,
        prefix: str = TRANSPORT_RESPONSE_EVIDENCE_PREFIX,
    ) -> None:
        validate_bucket_name(bucket_name)
        if prefix != TRANSPORT_RESPONSE_EVIDENCE_PREFIX:
            raise TransportResponseEvidenceIntegrityError("evidence_prefix_invalid")
        self._bucket = client.bucket(bucket_name)

    def create(
        self, evidence: TransportResponseEvidence
    ) -> StoredTransportResponseEvidence:
        payload = encode_transport_response_evidence(evidence)
        blob = self._bucket.blob(evidence_object_key(evidence.identity))
        try:
            generation = upload_blob(
                blob,
                RecoveryGcsUploadRequest(payload, 0, "transport_evidence_create"),
            )
            return stored_transport_response_evidence(evidence, generation)
        except RecoveryStoreConflictError:
            current = self.read(evidence.identity)
            if current is not None and hmac.compare_digest(
                encode_transport_response_evidence(current.evidence), payload
            ):
                return current
            raise TransportResponseEvidenceConflictError(evidence.identity) from None
        except RecoveryStoreUnavailableError:
            raise TransportResponseEvidenceUnavailableError("create") from None

    def read(
        self, identity: TransportResponseEvidenceIdentity
    ) -> StoredTransportResponseEvidence | None:
        try:
            payload, generation = download_blob(
                self._bucket.blob(evidence_object_key(identity)),
                "transport_evidence",
                "transport_evidence_read",
            )
        except RecoveryStoreNotFoundError:
            return None
        except (RecoveryStoreConflictError, RecoveryStoreUnavailableError):
            raise TransportResponseEvidenceUnavailableError("read") from None
        try:
            evidence = TransportResponseEvidence.model_validate_json(payload)
        except ValidationError:
            raise TransportResponseEvidenceIntegrityError("evidence_corrupt") from None
        if evidence.identity != identity or not hmac.compare_digest(
            encode_transport_response_evidence(evidence), payload
        ):
            raise TransportResponseEvidenceIntegrityError("evidence_integrity_failed")
        return stored_transport_response_evidence(evidence, generation)


def evidence_object_key(identity: TransportResponseEvidenceIdentity) -> str:
    values = (
        str(identity.case_id),
        str(identity.attempt_id),
        str(identity.part.part_id),
    )
    if any(_SAFE_ID.fullmatch(value) is None for value in values):
        raise TransportResponseEvidenceIntegrityError("evidence_identity_invalid")
    return (
        f"{TRANSPORT_RESPONSE_EVIDENCE_PREFIX}{identity.case_id}/attempts/"
        f"{identity.attempt_id}/parts/{int(identity.part.part_index):02d}-"
        f"{identity.part.part_id}.json"
    )
