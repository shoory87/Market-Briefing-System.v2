from __future__ import annotations

import hashlib
import json
import struct
import unittest
import zlib
from unittest.mock import patch

from market_briefing.dashboard_instagram import (
    DashboardInstagramError,
    DashboardInstagramRepository,
)
from market_briefing.dashboard_publications import DashboardPublicationIdentity
from market_briefing.instagram_worker import (
    InstagramBuildRequest,
    InstagramBuildServices,
    build_instagram_publication,
)
from tests.test_instagram_worker import (
    MemoryStore,
    _base_objects,
)
from market_briefing.renderer.instagram import InstagramRenderResult


class DeterministicImageEngine:
    def render(self, html: str, width: int, height: int) -> InstagramRenderResult:
        return InstagramRenderResult(
            png=_png(width, height),
            overflow_x=False,
            overflow_y=False,
        )


class DashboardInstagramTests(unittest.TestCase):
    def test_repository_loads_complete_package_and_allowlisted_assets(self) -> None:
        store, prefix, identity = _completed_store()
        repository = DashboardInstagramRepository(store, "publications")

        bundle = repository.load(identity)
        png = repository.read_asset(identity, "4x5-card-01")
        package_zip = repository.read_asset(identity, "instagram-package-zip")

        self.assertEqual(bundle.package.base_identity.content_hash, identity.content_hash)
        self.assertEqual(bundle.manifest.status, "QA_PASS")
        self.assertEqual(len(bundle.cards), 12)
        self.assertTrue(png.startswith(b"\x89PNG"))
        self.assertTrue(package_zip.startswith(b"PK"))
        self.assertTrue(bundle.prefix.startswith(prefix + "/instagram/"))
        self.assertEqual(bundle.prefix.split("/")[-2], bundle.package.renderer_version)
        self.assertEqual(bundle.prefix.split("/")[-1], bundle.package.package_hash)

    def test_repository_discovers_previous_valid_renderer_version(self) -> None:
        store, _, identity = _completed_store()
        previous_manifest_key = _instagram_manifest_key(store)

        with patch(
            "market_briefing.dashboard_instagram.instagram_renderer_version",
            return_value="instagram-renderer.v1-new-environment",
        ):
            bundle = DashboardInstagramRepository(
                store,
                "publications",
            ).load(identity)

        self.assertEqual(
            bundle.prefix + "/instagram_manifest.json",
            previous_manifest_key,
        )
        self.assertNotEqual(
            bundle.package.renderer_version,
            "instagram-renderer.v1-new-environment",
        )

    def test_repository_rejects_arbitrary_asset_id(self) -> None:
        store, _, identity = _completed_store()
        repository = DashboardInstagramRepository(store, "publications")

        with self.assertRaisesRegex(DashboardInstagramError, "invalid_asset_id"):
            repository.read_asset(identity, "../../publication_package.json")

    def test_manifest_or_asset_tamper_fails_closed(self) -> None:
        for tamper, code in (
            ("package_checksum", "invalid_instagram_contract"),
            ("asset_payload", "asset_checksum_mismatch"),
        ):
            store, prefix, identity = _completed_store()
            manifest_key = _instagram_manifest_key(store)
            manifest = json.loads(store.objects[manifest_key].decode("utf-8"))
            if tamper == "package_checksum":
                manifest["package_checksum"] = "0" * 64
                store.objects[manifest_key] = json.dumps(
                    manifest, ensure_ascii=False, sort_keys=True, indent=2
                ).encode("utf-8")
                action = lambda: DashboardInstagramRepository(
                    store, "publications"
                ).load(identity)
            else:
                key = next(
                    asset["object_key"]
                    for asset in manifest["assets"]
                    if asset["asset_id"] == "4x5-card-01"
                )
                store.objects[key] = b"tampered"
                action = lambda: DashboardInstagramRepository(
                    store, "publications"
                ).read_asset(identity, "4x5-card-01")
            with self.subTest(tamper=tamper):
                with self.assertRaisesRegex(DashboardInstagramError, code):
                    action()

    def test_missing_completed_manifest_is_unavailable(self) -> None:
        store, prefix, identity = _completed_store()
        del store.objects[_instagram_manifest_key(store)]

        with self.assertRaisesRegex(
            DashboardInstagramError, "instagram_not_available"
        ):
            DashboardInstagramRepository(store, "publications").load(identity)

    def test_card_read_rejects_checksum_matching_truncated_png(self) -> None:
        store, prefix, identity = _completed_store()
        manifest_key = _instagram_manifest_key(store)
        manifest = json.loads(store.objects[manifest_key].decode("utf-8"))
        asset = next(
            item
            for item in manifest["assets"]
            if item["asset_id"] == "4x5-card-01"
        )
        payload = b"\x89PNG\r\n\x1a\n" + _chunk(
            b"IHDR",
            struct.pack(">II", 1080, 1350) + b"\x08\x06\x00\x00\x00",
        )
        store.objects[asset["object_key"]] = payload
        asset["checksum"] = hashlib.sha256(payload).hexdigest()
        store.objects[manifest_key] = json.dumps(
            manifest,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ).encode("utf-8")

        with self.assertRaisesRegex(
            DashboardInstagramError,
            "invalid_instagram_png",
        ):
            DashboardInstagramRepository(store, "publications").read_asset(
                identity,
                "4x5-card-01",
            )

    def test_card_read_rejects_checksum_matching_wrong_dimensions(self) -> None:
        store, prefix, identity = _completed_store()
        manifest_key = _instagram_manifest_key(store)
        manifest = json.loads(store.objects[manifest_key].decode("utf-8"))
        asset = next(
            item
            for item in manifest["assets"]
            if item["asset_id"] == "4x5-card-01"
        )
        payload = _png(1080, 1080)
        store.objects[asset["object_key"]] = payload
        asset["checksum"] = hashlib.sha256(payload).hexdigest()
        store.objects[manifest_key] = json.dumps(
            manifest,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ).encode("utf-8")

        with self.assertRaisesRegex(
            DashboardInstagramError,
            "invalid_instagram_png",
        ):
            DashboardInstagramRepository(store, "publications").read_asset(
                identity,
                "4x5-card-01",
            )


def _completed_store() -> tuple[MemoryStore, str, DashboardPublicationIdentity]:
    objects, prefix = _base_objects()
    store = MemoryStore(objects)
    build_instagram_publication(
        InstagramBuildRequest(publication_prefix=prefix),
        InstagramBuildServices(
            reader=store,
            writer=store,
            existing_reader=store,
            image_engine=DeterministicImageEngine(),
        ),
    )
    parts = prefix.split("/")
    identity = DashboardPublicationIdentity(
        date_kst=parts[-4],
        briefing_type=parts[-3],
        namespace=parts[-2],
        content_hash=parts[-1],
    )
    return store, prefix, identity


def _instagram_manifest_key(store: MemoryStore) -> str:
    return next(
        key
        for key in store.objects
        if key.endswith("/instagram_manifest.json")
    )


def _png(width: int, height: int) -> bytes:
    ihdr = struct.pack(">II", width, height) + b"\x08\x00\x00\x00\x00"
    rows = (b"\x00" + (b"\x00" * width)) * height
    return b"\x89PNG\r\n\x1a\n" + b"".join(
        (
            _chunk(b"IHDR", ihdr),
            _chunk(b"IDAT", zlib.compress(rows)),
            _chunk(b"IEND", b""),
        )
    )


def _chunk(chunk_type: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + chunk_type
        + data
        + struct.pack(">I", zlib.crc32(chunk_type + data) & 0xFFFFFFFF)
    )


if __name__ == "__main__":
    unittest.main()
