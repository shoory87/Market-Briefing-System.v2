from __future__ import annotations

import unittest

from market_briefing.telegram_recovery_evidence_gcs import build_pin_document
from market_briefing.telegram_recovery_identities import CaseId, OriginId
from market_briefing.telegram_recovery_identity_inputs import PinnedObject
from tests.telegram_recovery_origin_support import origin_input


class TelegramRecoveryPinDocumentFilePathTests(unittest.TestCase):
    def test_required_file_backed_artifacts_exclude_ancillary_preview(self) -> None:
        # Given
        value = origin_input()
        scheduled = tuple(
            PinnedObject(
                object_name=(
                    "C:/durable/2026-08-23/closing/execution-1/"
                    f"{item.object_name.rsplit('/', maxsplit=1)[-1]}"
                ),
                generation=item.generation,
                byte_sha256=item.byte_sha256,
            )
            for item in value.durable.pinned_objects
        )
        ancillary = PinnedObject(
            object_name="C:/durable/2026-08-23/closing/execution-1/telegram_preview.txt",
            generation="preview-generation",
            byte_sha256="a" * 64,
        )
        idempotency = PinnedObject(
            object_name="C:/idempotency/versioned-record.json",
            generation=value.idempotency.generation,
            byte_sha256=value.idempotency.byte_sha256,
        )

        # When
        document = build_pin_document(
            CaseId("case-file-backed"),
            OriginId("origin-file-backed"),
            (*scheduled, ancillary, idempotency),
        )

        # Then
        self.assertEqual(len(document.scheduled_objects), 7)
        self.assertEqual(document.versioned_idempotency, idempotency)
        self.assertNotIn(ancillary, document.pins())


if __name__ == "__main__":
    _ = unittest.main()
