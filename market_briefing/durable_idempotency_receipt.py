from __future__ import annotations

from dataclasses import dataclass

from .json_types import JsonObject


@dataclass(frozen=True, slots=True)
class IdempotencyWriteReceipt:
    object_name: str
    generation: str
    payload: bytes
    byte_sha256: str
    record_digest: str
    record: JsonObject


IdempotencyWriteEvidence = IdempotencyWriteReceipt
