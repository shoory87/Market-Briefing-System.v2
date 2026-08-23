from __future__ import annotations

from io import BytesIO
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import tempfile
from unittest.mock import patch
import unittest
import zipfile

from market_briefing.dashboard_publications import DashboardPublicationIdentity
from market_briefing.dashboard_youtube import (
    DashboardYouTubeError,
    DashboardYouTubeRepository,
)
from market_briefing.youtube_builder import build_youtube_package
from market_briefing.publication_storage import LocalPublicationArtifactStore
from market_briefing.youtube_worker import (
    YouTubeBuildRequest,
    YouTubeBuildServices,
    build_youtube_publication,
)
from market_briefing.youtube_models import YouTubePackage, canonical_youtube_hash
from tests.test_instagram_worker import MemoryStore
from tests.test_youtube_worker import _base_objects


class DashboardYouTubeTests(unittest.TestCase):
    def test_repository_loads_current_package_and_allowlisted_assets(self) -> None:
        store, _, identity, manifest = _completed_store()
        repository = DashboardYouTubeRepository(store, "publications")

        bundle = repository.load(identity)
        long_script = repository.read_asset(identity, "long-script")
        package_zip = repository.read_asset(identity, "youtube-package-zip")

        self.assertEqual(bundle.package.base_identity.content_hash, identity.content_hash)
        self.assertEqual(bundle.manifest, manifest)
        self.assertEqual(bundle.prefix, manifest.immutable_prefix)
        self.assertEqual(len(bundle.manifest.assets), 5)
        self.assertTrue(long_script.decode("utf-8").endswith("\n"))
        self.assertTrue(package_zip.startswith(b"PK"))

    def test_local_store_build_and_dashboard_load_are_compatible(self) -> None:
        objects, prefix = _base_objects()
        identity = _identity(prefix)
        with tempfile.TemporaryDirectory() as tmp:
            store = LocalPublicationArtifactStore(Path(tmp))
            for key, payload in objects.items():
                store.write_create_only(key, payload, "application/json")
            manifest = build_youtube_publication(
                YouTubeBuildRequest(publication_prefix=prefix),
                YouTubeBuildServices(reader=store, writer=store, existing_reader=store),
            )

            bundle = DashboardYouTubeRepository(store, "publications").load(identity)

        self.assertEqual(bundle.manifest, manifest)

    def test_root_and_asset_ids_reject_traversal(self) -> None:
        store, _, identity, _ = _completed_store()

        with self.assertRaisesRegex(ValueError, "invalid publication root prefix"):
            DashboardYouTubeRepository(store, "../publications")
        for asset_id in ("../../publication_package.json", "unknown"):
            with self.subTest(asset_id=asset_id):
                with self.assertRaisesRegex(
                    DashboardYouTubeError,
                    "invalid_asset_id",
                ):
                    DashboardYouTubeRepository(
                        store,
                        "publications",
                    ).read_asset(identity, asset_id)

    def test_falls_back_to_valid_previous_adapter_when_current_is_absent(self) -> None:
        store, _, identity, manifest = _completed_store()
        previous_adapter = _adapter_from_manifest(manifest)
        bad_prefix = "/".join(
            (
                manifest.immutable_prefix.split("/youtube/")[0],
                "youtube",
                "zz-invalid-adapter",
                "f" * 64,
            )
        )
        store.objects[bad_prefix + "/youtube_package.json"] = b"{}\n"
        store.objects[bad_prefix + "/youtube_manifest.json"] = b"{}"

        with _known_previous(previous_adapter):
            bundle = DashboardYouTubeRepository(store, "publications").load(identity)

        self.assertEqual(bundle.package.adapter_version, previous_adapter)
        self.assertEqual(bundle.manifest, manifest)

    def test_manifest_discovery_is_bounded(self) -> None:
        class TrackingStore(MemoryStore):
            def __init__(self, objects):
                super().__init__(objects)
                self.read_keys = []

            def read_bytes(self, key, *, max_bytes=None):
                self.read_keys.append(key)
                return super().read_bytes(key, max_bytes=max_bytes)

        objects, prefix = _base_objects()
        store = TrackingStore(objects)
        for index in range(80):
            candidate = "/".join(
                (
                    prefix,
                    "youtube",
                    f"zz-adapter-{index:03d}",
                    f"{index:064x}",
                )
            )
            store.objects[candidate + "/youtube_manifest.json"] = b"{}"

        with self.assertRaisesRegex(
            DashboardYouTubeError,
            "invalid_youtube_contract",
        ):
            DashboardYouTubeRepository(store, "publications").load(
                _identity(prefix)
            )

        candidate_package_reads = [
            key
            for key in store.read_keys
            if "/youtube/" in key and key.endswith("/youtube_package.json")
        ]
        self.assertEqual(len(candidate_package_reads), 64)

    def test_repository_requests_bounded_lists_and_reads(self) -> None:
        store, _, identity, _ = _completed_store()
        store.read_limits.clear()
        store.list_limits.clear()

        repository = DashboardYouTubeRepository(store, "publications")
        repository.read_asset(identity, "youtube-package-zip")

        self.assertTrue(store.list_limits)
        self.assertTrue(all(limit is not None for _, limit in store.list_limits))
        self.assertTrue(store.read_limits)
        self.assertTrue(all(limit is not None for _, limit in store.read_limits))
        self.assertLessEqual(max(limit for _, limit in store.read_limits), 8 * 1024 * 1024)

    def test_previous_adapter_rejects_duration_and_chapter_redistribution(self) -> None:
        store, prefix, identity, manifest = _completed_store()
        previous_adapter = _adapter_from_manifest(manifest)

        def mutate(package):
            segments = package["editorial"]["long_script"]["segments"]
            segments[0]["estimated_seconds"] += 5
            segments[1]["estimated_seconds"] -= 5
            start = 0
            for chapter, segment in zip(
                package["editorial"]["chapters"],
                segments,
            ):
                chapter["start_seconds"] = start
                chapter["timecode"] = f"{start // 60:02d}:{start % 60:02d}"
                start += segment["estimated_seconds"]

        _rewrite_package(store, prefix, manifest, mutate)

        with _known_previous(previous_adapter):
            with self.assertRaisesRegex(
                DashboardYouTubeError,
                "invalid_youtube_contract",
            ):
                DashboardYouTubeRepository(store, "publications").load(identity)

    def test_non_manifest_objects_do_not_hide_previous_manifest_discovery(self) -> None:
        store, prefix, identity, previous_manifest = _completed_store()
        previous_adapter = _adapter_from_manifest(previous_manifest)
        for index in range(64):
            store.objects[
                f"{prefix}/youtube/000-junk-{index:03d}/payload.bin"
            ] = b"junk"

        with _known_previous(previous_adapter):
            bundle = DashboardYouTubeRepository(store, "publications").load(identity)

        self.assertEqual(bundle.manifest, previous_manifest)
        self.assertTrue(any(glob for glob in store.list_globs))

    def test_previous_adapter_rejects_ungrounded_chapter_title(self) -> None:
        store, prefix, identity, manifest = _completed_store()
        previous_adapter = _adapter_from_manifest(manifest)

        def mutate(package):
            package["editorial"]["chapters"][0]["title"] = "수익률 999% 확정"

        _rewrite_package(store, prefix, manifest, mutate)

        with _known_previous(previous_adapter):
            with self.assertRaisesRegex(
                DashboardYouTubeError,
                "invalid_youtube_contract",
            ):
                DashboardYouTubeRepository(store, "publications").load(identity)

    def test_invalid_current_adapter_fails_closed_without_old_fallback(self) -> None:
        objects, prefix = _base_objects()
        store = MemoryStore(objects)
        with patch(
            "market_briefing.youtube_worker.youtube_adapter_version",
            return_value="youtube-adapter.v0",
        ):
            build_youtube_publication(
                YouTubeBuildRequest(publication_prefix=prefix),
                YouTubeBuildServices(reader=store, writer=store, existing_reader=store),
            )
        current = build_youtube_publication(
            YouTubeBuildRequest(publication_prefix=prefix),
            YouTubeBuildServices(reader=store, writer=store, existing_reader=store),
        )
        identity = _identity(prefix)
        store.objects[current.immutable_prefix + "/youtube_package.json"] = b"{}"

        with self.assertRaisesRegex(
            DashboardYouTubeError,
            "invalid_youtube_contract",
        ):
            DashboardYouTubeRepository(store, "publications").load(identity)

    def test_base_identity_hash_and_asset_contract_tamper_fail_closed(self) -> None:
        for tamper in (
            "base_hash",
            "missing_asset",
            "wrong_mime",
            "failed_generation",
        ):
            store, prefix, identity, manifest = _completed_store()
            if tamper == "base_hash":
                key = prefix + "/publication_package.json"
                package = json.loads(store.objects[key].decode("utf-8"))
                package["editorial"]["summary"] += " tampered"
                store.objects[key] = _json_bytes(package)
            else:
                manifest_key = manifest.immutable_prefix + "/youtube_manifest.json"
                payload = json.loads(store.objects[manifest_key].decode("utf-8"))
                if tamper == "missing_asset":
                    payload["assets"].pop()
                elif tamper == "wrong_mime":
                    payload["assets"][0]["mime_type"] = "text/plain"
                else:
                    payload["assets"][0]["generation_status"] = "FAILED"
                store.objects[manifest_key] = _json_bytes(payload)
            with self.subTest(tamper=tamper):
                with self.assertRaisesRegex(
                    DashboardYouTubeError,
                    "invalid_youtube_contract",
                ):
                    DashboardYouTubeRepository(store, "publications").load(identity)

    def test_rejects_canonically_rehashed_package_that_differs_from_rebuild(self) -> None:
        store, prefix, identity, manifest = _completed_store()
        old_prefix = manifest.immutable_prefix
        package = json.loads(
            store.objects[old_prefix + "/youtube_package.json"].decode("utf-8")
        )
        package["editorial"]["description"] += " 변조"
        seed = YouTubePackage.model_validate(package)
        package["package_hash"] = canonical_youtube_hash(seed)
        package_bytes = _json_bytes(package) + b"\n"
        new_prefix = "/".join(
            (
                prefix,
                "youtube",
                package["adapter_version"],
                package["package_hash"],
            )
        )
        manifest_payload = json.loads(
            store.objects[old_prefix + "/youtube_manifest.json"].decode("utf-8")
        )
        manifest_payload["immutable_prefix"] = new_prefix
        manifest_payload["package_checksum"] = hashlib.sha256(
            package_bytes
        ).hexdigest()
        for asset in manifest_payload["assets"]:
            old_key = asset["object_key"]
            new_key = old_key.replace(old_prefix + "/", new_prefix + "/", 1)
            payload = (
                package_bytes
                if asset["asset_id"] == "youtube-package-json"
                else store.objects[old_key]
            )
            store.objects[new_key] = payload
            asset["object_key"] = new_key
            asset["checksum"] = hashlib.sha256(payload).hexdigest()
        store.objects[new_prefix + "/youtube_manifest.json"] = _json_bytes(
            manifest_payload
        )
        for key in tuple(store.objects):
            if key.startswith(old_prefix + "/"):
                del store.objects[key]

        with self.assertRaisesRegex(
            DashboardYouTubeError,
            "invalid_youtube_contract",
        ):
            DashboardYouTubeRepository(store, "publications").load(identity)

    def test_package_and_asset_checksum_tamper_fail_closed(self) -> None:
        store, _, identity, manifest = _completed_store()
        package_key = manifest.immutable_prefix + "/youtube_package.json"
        store.objects[package_key] += b" "
        with self.assertRaisesRegex(
            DashboardYouTubeError,
            "invalid_youtube_contract",
        ):
            DashboardYouTubeRepository(store, "publications").load(identity)

        store, _, identity, manifest = _completed_store()
        asset = next(item for item in manifest.assets if item.asset_id == "long-script")
        store.objects[asset.object_key] += b"tampered"
        with self.assertRaisesRegex(
            DashboardYouTubeError,
            "asset_checksum_mismatch",
        ):
            DashboardYouTubeRepository(store, "publications").read_asset(
                identity,
                "long-script",
            )

    def test_current_markdown_requires_canonical_renderer_bytes(self) -> None:
        store, _, identity, manifest = _completed_store()
        _replace_asset(
            store,
            manifest.immutable_prefix,
            "long-script",
            b"# unrelated but safe review\n",
        )

        with self.assertRaisesRegex(
            DashboardYouTubeError,
            "asset_content_mismatch",
        ):
            DashboardYouTubeRepository(store, "publications").read_asset(
                identity,
                "long-script",
            )

    def test_current_zip_requires_canonical_deterministic_bytes(self) -> None:
        store, _, identity, manifest = _completed_store()
        entries = {
            asset.object_key.rsplit("/", 1)[-1]: store.objects[asset.object_key]
            for asset in manifest.assets
            if asset.kind != "package_zip"
        }
        output = BytesIO()
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED) as archive:
            for name in reversed(tuple(entries)):
                archive.writestr(name, entries[name])
        _replace_asset(
            store,
            manifest.immutable_prefix,
            "youtube-package-zip",
            output.getvalue(),
        )

        with self.assertRaisesRegex(
            DashboardYouTubeError,
            "asset_content_mismatch",
        ):
            DashboardYouTubeRepository(store, "publications").read_asset(
                identity,
                "youtube-package-zip",
            )

    def test_previous_markdown_rejects_unrelated_safe_claims(self) -> None:
        store, _, identity, manifest = _completed_store()
        previous_adapter = _adapter_from_manifest(manifest)
        _replace_asset(
            store,
            manifest.immutable_prefix,
            "long-script",
            b"# unrelated previous review\n",
        )

        with _known_previous(previous_adapter):
            with self.assertRaisesRegex(
                DashboardYouTubeError,
                "asset_content_mismatch",
            ):
                DashboardYouTubeRepository(store, "publications").read_asset(
                    identity,
                    "long-script",
                )

    def test_text_assets_reject_invalid_utf8_and_oversize_after_checksum(self) -> None:
        for payload in (b"\xff\xfe", b"x" * (2 * 1024 * 1024 + 1)):
            store, _, identity, manifest = _completed_store()
            _replace_asset(store, manifest.immutable_prefix, "long-script", payload)
            with self.subTest(size=len(payload)):
                with self.assertRaisesRegex(
                    DashboardYouTubeError,
                    "invalid_youtube_asset",
                ):
                    DashboardYouTubeRepository(store, "publications").read_asset(
                        identity,
                        "long-script",
                    )

    def test_zip_rejects_invalid_archive_and_traversal_after_checksum(self) -> None:
        traversal = BytesIO()
        with zipfile.ZipFile(
            traversal,
            "w",
            compression=zipfile.ZIP_DEFLATED,
        ) as archive:
            archive.writestr("../escape.txt", b"unsafe")
        for payload in (
            b"not-a-zip",
            traversal.getvalue(),
            b"x" * (8 * 1024 * 1024 + 1),
        ):
            store, _, identity, manifest = _completed_store()
            _replace_asset(
                store,
                manifest.immutable_prefix,
                "youtube-package-zip",
                payload,
            )
            with self.subTest(size=len(payload)):
                with self.assertRaisesRegex(
                    DashboardYouTubeError,
                    "invalid_youtube_zip",
                ):
                    DashboardYouTubeRepository(store, "publications").read_asset(
                        identity,
                        "youtube-package-zip",
                    )


