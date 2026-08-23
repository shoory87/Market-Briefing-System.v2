from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from google.api_core.exceptions import PreconditionFailed, ServiceUnavailable

from market_briefing.publication_models import PublicationPackage
from market_briefing.publication_storage import (
    GcsPublicationArtifactReader,
    GcsPublicationArtifactWriter,
    LocalPublicationArtifactStore,
    PublicationStorageError,
    publication_prefix,
)
from tests.test_publication_models import _publication_payload


class FakeBlob:
    def __init__(self, name: str, payload: bytes = b"") -> None:
        self.name = name
        self.payload = payload
        self.uploads: list[dict[str, object]] = []
        self.failure: Exception | None = None
        self.byte_ranges: list[tuple[int | None, int | None]] = []

    def download_as_bytes(
        self,
        *,
        start: int | None = None,
        end: int | None = None,
    ) -> bytes:
        if self.failure:
            raise self.failure
        self.byte_ranges.append((start, end))
        return self.payload[start : None if end is None else end + 1]

    def upload_from_string(
        self,
        payload: bytes,
        *,
        content_type: str,
        if_generation_match: int,
    ) -> None:
        if self.failure:
            raise self.failure
        self.payload = payload
        self.uploads.append(
            {
                "payload": payload,
                "content_type": content_type,
                "if_generation_match": if_generation_match,
            }
        )


class FakeBucket:
    def __init__(self, blobs: dict[str, FakeBlob]) -> None:
        self.blobs = blobs

    def blob(self, key: str) -> FakeBlob:
        return self.blobs.setdefault(key, FakeBlob(key))


class FakeStorageClient:
    def __init__(self, blobs: dict[str, FakeBlob] | None = None) -> None:
        self.blobs = blobs or {}
        self.bucket_names: list[str] = []

    def bucket(self, bucket_name: str) -> FakeBucket:
        self.bucket_names.append(bucket_name)
        return FakeBucket(self.blobs)


class PublicationStorageTests(unittest.TestCase):
    def test_publication_prefix_is_content_addressed(self) -> None:
        package = PublicationPackage.model_validate(_publication_payload())

        self.assertEqual(
            publication_prefix(package),
            "publications/2026-08-03/weekly_strategy_report/"
            "market-briefing-weekly-strategy-report-abc12/" + "c" * 64,
        )

    def test_local_store_writes_once_and_reads_bytes_and_text(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = LocalPublicationArtifactStore(Path(tmp))
            store.write_create_only("publications/report.html", b"hello", "text/html")

            self.assertEqual(
                store.read_bytes("publications/report.html"),
                b"hello",
            )
            self.assertEqual(
                store.read_text("publications/report.html"),
                "hello",
            )
            with self.assertRaises(PublicationStorageError) as captured:
                store.write_create_only(
                    "publications/report.html",
                    b"changed",
                    "text/html",
                )

            self.assertEqual(captured.exception.code, "artifact_already_exists")
            self.assertEqual(
                store.read_bytes("publications/report.html"),
                b"hello",
            )

    def test_local_store_rejects_unsafe_keys(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = LocalPublicationArtifactStore(Path(tmp))
            for key in (
                "publications/../secret",
                "/absolute/report.html",
                "publications\\report.html",
                "publications//report.html",
            ):
                with self.subTest(key=key):
                    with self.assertRaisesRegex(
                        ValueError,
                        "invalid publication object key",
                    ):
                        store.read_bytes(key)

    def test_local_list_keys_supports_bounded_glob_filtering(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = LocalPublicationArtifactStore(Path(tmp))
            for index in range(5):
                store.write_create_only(
                    f"publications/youtube/{index}/youtube_manifest.json",
                    b"{}",
                    "application/json",
                )
                store.write_create_only(
                    f"publications/youtube/{index}/asset.md",
                    b"text",
                    "text/markdown",
                )

            keys = store.list_keys(
                "publications/youtube/",
                max_keys=2,
                match_glob="publications/youtube/**/youtube_manifest.json",
            )

        self.assertEqual(len(keys), 2)
        self.assertTrue(all(key.endswith("youtube_manifest.json") for key in keys))

    def test_gcs_writer_uses_create_only_precondition(self) -> None:
        client = FakeStorageClient()
        writer = GcsPublicationArtifactWriter(client, "briefing-artifacts")

        writer.write_create_only(
            "publications/report.html",
            b"html",
            "text/html; charset=utf-8",
        )

        blob = client.blobs["publications/report.html"]
        self.assertEqual(
            blob.uploads,
            [
                {
                    "payload": b"html",
                    "content_type": "text/html; charset=utf-8",
                    "if_generation_match": 0,
                }
            ],
        )

    def test_local_and_gcs_readers_enforce_byte_limits_before_full_read(self) -> None:
        key = "publications/package.json"
        with tempfile.TemporaryDirectory() as tmp:
            local = LocalPublicationArtifactStore(Path(tmp))
            local.write_create_only(key, b"0123456789", "application/json")
            with self.assertRaisesRegex(
                PublicationStorageError,
                "publication_artifact_too_large",
            ):
                local.read_bytes(key, max_bytes=4)

        blob = FakeBlob(key, b"0123456789")
        reader = GcsPublicationArtifactReader(
            FakeStorageClient({key: blob}),
            "briefing-artifacts",
        )
        with self.assertRaisesRegex(
            PublicationStorageError,
            "publication_artifact_too_large",
        ):
            reader.read_bytes(key, max_bytes=4)
        self.assertEqual(blob.byte_ranges[-1], (0, 4))

    def test_gcs_writer_normalizes_generation_conflict(self) -> None:
        blob = FakeBlob("publications/report.html")
        blob.failure = PreconditionFailed("object exists")
        writer = GcsPublicationArtifactWriter(
            FakeStorageClient({blob.name: blob}),
            "briefing-artifacts",
        )

        with self.assertRaises(PublicationStorageError) as captured:
            writer.write_create_only(blob.name, b"html", "text/html")

        self.assertEqual(captured.exception.code, "artifact_already_exists")
        self.assertEqual(str(captured.exception), "artifact_already_exists")

    def test_gcs_reader_and_writer_hide_provider_error(self) -> None:
        read_blob = FakeBlob("scheduled/final.json")
        read_blob.failure = ServiceUnavailable("credential-like response")
        reader = GcsPublicationArtifactReader(
            FakeStorageClient({read_blob.name: read_blob}),
            "briefing-artifacts",
        )
        write_blob = FakeBlob("publications/report.html")
        write_blob.failure = ServiceUnavailable("credential-like response")
        writer = GcsPublicationArtifactWriter(
            FakeStorageClient({write_blob.name: write_blob}),
            "briefing-artifacts",
        )

        with self.assertRaises(PublicationStorageError) as read_error:
            reader.read_bytes(read_blob.name)
        with self.assertRaises(PublicationStorageError) as write_error:
            writer.write_create_only(write_blob.name, b"html", "text/html")

        self.assertEqual(read_error.exception.code, "publication_read_failed")
        self.assertEqual(write_error.exception.code, "publication_write_failed")
        self.assertNotIn("credential-like", str(read_error.exception))
        self.assertNotIn("credential-like", str(write_error.exception))


if __name__ == "__main__":
    unittest.main()
