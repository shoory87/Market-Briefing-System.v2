from __future__ import annotations

import hashlib
import traceback
import unittest
from collections.abc import Callable
from functools import partial

from google.api_core.exceptions import ServiceUnavailable

from market_briefing.telegram_recovery_reconciliation_gcs import (
    RECONCILIATION_INTENT_GCS_PREFIX,
    GcsReconciliationIntentRepository,
    ReconciliationIntentRepositoryError,
)
from market_briefing.telegram_recovery_reconciliation_models import ReconciliationIntent
from tests.telegram_recovery_gcs_test_support import FakeStorageClient, FakeStoredObject
from tests.telegram_recovery_reconciliation_support import ReconciliationRig


def _intent() -> ReconciliationIntent:
    rig = ReconciliationRig()
    rig.make_part_two_evidenced()
    preview = rig.preview()
    if preview is None:
        raise AssertionError("fixture must issue an attestation intent")
    return next(iter(rig.intents.values.values()))


def _key(intent: ReconciliationIntent) -> str:
    return f"{RECONCILIATION_INTENT_GCS_PREFIX}{intent.token_digest}.json"


def _repository(client: FakeStorageClient) -> GcsReconciliationIntentRepository:
    return GcsReconciliationIntentRepository(client, "briefing-artifacts")


class TelegramRecoveryReconciliationGcsTests(unittest.TestCase):
    def test_create_only_intent_survives_cross_instance_restart(self) -> None:
        # Given
        intent = _intent()
        shared = FakeStorageClient()
        shared.queue(_key(intent), "reconciliation-generation-7")
        issuer = _repository(shared)
        restarted = _repository(shared)
        isolated = _repository(FakeStorageClient())

        # When
        issuer.create(intent)
        retrieved = restarted.read(intent.token_digest)
        missing = isolated.read(intent.token_digest)

        # Then
        self.assertEqual(retrieved, intent)
        self.assertIsNone(missing)
        self.assertIn(("upload", _key(intent), 0), shared.calls)
        self.assertEqual(shared.list_calls, 0)
        self.assertFalse(hasattr(issuer, "delete"))

    def test_collision_preserves_first_create_only_payload(self) -> None:
        # Given
        intent = _intent()
        client = FakeStorageClient()
        client.queue(_key(intent), "reconciliation-generation-7")
        repository = _repository(client)
        repository.create(intent)
        before = client.objects[_key(intent)]

        # When / Then
        with self.assertRaisesRegex(
            ReconciliationIntentRepositoryError,
            "reconciliation_intent_collision",
        ):
            repository.create(intent)
        self.assertEqual(client.objects[_key(intent)], before)
        self.assertEqual(client.list_calls, 0)

    def test_path_payload_digest_and_schema_corruption_fail_closed(self) -> None:
        # Given
        intent = _intent()
        client = FakeStorageClient()
        client.queue(_key(intent), "reconciliation-generation-7")
        repository = _repository(client)
        repository.create(intent)
        stored = client.objects[_key(intent)]
        corrupt = (
            intent.model_copy(update={"token_digest": "e" * 64})
            .model_dump_json()
            .encode(),
            stored.payload[:-1] + b',"unexpected":"field"}',
            stored.payload.replace(b"ATTEST_REMOTE_SENT", b"RECOVER_PART"),
        )

        # When / Then
        for payload in corrupt:
            with self.subTest(digest=hashlib.sha256(payload).hexdigest()):
                client.objects[_key(intent)] = FakeStoredObject(
                    payload,
                    stored.generation,
                )
                with self.assertRaisesRegex(
                    ReconciliationIntentRepositoryError,
                    "reconciliation_intent_corrupt",
                ):
                    _ = repository.read(intent.token_digest)

    def test_provider_outages_are_typed_redacted_and_never_fall_back(self) -> None:
        # Given / When / Then
        for method in ("upload", "reload", "download"):
            with self.subTest(method=method):
                intent = _intent()
                client = FakeStorageClient()
                client.queue(_key(intent), "reconciliation-generation-7")
                repository = _repository(client)
                if method != "upload":
                    repository.create(intent)
                marker = f"RAW_RECONCILIATION_{method.upper()}_SECRET"
                client.failure = ServiceUnavailable(marker)
                client.failure_at = (method, _key(intent))
                action: Callable[[], ReconciliationIntent | None]
                if method == "upload":
                    action = partial(repository.create, intent)
                else:
                    action = partial(repository.read, intent.token_digest)
                self._assert_redacted(action, marker)
                self.assertEqual(client.list_calls, 0)

    def test_prefix_and_digest_are_strict_allowlisted_boundaries(self) -> None:
        # Given
        client = FakeStorageClient()

        # When / Then
        with self.assertRaises(ReconciliationIntentRepositoryError):
            _ = GcsReconciliationIntentRepository(
                client,
                "briefing-artifacts",
                prefix="telegram_recovery/",
            )
        with self.assertRaises(ReconciliationIntentRepositoryError):
            _ = _repository(client).read("../raw-token")
        self.assertEqual(client.requested_keys, [])
        self.assertEqual(client.list_calls, 0)

    def _assert_redacted(
        self,
        action: Callable[[], ReconciliationIntent | None],
        marker: str,
    ) -> None:
        try:
            _ = action()
        except ReconciliationIntentRepositoryError as caught:
            rendered = "".join(
                (
                    str(caught),
                    repr(caught),
                    repr(caught.__cause__),
                    repr(caught.__context__),
                    "".join(
                        traceback.format_exception(
                            type(caught), caught, caught.__traceback__
                        )
                    ),
                )
            )
            retains_provider = (
                caught.__cause__ is not None or caught.__context__ is not None
            )
        else:
            self.fail("provider outage must fail closed")
        self.assertNotIn(marker, rendered)
        self.assertFalse(retains_provider)


if __name__ == "__main__":
    _ = unittest.main()
