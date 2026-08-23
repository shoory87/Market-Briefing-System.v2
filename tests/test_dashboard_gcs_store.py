from __future__ import annotations

from fnmatch import fnmatchcase
import unittest
from unittest.mock import patch

from google.api_core.exceptions import ServiceUnavailable

from market_briefing.dashboard_gcs_store import GcsDashboardArtifactStore


class FakeBlob:
    def __init__(self, name: str, text: str) -> None:
        self.name = name
        self._text = text
        self.byte_ranges: list[tuple[int | None, int | None]] = []

    def download_as_text(self, encoding: str = "utf-8") -> str:
        if encoding != "utf-8":
            raise AssertionError("dashboard artifacts must use UTF-8")
        return self._text

    def download_as_bytes(
        self,
        *,
        start: int | None = None,
        end: int | None = None,
    ) -> bytes:
        self.byte_ranges.append((start, end))
        payload = self._text.encode("utf-8")
        return payload[start : None if end is None else end + 1]


class FakeBucket:
    def __init__(self, blobs: dict[str, FakeBlob]) -> None:
        self._blobs = blobs

    def blob(self, key: str) -> FakeBlob:
        return self._blobs[key]


class FakeStorageClient:
    def __init__(self, blobs: dict[str, FakeBlob]) -> None:
        self._blobs = blobs
        self.requested_bucket_names: list[str] = []
        self.requested_list_limits: list[int | None] = []
        self.requested_list_globs: list[str | None] = []

    def list_blobs(
        self,
        bucket_name: str,
        *,
        prefix: str,
        max_results: int | None = None,
        match_glob: str | None = None,
    ) -> tuple[FakeBlob, ...]:
        self.requested_bucket_names.append(bucket_name)
        self.requested_list_limits.append(max_results)
        self.requested_list_globs.append(match_glob)
        blobs = tuple(
            blob
            for key, blob in self._blobs.items()
            if key.startswith(prefix)
            and (match_glob is None or fnmatchcase(key, match_glob))
        )
        return blobs if max_results is None else blobs[:max_results]

    def bucket(self, bucket_name: str) -> FakeBucket:
        self.requested_bucket_names.append(bucket_name)
        return FakeBucket(self._blobs)


class FailingStorageClient(FakeStorageClient):
    def list_blobs(
        self,
        bucket_name: str,
        *,
        prefix: str,
        max_results: int | None = None,
        match_glob: str | None = None,
    ) -> tuple[FakeBlob, ...]:
        del bucket_name, prefix, max_results, match_glob
        raise ServiceUnavailable("temporary outage")


class DashboardGcsStoreTests(unittest.TestCase):
    def test_default_credentials_uses_explicit_project_id(self) -> None:
        client = FakeStorageClient({})

        with patch("google.cloud.storage.Client", return_value=client) as client_factory:
            store = GcsDashboardArtifactStore.from_default_credentials(
                "briefing-artifacts",
                project_id="marketsignalnote-v2",
            )

        self.assertIsInstance(store, GcsDashboardArtifactStore)
        client_factory.assert_called_once_with(project="marketsignalnote-v2")

    def test_list_and_read_use_only_the_configured_bucket(self) -> None:
        key = "scheduled_outputs/2026-07-21/closing_briefing/run/quality_review.json"
        client = FakeStorageClient({key: FakeBlob(key, '{"quality_score":98}')})
        store = GcsDashboardArtifactStore(client, "briefing-artifacts")

        keys = store.list_keys("scheduled_outputs/2026-07-21/")
        text = store.read_text(key)

        payload = store.read_bytes(key)

        self.assertEqual(keys, (key,))
        self.assertEqual(text, '{"quality_score":98}')
        self.assertEqual(payload, b'{"quality_score":98}')
        self.assertEqual(client.requested_bucket_names, ["briefing-artifacts"] * 3)

    def test_constructor_rejects_unsafe_bucket_name(self) -> None:
        client = FakeStorageClient({})

        with self.assertRaises(ValueError):
            GcsDashboardArtifactStore(client, "bucket;print-secret")

    def test_list_and_byte_reads_apply_provider_side_bounds(self) -> None:
        keys = [f"publications/youtube/{index:03d}" for index in range(5)]
        blobs = {key: FakeBlob(key, "0123456789") for key in keys}
        client = FakeStorageClient(blobs)
        store = GcsDashboardArtifactStore(client, "briefing-artifacts")

        self.assertEqual(len(store.list_keys("publications/youtube/", max_keys=2)), 2)
        self.assertEqual(client.requested_list_limits[-1], 2)
        with self.assertRaisesRegex(OSError, "read limit"):
            store.read_bytes(keys[0], max_bytes=4)
        self.assertEqual(blobs[keys[0]].byte_ranges[-1], (0, 4))

    def test_read_rejects_path_traversal_key(self) -> None:
        store = GcsDashboardArtifactStore(FakeStorageClient({}), "briefing-artifacts")

        with self.assertRaises(ValueError):
            store.read_text("scheduled_outputs/../secret")

        with self.assertRaises(ValueError):
            store.read_bytes("publications/../secret")

    def test_provider_error_is_normalized_without_raw_response(self) -> None:
        store = GcsDashboardArtifactStore(FailingStorageClient({}), "briefing-artifacts")

        with self.assertRaisesRegex(OSError, "dashboard artifact read failed"):
            store.list_keys("scheduled_outputs/2026-07-21/")


if __name__ == "__main__":
    unittest.main()
