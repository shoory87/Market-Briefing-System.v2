from __future__ import annotations

from typing_extensions import override
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from pydantic import TypeAdapter, ValidationError

from .durable_idempotency_receipt import IdempotencyWriteReceipt
from .errors import MarketBriefingError
from .json_types import JsonObject


BLOCKING_IDEMPOTENCY_STATUSES: Final = frozenset(
    ("pending", "sent", "partial_sent", "completed")
)
_JSON_OBJECT = TypeAdapter(JsonObject)


class DurableIdempotencyError(MarketBriefingError):
    """Raised when a durable idempotency backend cannot be used."""


@dataclass(frozen=True, slots=True)
class VersionedIdempotencyRecord:
    object_name: str
    generation: str
    byte_sha256: str
    record_digest: str
    record: JsonObject
    payload: bytes


@dataclass(frozen=True, slots=True)
class IdempotencyClaim:
    claimed: bool
    existing_record: JsonObject | None = None
    error_category: str | None = None
    error_message: str | None = None


class DurableIdempotencyStore:
    store_name: str = "base"

    def claim(self, key: str, record: JsonObject) -> IdempotencyClaim:
        del key, record
        raise NotImplementedError

    def update(self, key: str, record: JsonObject) -> IdempotencyWriteReceipt | None:
        del key, record
        raise NotImplementedError

    def read_versioned(self, key: str) -> VersionedIdempotencyRecord:
        del key
        raise NotImplementedError


class FileIdempotencyStore(DurableIdempotencyStore):
    store_name: str = "file"

    def __init__(self, root: Path) -> None:
        self.root: Path = root

    @override
    def claim(self, key: str, record: JsonObject) -> IdempotencyClaim:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        existing = self._read(path)
        if (
            existing
            and existing.get("dispatch_status") in BLOCKING_IDEMPOTENCY_STATUSES
        ):
            return IdempotencyClaim(
                claimed=False,
                existing_record=existing,
                error_category="duplicate_send",
                error_message="Durable idempotency store already has a blocking record.",
            )
        payload = serialize_record(record)
        if existing:
            _ = path.write_bytes(payload)
            return IdempotencyClaim(claimed=True)
        try:
            with path.open("xb") as handle:
                _ = handle.write(payload)
        except FileExistsError:
            return IdempotencyClaim(
                claimed=False,
                existing_record=self._read(path),
                error_category="duplicate_send",
                error_message="Durable idempotency claim already exists.",
            )
        return IdempotencyClaim(claimed=True)

    @override
    def update(self, key: str, record: JsonObject) -> IdempotencyWriteReceipt:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = serialize_record(record)
        _ = path.write_bytes(payload)
        observed = path.stat()
        return IdempotencyWriteReceipt(
            object_name=path.as_posix(),
            generation=f"file-{observed.st_mtime_ns}-{observed.st_size}",
            payload=payload,
            byte_sha256=hashlib.sha256(payload).hexdigest(),
            record_digest=record_digest(record),
            record=parse_record(payload),
        )

    @override
    def read_versioned(self, key: str) -> VersionedIdempotencyRecord:
        path = self._path(key)
        try:
            payload = path.read_bytes()
            observed = path.stat()
        except OSError as exc:
            raise DurableIdempotencyError("idempotency_record_unavailable") from exc
        record = parse_record(payload)
        return VersionedIdempotencyRecord(
            object_name=path.as_posix(),
            generation=f"file-{observed.st_mtime_ns}-{observed.st_size}",
            byte_sha256=hashlib.sha256(payload).hexdigest(),
            record_digest=record_digest(record),
            record=record,
            payload=payload,
        )

    def _read(self, path: Path) -> JsonObject | None:
        if not path.exists():
            return None
        try:
            return parse_record(path.read_bytes())
        except (OSError, DurableIdempotencyError):
            return None

    def _path(self, key: str) -> Path:
        digest = hashlib.sha256(key.encode()).hexdigest()
        return self.root / f"{digest}.json"


def serialize_record(record: JsonObject) -> bytes:
    try:
        text = json.dumps(
            record,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise DurableIdempotencyError("idempotency_record_invalid") from exc
    return text.encode() + b"\n"


def record_digest(record: JsonObject) -> str:
    return hashlib.sha256(serialize_record(record).rstrip(b"\n")).hexdigest()


def parse_record(payload: bytes) -> JsonObject:
    try:
        return _JSON_OBJECT.validate_json(payload)
    except ValidationError as exc:
        raise DurableIdempotencyError("idempotency_record_invalid") from exc
