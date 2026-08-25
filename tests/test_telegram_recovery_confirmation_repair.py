from __future__ import annotations

from collections.abc import Callable
from contextlib import closing
from functools import partial
import hashlib
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import traceback
import unittest

from google.api_core.exceptions import ServiceUnavailable
from pydantic import SecretStr

from market_briefing.telegram_recovery_confirmation import (
    LookupNotFound,
    LookupValid,
    RecoveryConfirmationError,
    RecoveryConfirmationIntent,
    RecoveryConfirmationLookup,
    RecoveryConfirmationStore,
    RecoveryConfirmationToken,
)
from market_briefing.telegram_recovery_confirmation_gcs import (
    CONFIRMATION_GCS_PREFIX,
    GcsRecoveryConfirmationIntentRepository,
)
from tests.telegram_recovery_confirmation_sqlite_support import (
    LocalSqliteRecoveryConfirmationIntentRepository,
)
from tests.telegram_recovery_gcs_test_support import FakeStorageClient, FakeStoredObject
from tests.telegram_recovery_confirmation_test_support import (
    RAW_TOKEN,
    issue_confirmation,
    lookup_confirmation,
)


OTHER_TOKEN = "other-lookup-token-material"


def _digest(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _key(raw: str = RAW_TOKEN) -> str:
    return f"{CONFIRMATION_GCS_PREFIX}{_digest(raw)}.json"


def _repository(
    client: FakeStorageClient,
) -> GcsRecoveryConfirmationIntentRepository:
    return GcsRecoveryConfirmationIntentRepository(client, "briefing-artifacts")


class TelegramRecoveryConfirmationRepairTests(unittest.TestCase):
    def test_gcs_instances_share_one_bucket_but_isolated_bucket_does_not(self) -> None:
        # Given
        shared = FakeStorageClient()
        shared.queue(_key(), "intent-generation-7")
        issuer = RecoveryConfirmationStore(
            _repository(shared), token_factory=lambda: RAW_TOKEN
        )
        token = issue_confirmation(issuer)
        restarted = RecoveryConfirmationStore(_repository(shared))
        isolated = RecoveryConfirmationStore(_repository(FakeStorageClient()))

        # When
        retrieved = lookup_confirmation(restarted, token)
        missing = lookup_confirmation(isolated, token)

        # Then
        self.assertIsInstance(retrieved, LookupValid)
        self.assertIsInstance(missing, LookupNotFound)
        self.assertEqual(shared.list_calls, 0)

    def test_gcs_create_is_exact_create_only_and_has_no_fallback_surface(self) -> None:
        # Given
        client = FakeStorageClient()
        client.queue(_key(), "intent-generation-7")
        repository = _repository(client)
        store = RecoveryConfirmationStore(repository, token_factory=lambda: RAW_TOKEN)
        token = issue_confirmation(store)
        before = client.objects[_key()]

        # When / Then
        self.assertIn(("upload", _key(), 0), client.calls)
        self.assertEqual(client.requested_keys, [_key()])
        self.assertNotIn(RAW_TOKEN, before.payload.decode("utf-8"))
        self.assertFalse(hasattr(repository, "delete"))
        with self.assertRaisesRegex(
            RecoveryConfirmationError, "confirmation_token_collision"
        ):
            _ = issue_confirmation(store)
        self.assertEqual(client.objects[_key()], before)
        self.assertEqual(client.list_calls, 0)
        self.assertIsInstance(lookup_confirmation(store, token), LookupValid)

    def test_gcs_rejects_path_payload_digest_mismatch_and_extra_fields(self) -> None:
        # Given
        client = FakeStorageClient()
        client.queue(_key(), "intent-generation-7")
        store = RecoveryConfirmationStore(
            _repository(client), token_factory=lambda: RAW_TOKEN
        )
        token = issue_confirmation(store)
        stored = client.objects[_key()]
        intent = RecoveryConfirmationIntent.model_validate_json(stored.payload)
        corrupt_payloads = (
            intent.model_copy(update={"token_digest": "e" * 64})
            .model_dump_json()
            .encode(),
            stored.payload[:-1] + b',"unexpected":"field"}',
        )

        # When / Then
        for payload in corrupt_payloads:
            with self.subTest(payload=payload):
                client.objects[_key()] = FakeStoredObject(payload, stored.generation)
                with self.assertRaisesRegex(
                    RecoveryConfirmationError, "confirmation_store_corrupt"
                ):
                    _ = lookup_confirmation(store, token)

    def test_sqlite_rejects_sql_key_payload_digest_mismatch(self) -> None:
        # Given
        with TemporaryDirectory() as directory:
            database = Path(directory) / "local-test-intents.db"
            repository = LocalSqliteRecoveryConfirmationIntentRepository(database)
            issuer = RecoveryConfirmationStore(
                repository, token_factory=lambda: RAW_TOKEN
            )
            _ = issue_confirmation(issuer)
            with closing(sqlite3.connect(database)) as connection, connection:
                _ = connection.execute(
                    "UPDATE confirmation_intents SET token_digest = ?",
                    (_digest(OTHER_TOKEN),),
                )
            lookup = RecoveryConfirmationStore(repository)
            other = RecoveryConfirmationToken(raw=SecretStr(OTHER_TOKEN))

            # When / Then
            with self.assertRaisesRegex(
                RecoveryConfirmationError, "confirmation_store_corrupt"
            ):
                _ = lookup_confirmation(lookup, other)

    def test_gcs_provider_failures_are_typed_and_fully_redacted(self) -> None:
        # Given / When / Then
        for method in ("upload", "reload", "download"):
            with self.subTest(method=method):
                client = FakeStorageClient()
                marker = f"RAW_PROVIDER_{method.upper()}_SECRET"
                client.queue(_key(), "intent-generation-7")
                repository = _repository(client)
                store = RecoveryConfirmationStore(
                    repository, token_factory=lambda: RAW_TOKEN
                )
                if method != "upload":
                    _ = issue_confirmation(store)
                client.failure = ServiceUnavailable(marker)
                client.failure_at = (method, _key())
                action: Callable[
                    [], RecoveryConfirmationLookup | RecoveryConfirmationToken
                ]
                if method == "upload":
                    action = partial(issue_confirmation, store)
                else:
                    token = RecoveryConfirmationToken(raw=SecretStr(RAW_TOKEN))
                    action = partial(lookup_confirmation, store, token)
                self._assert_redacted_failure(action, marker)
                self.assertEqual(client.list_calls, 0)

    def test_gcs_rejects_non_allowlisted_prefix_and_malformed_digest(self) -> None:
        # Given
        client = FakeStorageClient()

        # When / Then
        with self.assertRaises(RecoveryConfirmationError):
            _ = GcsRecoveryConfirmationIntentRepository(
                client,
                "briefing-artifacts",
                prefix="telegram_recovery/",
            )
        repository = _repository(client)
        with self.assertRaisesRegex(
            RecoveryConfirmationError, "confirmation_token_digest_invalid"
        ):
            _ = repository.read("../raw-token")
        self.assertEqual(client.requested_keys, [])
        self.assertEqual(client.list_calls, 0)

    def _assert_redacted_failure(
        self,
        action: Callable[[], RecoveryConfirmationLookup | RecoveryConfirmationToken],
        marker: str,
    ) -> None:
        try:
            _ = action()
        except RecoveryConfirmationError as caught:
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
