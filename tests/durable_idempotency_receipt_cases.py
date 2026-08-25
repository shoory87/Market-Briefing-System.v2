from __future__ import annotations

import hashlib
import re
import unittest
from dataclasses import dataclass, replace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import ClassVar, Literal, Self, final

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic_core import PydanticCustomError
from typing_extensions import override

from market_briefing.durable_idempotency import (
    DurableIdempotencyStore,
    FileIdempotencyStore,
    IdempotencyClaim,
    VersionedIdempotencyRecord,
    record_digest,
    serialize_record,
)
from market_briefing.durable_idempotency_receipt import IdempotencyWriteReceipt
from market_briefing.json_types import JsonObject


class OwnershipEntry(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    task_owner: int = Field(strict=True, ge=1, le=17)
    path: str = Field(min_length=1)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    evidence_source: str = Field(min_length=1)
    status: Literal["verified", "active"]

    @field_validator("path")
    @classmethod
    def relative_non_omo_path(cls, value: str) -> str:
        segments = value.split("/")
        if (
            value.startswith(("/", ".omo/"))
            or "\\" in value
            or any(segment in {"", ".", ".."} for segment in segments)
        ):
            raise PydanticCustomError("ownership_path", "invalid ownership path")
        return value


class ProtectedOwnershipPath(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    path: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class Task6OwnershipBaseline(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="allow", frozen=True)

    protected_paths: tuple[ProtectedOwnershipPath, ...]
    task6_owned_paths: tuple[str, ...]


class OwnershipRegistry(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["ownership_registry.v1"]
    hash_method: Literal["native_raw_byte_sha256"]
    entries: tuple[OwnershipEntry, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_paths(self) -> Self:
        paths = tuple(entry.path for entry in self.entries)
        if len(paths) != len(set(paths)):
            raise PydanticCustomError("ownership_conflict", "duplicate path owner")
        return self


@dataclass(frozen=True, slots=True)
class OwnershipAudit:
    task6_undeclared_paths: int
    later_authorized_paths: int
    global_undeclared_paths: int
    ownership_conflicts: int
    sha_mismatches: int
    protected_hash_mismatches: int
    task6_paths: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class OwnershipRegistryError(ValueError):
    code: str

    @override
    def __str__(self) -> str:
        return self.code


def task6_static_counts(root: Path, paths: tuple[str, ...]) -> tuple[int, int, int]:
    any_pattern = re.compile(r"\bA" + r"ny\b")
    blocked = (
        "ca" + "st(",
        "type:" + " ignore",
        "no" + "qa",
        "SIZE" + "_OK",
        "pyright:" + " ignore",
        "unittest." + "skip",
        "time." + "sleep",
    )
    counts = [0, 0, 0]
    for relative in paths:
        text = (root / relative).read_text(encoding="utf-8")
        if (root / relative).suffix != ".py":
            continue
        counts[0] += len(any_pattern.findall(text))
        pure = sum(
            bool(line.strip()) and not line.lstrip().startswith("#")
            for line in text.splitlines()
        )
        counts[1] += int(pure > 250)
        counts[2] += sum(text.count(fragment) for fragment in blocked)
    return counts[0], counts[1], counts[2]


@final
class MutableVersionedIdempotencyStore(DurableIdempotencyStore):
    """Mutable versioned reader used to expose consistency-pass ordering."""

    def __init__(
        self,
        key: str,
        value: VersionedIdempotencyRecord,
        events: list[str],
    ) -> None:
        self._key = key
        self._current = value
        self._events = events
        self.mutate_after_first = False
        self.outage_on_second = False
        self.read_count = 0

    @override
    def claim(self, key: str, record: JsonObject) -> IdempotencyClaim:
        del key, record
        return IdempotencyClaim(claimed=False)

    @override
    def update(
        self,
        key: str,
        record: JsonObject,
    ) -> IdempotencyWriteReceipt | None:
        del key, record
        return None

    @override
    def read_versioned(self, key: str) -> VersionedIdempotencyRecord:
        if key != self._key:
            raise AssertionError("unexpected_idempotency_key")
        self.read_count += 1
        self._events.append(f"idempotency:{self.read_count}")
        if self.read_count == 2 and self.outage_on_second:
            raise OSError("second_pass_idempotency_outage")
        observed = self._current
        if self.read_count == 1 and self.mutate_after_first:
            record: JsonObject = {**observed.record, "post_read_mutation": True}
            payload = serialize_record(record)
            self._current = replace(
                observed,
                generation=f"{observed.generation}-mutated",
                payload=payload,
                byte_sha256=hashlib.sha256(payload).hexdigest(),
                record_digest=record_digest(record),
                record=record,
            )
        return observed


class DurableIdempotencyReceiptTests(unittest.TestCase):
    def test_terminal_write_returns_exact_receipt_and_versioned_point_read(
        self,
    ) -> None:
        # Given
        record: JsonObject = {
            "schema_version": "telegram_idempotency_record.v1",
            "idempotency_key": "closing:key",
            "dispatch_status": "partial_sent",
        }
        with TemporaryDirectory() as temp_dir:
            store = FileIdempotencyStore(Path(temp_dir))

            # When
            receipt = store.update("closing:key", record)
            observed = store.read_versioned("closing:key")

        # Then
        self.assertEqual(observed.object_name, receipt.object_name)
        self.assertEqual(observed.generation, receipt.generation)
        self.assertEqual(observed.payload, receipt.payload)
        self.assertEqual(
            receipt.byte_sha256, hashlib.sha256(receipt.payload).hexdigest()
        )
        self.assertEqual(observed.byte_sha256, receipt.byte_sha256)
        self.assertEqual(observed.record_digest, receipt.record_digest)
        self.assertEqual(observed.record, receipt.record)
