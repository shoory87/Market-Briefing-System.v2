from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from threading import Lock

from google.api_core.exceptions import NotFound, PreconditionFailed, ServiceUnavailable

from market_briefing.telegram_recovery_gcs_store import GcsTelegramRecoveryStore
from market_briefing.telegram_recovery_store import StoredRecoveryCase
from tests.telegram_recovery_test_support import (
    legal_recovery_events,
    recovery_envelope,
)


@dataclass(frozen=True, slots=True)
class FakeStoredObject:
    payload: bytes
    generation: int | str


class FakeBlob:
    def __init__(self, client: FakeStorageClient, key: str) -> None:
        self._client: FakeStorageClient = client
        self._key: str = key
        self.generation: int | str | None = None

    def reload(self) -> None:
        self._client.calls.append(("reload", self._key, None))
        self._client.raise_failure("reload", self._key)
        stored = self._client.objects.get(self._key)
        if stored is None:
            raise NotFound("raw missing response token=SECRET")
        self.generation = stored.generation

    def download_as_bytes(self, *, if_generation_match: int | str) -> bytes:
        self._client.calls.append(("download", self._key, if_generation_match))
        self._client.raise_failure("download", self._key)
        stored = self._client.objects.get(self._key)
        if stored is None:
            raise NotFound("raw missing response token=SECRET")
        if stored.generation != if_generation_match:
            raise PreconditionFailed("raw stale response token=SECRET")
        return stored.payload

    def upload_from_string(
        self,
        data: bytes,
        *,
        content_type: str,
        if_generation_match: int | str,
    ) -> None:
        if content_type != "application/json":
            raise AssertionError("recovery objects must be JSON")
        self._client.calls.append(("upload", self._key, if_generation_match))
        self._client.raise_failure("upload", self._key)
        with self._client.lock:
            current = self._client.objects.get(self._key)
            matches = (
                current is None
                if if_generation_match == 0
                else (
                    current is not None
                    and str(current.generation) == str(if_generation_match)
                )
            )
            if not matches:
                raise PreconditionFailed("raw stale response token=SECRET")
            generations = self._client.generations[self._key]
            if not generations:
                raise ServiceUnavailable("raw exhausted response token=SECRET")
            generation = generations.popleft()
            self._client.objects[self._key] = FakeStoredObject(data, generation)
            self.generation = generation


class FakeBucket:
    def __init__(self, client: FakeStorageClient) -> None:
        self._client: FakeStorageClient = client

    def blob(self, key: str) -> FakeBlob:
        self._client.requested_keys.append(key)
        return FakeBlob(self._client, key)


class FakeStorageClient:
    def __init__(self) -> None:
        self.objects: dict[str, FakeStoredObject] = {
            "telegram_recovery/catalog.json": FakeStoredObject(
                b'{"cases":[]}', "catalog-7"
            )
        }
        self.generations: defaultdict[str, deque[int | str]] = defaultdict(deque)
        self.requested_keys: list[str] = []
        self.calls: list[tuple[str, str, int | str | None]] = []
        self.failure: ServiceUnavailable | None = None
        self.failure_at: tuple[str, str] | None = None
        self.bucket_names: list[str] = []
        self.list_calls: int = 0
        self.lock: Lock = Lock()

    def bucket(self, bucket_name: str) -> FakeBucket:
        self.bucket_names.append(bucket_name)
        return FakeBucket(self)

    def raise_failure(self, method: str, key: str) -> None:
        failure = self.failure
        if failure is None or (
            self.failure_at is not None and self.failure_at != (method, key)
        ):
            return
        self.failure = None
        self.failure_at = None
        raise failure

    def queue(self, key: str, *generations: int | str) -> None:
        self.generations[key].extend(generations)


def configured_created_store() -> tuple[
    GcsTelegramRecoveryStore,
    FakeStorageClient,
    StoredRecoveryCase,
]:
    store, client = configured_store()
    case_key = "telegram_recovery/cases/case-1.json"
    client.queue(case_key, *(f"case-{index}" for index in range(4, 20)))
    for sequence in range(4, 12):
        client.queue(
            f"telegram_recovery/cases/case-1/events/{sequence:08d}.json",
            f"event-{sequence}",
        )
    events = legal_recovery_events()
    created = store.create_case(
        recovery_envelope(events[:1]),
        expected_catalog_generation=store.read_catalog().generation,
    )
    return store, client, created


def configured_store() -> tuple[GcsTelegramRecoveryStore, FakeStorageClient]:
    client = FakeStorageClient()
    client.queue("telegram_recovery/cases/case-1.json", 7, 42, 9001)
    client.queue("telegram_recovery/owners/" + "d" * 64 + ".json", "owner-3")
    client.queue("telegram_recovery/catalog.json", "catalog-42")
    for sequence in range(1, 4):
        client.queue(
            f"telegram_recovery/cases/case-1/events/{sequence:08d}.json",
            f"event-{sequence}",
        )
    return GcsTelegramRecoveryStore(client, "briefing-artifacts"), client