def _completed_store() -> tuple[
    MemoryStore,
    str,
    DashboardPublicationIdentity,
    object,
]:
    objects, prefix = _base_objects()
    store = MemoryStore(objects)
    manifest = build_youtube_publication(
        YouTubeBuildRequest(publication_prefix=prefix),
        YouTubeBuildServices(reader=store, writer=store, existing_reader=store),
    )
    return store, prefix, _identity(prefix), manifest


def _identity(prefix: str) -> DashboardPublicationIdentity:
    parts = prefix.split("/")
    return DashboardPublicationIdentity(
        date_kst=parts[-4],
        briefing_type=parts[-3],
        namespace=parts[-2],
        content_hash=parts[-1],
    )


def _replace_asset(
    store: MemoryStore,
    immutable_prefix: str,
    asset_id: str,
    payload: bytes,
) -> None:
    manifest_key = immutable_prefix + "/youtube_manifest.json"
    manifest = json.loads(store.objects[manifest_key].decode("utf-8"))
    asset = next(item for item in manifest["assets"] if item["asset_id"] == asset_id)
    store.objects[asset["object_key"]] = payload
    asset["checksum"] = hashlib.sha256(payload).hexdigest()
    store.objects[manifest_key] = _json_bytes(manifest)


def _rewrite_package(store, base_prefix, manifest, mutate) -> None:
    old_prefix = manifest.immutable_prefix
    package = json.loads(
        store.objects[old_prefix + "/youtube_package.json"].decode("utf-8")
    )
    mutate(package)
    seed = YouTubePackage.model_validate(package)
    package["package_hash"] = canonical_youtube_hash(seed)
    package_bytes = _json_bytes(package) + b"\n"
    new_prefix = "/".join(
        (
            base_prefix,
            "youtube",
            package["adapter_version"],
            package["package_hash"],
        )
    )
    manifest_payload = json.loads(
        store.objects[old_prefix + "/youtube_manifest.json"].decode("utf-8")
    )
    manifest_payload["immutable_prefix"] = new_prefix
    manifest_payload["package_checksum"] = hashlib.sha256(package_bytes).hexdigest()
    for asset in manifest_payload["assets"]:
        old_key = asset["object_key"]
        new_key = old_key.replace(old_prefix + "/", new_prefix + "/", 1)
        payload = (
            package_bytes
            if asset["asset_id"] == "youtube-package-json"
            else store.objects[old_key]
        )
        store.objects[new_key] = payload
        asset["object_key"] = new_key
        asset["checksum"] = hashlib.sha256(payload).hexdigest()
    store.objects[new_prefix + "/youtube_manifest.json"] = _json_bytes(
        manifest_payload
    )
    for key in tuple(store.objects):
        if key.startswith(old_prefix + "/"):
            del store.objects[key]


def _json_bytes(payload: object) -> bytes:
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        indent=2,
    ).encode("utf-8")


def _adapter_from_manifest(manifest) -> str:
    return manifest.immutable_prefix.split("/youtube/", 1)[1].split("/", 1)[0]


@contextmanager
def _known_previous(adapter_version: str):
    with (
        patch(
            "market_briefing.dashboard_youtube.youtube_adapter_version",
            return_value="youtube-adapter.v1-ffffffffffffffff",
        ),
        patch(
            "market_briefing.dashboard_youtube._KNOWN_PREVIOUS_ADAPTERS",
            frozenset((adapter_version,)),
        ),
    ):
        yield


if __name__ == "__main__":
    unittest.main()
