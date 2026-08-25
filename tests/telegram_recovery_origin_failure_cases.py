from __future__ import annotations

import hashlib
import json
import unittest
from dataclasses import replace

from pydantic import SecretStr

from market_briefing.durable_idempotency import record_digest, serialize_record
from market_briefing.durable_idempotency_models import VersionedIdempotencyRecord
from market_briefing.telegram_recovery_envelope import TelegramRecoveryEnvelope
from market_briefing.telegram_recovery_memory_store import OriginStoreCounts
from market_briefing.telegram_recovery_origin_evidence import (
    PostPersistenceOriginInput,
)
from market_briefing.telegram_recovery_origin_evidence import (
    capture_post_persistence_origin as _capture_post_persistence_origin,
)
from market_briefing.telegram_recovery_store import (
    RecoveryStoreOperation,
    TelegramRecoveryStore,
)
from tests.telegram_recovery_origin_support import (
    origin_input,
    pin_writer,
    recovery_store,
)


def capture_post_persistence_origin(
    value: PostPersistenceOriginInput,
    store: TelegramRecoveryStore,
) -> TelegramRecoveryEnvelope | None:
    return _capture_post_persistence_origin(value, store, pin_writer())


class TelegramRecoveryOriginFailureTests(unittest.TestCase):
    def test_start_target_payload_and_outcome_drift_create_no_case(self) -> None:
        # Given
        value = origin_input()
        original = value.original
        changed_outcome = replace(
            original.outcomes[0],
            telegram_message_id=909,
        )
        candidates = (
            replace(
                value,
                original=replace(original, chat_id=SecretStr("rotated-chat")),
            ),
            replace(
                value,
                original=replace(
                    original,
                    payloads=(original.payloads[0], b"changed", original.payloads[2]),
                ),
            ),
            replace(
                value,
                original=replace(
                    original,
                    outcomes=(changed_outcome, *original.outcomes[1:]),
                ),
            ),
            replace(
                value,
                original=replace(
                    original,
                    started_at_utc=original.started_at_utc.replace(second=1),
                ),
            ),
        )

        for candidate in candidates:
            with self.subTest(candidate=candidate.original):
                store = recovery_store()

                # When
                captured = capture_post_persistence_origin(candidate, store)

                # Then
                self.assertIsNone(captured)
                self.assertEqual(store.resource_counts(), OriginStoreCounts(0, 0, 0, 0))

    def test_exact_upload_metadata_drift_creates_no_case(self) -> None:
        for mismatch in ("object_name", "generation", "hash", "bytes"):
            with self.subTest(mismatch=mismatch):
                # Given
                value = origin_input()
                first = value.durable.pinned_objects[0]
                changed = {
                    "object_name": replace(
                        first, object_name=f"{first.object_name}.wrong"
                    ),
                    "generation": replace(first, generation="new-generation"),
                    "hash": replace(first, byte_sha256="f" * 64),
                    "bytes": replace(first, payload=first.payload + b"x"),
                }[mismatch]
                durable = replace(
                    value.durable,
                    pinned_objects=(changed, *value.durable.pinned_objects[1:]),
                )
                store = recovery_store()

                # When
                captured = capture_post_persistence_origin(
                    replace(value, durable=durable),
                    store,
                )

                # Then
                self.assertIsNone(captured)
                self.assertEqual(store.resource_counts(), OriginStoreCounts(0, 0, 0, 0))

    def test_idempotency_write_receipt_mismatch_matrix_grants_no_authority(
        self,
    ) -> None:
        for mismatch in (
            "missing_receipt",
            "object_rewrite",
            "missing_generation",
            "generation_rewrite",
            "bytes_rewrite",
            "hash_rewrite",
            "digest_rewrite",
            "record_identity_rewrite",
            "write_hash_rewrite",
            "valid_sha_field_rewrite",
            "schema_field_missing",
            "version_change",
            "same_record_reserialized_new_generation",
        ):
            with self.subTest(mismatch=mismatch):
                # Given
                value = origin_input()
                observed = value.idempotency
                write = value.idempotency_write
                if write is None:
                    self.fail("fixture missing write receipt")
                sent_record = {**observed.record, "dispatch_status": "sent"}
                sent_payload = serialize_record(sent_record)
                missing_schema_record = {
                    key: item
                    for key, item in observed.record.items()
                    if key != "schema_version"
                }
                missing_schema_payload = serialize_record(missing_schema_record)
                version_record = {
                    **observed.record,
                    "schema_version": "telegram_idempotency_record.v2",
                }
                version_payload = serialize_record(version_record)
                reserialized_payload = (
                    json.dumps(observed.record, indent=2).encode() + b"\n"
                )
                candidate = {
                    "missing_receipt": replace(value, idempotency_write=None),
                    "object_rewrite": replace(
                        value,
                        idempotency=replace(observed, object_name="other/object.json"),
                    ),
                    "missing_generation": replace(
                        value,
                        idempotency=replace(observed, generation=""),
                    ),
                    "generation_rewrite": replace(
                        value,
                        idempotency=replace(observed, generation="new-generation"),
                    ),
                    "bytes_rewrite": replace(
                        value,
                        idempotency=replace(observed, payload=observed.payload + b" "),
                    ),
                    "hash_rewrite": replace(
                        value,
                        idempotency=replace(observed, byte_sha256="f" * 64),
                    ),
                    "digest_rewrite": replace(
                        value,
                        idempotency=replace(observed, record_digest="e" * 64),
                    ),
                    "record_identity_rewrite": replace(
                        value,
                        idempotency=replace(observed, record=sent_record),
                    ),
                    "write_hash_rewrite": replace(
                        value,
                        idempotency_write=replace(write, byte_sha256="a" * 64),
                    ),
                    "valid_sha_field_rewrite": replace(
                        value,
                        idempotency=VersionedIdempotencyRecord(
                            observed.object_name,
                            observed.generation,
                            hashlib.sha256(sent_payload).hexdigest(),
                            record_digest(sent_record),
                            sent_record,
                            sent_payload,
                        ),
                    ),
                    "same_record_reserialized_new_generation": replace(
                        value,
                        idempotency=replace(
                            observed,
                            generation="reserialized-generation",
                            payload=reserialized_payload,
                            byte_sha256=hashlib.sha256(
                                reserialized_payload
                            ).hexdigest(),
                        ),
                    ),
                    "schema_field_missing": replace(
                        value,
                        idempotency=VersionedIdempotencyRecord(
                            observed.object_name,
                            observed.generation,
                            hashlib.sha256(missing_schema_payload).hexdigest(),
                            record_digest(missing_schema_record),
                            missing_schema_record,
                            missing_schema_payload,
                        ),
                    ),
                    "version_change": replace(
                        value,
                        idempotency=VersionedIdempotencyRecord(
                            observed.object_name,
                            observed.generation,
                            hashlib.sha256(version_payload).hexdigest(),
                            record_digest(version_record),
                            version_record,
                            version_payload,
                        ),
                    ),
                }[mismatch]
                store = recovery_store()

                # When
                captured = capture_post_persistence_origin(candidate, store)

                # Then
                self.assertIsNone(captured)
                self.assertEqual(store.resource_counts(), OriginStoreCounts(0, 0, 0, 0))

    def test_create_and_catalog_outages_leave_no_authority(self) -> None:
        for operation in (
            RecoveryStoreOperation.READ_OWNER,
            RecoveryStoreOperation.READ_CASE,
            RecoveryStoreOperation.READ_EVENT,
            RecoveryStoreOperation.READ_CATALOG,
            RecoveryStoreOperation.CREATE_CASE,
        ):
            with self.subTest(operation=operation):
                # Given
                store = recovery_store()
                store.inject_outage(operation)

                # When
                captured = capture_post_persistence_origin(origin_input(), store)

                # Then
                self.assertIsNone(captured)
                self.assertEqual(store.resource_counts(), OriginStoreCounts(0, 0, 0, 0))
