from __future__ import annotations

from io import BytesIO
from fnmatch import fnmatchcase
import hashlib
import json
from pathlib import Path
import struct
import unittest
import zipfile
import zlib

from market_briefing.instagram_models import InstagramManifest
from market_briefing.instagram_worker import (
    InstagramBuildError,
    InstagramBuildRequest,
    InstagramBuildServices,
    build_instagram_publication,
)
from market_briefing.publication_models import (
    PublicationAsset,
    PublicationManifest,
    PublicationSection,
    canonical_content_hash,
)
from market_briefing.publication_storage import PublicationStorageError
from market_briefing.renderer.instagram import (
    InstagramImageError,
    InstagramRenderResult,
)
from tests.test_publication_html_renderer import _package


class MemoryStore:
    def __init__(self, objects: dict[str, bytes]) -> None:
        self.objects = dict(objects)
        self.calls: list[tuple[str, bytes, str]] = []
        self.read_limits: list[tuple[str, int | None]] = []
        self.list_limits: list[tuple[str, int | None]] = []
        self.list_globs: list[str | None] = []

    def read_bytes(self, key: str, *, max_bytes: int | None = None) -> bytes:
        self.read_limits.append((key, max_bytes))
        try:
            return self.objects[key]
        except KeyError as exc:
            raise PublicationStorageError("missing_publication_artifact") from exc

    def read_text(self, key: str) -> str:
        return self.read_bytes(key).decode("utf-8")

    def list_keys(
        self,
        prefix: str,
        *,
        max_keys: int | None = None,
        match_glob: str | None = None,
    ) -> tuple[str, ...]:
        self.list_limits.append((prefix, max_keys))
        self.list_globs.append(match_glob)
        keys = tuple(
            sorted(
                key
                for key in self.objects
                if key.startswith(prefix)
                and (match_glob is None or fnmatchcase(key, match_glob))
            )
        )
        return keys if max_keys is None else keys[:max_keys]

    def write_create_only(
        self, key: str, payload: bytes, content_type: str
    ) -> None:
        if key in self.objects:
            raise PublicationStorageError("artifact_already_exists")
        self.objects[key] = payload
        self.calls.append((key, payload, content_type))


class DeterministicImageEngine:
    def __init__(self, *, fail_after: int | None = None) -> None:
        self.calls: list[tuple[str, int, int]] = []
        self.fail_after = fail_after
        self.enter_count = 0
        self.exit_count = 0

    def __enter__(self):
        self.enter_count += 1
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        del exc_type, exc, traceback
        self.exit_count += 1

    def render(self, html: str, width: int, height: int) -> InstagramRenderResult:
        self.calls.append((html, width, height))
        if self.fail_after is not None and len(self.calls) >= self.fail_after:
            raise InstagramImageError("fixture_render_failed")
        marker = hashlib.sha256(html.encode("utf-8")).digest()
        return InstagramRenderResult(
            png=_png(width, height, marker),
            overflow_x=False,
            overflow_y=False,
        )


class InstagramWorkerTests(unittest.TestCase):
    def test_worker_writes_complete_package_manifest_last(self) -> None:
        objects, base_prefix = _base_objects()
        original = dict(objects)
        store = MemoryStore(objects)

        engine = DeterministicImageEngine()
        manifest = build_instagram_publication(
            InstagramBuildRequest(publication_prefix=base_prefix),
            InstagramBuildServices(
                reader=store,
                writer=store,
                existing_reader=store,
                image_engine=engine,
            ),
        )

        self.assertEqual(manifest.status, "QA_PASS")
        self.assertEqual((engine.enter_count, engine.exit_count), (1, 1))
        self.assertEqual(len([a for a in manifest.assets if a.kind == "card_png"]), 12)
        self.assertEqual(len(manifest.assets), 17)
        self.assertTrue(store.calls[-1][0].endswith("instagram_manifest.json"))
        package_call = next(
            call
            for call in store.calls
            if call[0].endswith("instagram_package.json")
        )
        instagram_package = json.loads(package_call[1].decode("utf-8"))
        self.assertEqual(
            manifest.immutable_prefix,
            "/".join(
                (
                    base_prefix,
                    "instagram",
                    instagram_package["renderer_version"],
                    instagram_package["package_hash"],
                )
            ),
        )
        self.assertEqual(
            InstagramManifest.model_validate_json(store.calls[-1][1]),
            manifest,
        )
        self.assertEqual(
            {key: store.objects[key] for key in original},
            original,
        )

    def test_zip_and_repeated_build_are_byte_deterministic(self) -> None:
        manifests = []
        stores = []
        for _ in range(2):
            objects, base_prefix = _base_objects()
            store = MemoryStore(objects)
            manifests.append(
                build_instagram_publication(
                    InstagramBuildRequest(publication_prefix=base_prefix),
                    InstagramBuildServices(
                        reader=store,
                        writer=store,
                        existing_reader=store,
                        image_engine=DeterministicImageEngine(),
                    ),
                )
            )
            stores.append(store)

        self.assertEqual(manifests[0], manifests[1])
        self.assertEqual(stores[0].calls, stores[1].calls)
        zip_payload = next(
            payload
            for key, payload, _ in stores[0].calls
            if key.endswith("instagram-package.zip")
        )
        with zipfile.ZipFile(BytesIO(zip_payload)) as archive:
            infos = archive.infolist()
            self.assertIn("instagram_package.json", archive.namelist())
            self.assertIn("4x5/carousel-01.png", archive.namelist())
            self.assertTrue(all(info.date_time == (1980, 1, 1, 0, 0, 0) for info in infos))

    def test_render_failure_writes_nothing(self) -> None:
        objects, base_prefix = _base_objects()
        store = MemoryStore(objects)

        with self.assertRaisesRegex(InstagramImageError, "fixture_render_failed"):
            build_instagram_publication(
                InstagramBuildRequest(publication_prefix=base_prefix),
                InstagramBuildServices(
                    reader=store,
                    writer=store,
                    existing_reader=store,
                    image_engine=DeterministicImageEngine(fail_after=3),
                ),
            )

        self.assertEqual(store.calls, [])
        self.assertFalse(any("/instagram/" in key for key in store.objects))

    def test_base_checksum_mismatch_is_fixed_error_and_writes_nothing(self) -> None:
        objects, base_prefix = _base_objects()
        manifest_key = f"{base_prefix}/publication_manifest.json"
        manifest = json.loads(objects[manifest_key].decode("utf-8"))
        manifest["package_checksum"] = "0" * 64
        objects[manifest_key] = _json_bytes(manifest)
        store = MemoryStore(objects)

        with self.assertRaisesRegex(
            InstagramBuildError, "base_package_checksum_mismatch"
        ):
            build_instagram_publication(
                InstagramBuildRequest(publication_prefix=base_prefix),
                InstagramBuildServices(
                    reader=store,
                    writer=store,
                    existing_reader=store,
                    image_engine=DeterministicImageEngine(),
                ),
            )

        self.assertEqual(store.calls, [])

    def test_base_package_and_manifest_assets_must_match(self) -> None:
        objects, base_prefix = _base_objects()
        package_key = f"{base_prefix}/publication_package.json"
        manifest_key = f"{base_prefix}/publication_manifest.json"
        package = json.loads(objects[package_key].decode("utf-8"))
        package["channel_assets"] = []
        objects[package_key] = _json_bytes(package)
        manifest = json.loads(objects[manifest_key].decode("utf-8"))
        manifest["package_checksum"] = hashlib.sha256(
            objects[package_key]
        ).hexdigest()
        objects[manifest_key] = _json_bytes(manifest)
        store = MemoryStore(objects)

        with self.assertRaisesRegex(
            InstagramBuildError,
            "base_asset_contract_mismatch",
        ):
            build_instagram_publication(
                InstagramBuildRequest(publication_prefix=base_prefix),
                InstagramBuildServices(
                    reader=store,
                    writer=store,
                    existing_reader=store,
                    image_engine=DeterministicImageEngine(),
                ),
            )

        self.assertEqual(store.calls, [])

    def test_exact_retry_is_idempotent(self) -> None:
        objects, base_prefix = _base_objects()
        store = MemoryStore(objects)
        services = InstagramBuildServices(
            reader=store,
            writer=store,
            existing_reader=store,
            image_engine=DeterministicImageEngine(),
        )
        first = build_instagram_publication(
            InstagramBuildRequest(publication_prefix=base_prefix), services
        )
        call_count = len(store.calls)
        second = build_instagram_publication(
            InstagramBuildRequest(publication_prefix=base_prefix), services
        )

        self.assertEqual(first, second)
        self.assertEqual(len(store.calls), call_count)


def _base_objects(
    *,
    briefing_type: str = "weekly_strategy_report",
    include_context_card: bool = False,
) -> tuple[dict[str, bytes], str]:
    package = _package(briefing_type=briefing_type)
    if include_context_card:
        context = PublicationSection(
            section_id="industry-capex",
            title="산업과 CAPEX 흐름",
            lines=(
                "설비투자와 발주 흐름이 실적 가시성으로 연결되는지 확인합니다.",
            ),
            analyst_comment=(
                "단기 뉴스보다 실제 발주와 거래대금의 동행 여부가 중요합니다."
            ),
            data_refs=("capex_orders",),
        )
        package = package.model_copy(
            update={
                "editorial": package.editorial.model_copy(
                    update={
                        "sections": package.editorial.sections + (context,)
                    }
                )
            }
        )
    content_hash = canonical_content_hash(package)
    identity = package.identity.model_copy(update={"content_hash": content_hash})
    base_prefix = "/".join(
        (
            "publications",
            identity.date_kst.isoformat(),
            identity.briefing_type,
            identity.namespace,
            identity.content_hash,
        )
    )
    html = b"<!doctype html><main>approved</main>"
    asset = PublicationAsset(
        channel="html",
        asset_id="report_html",
        format="html",
        object_key=f"{base_prefix}/report.html",
        mime_type="text/html; charset=utf-8",
        checksum=hashlib.sha256(html).hexdigest(),
        generation_status="GENERATED",
        qa_status="QA_PASS",
    )
    package = package.model_copy(
        update={"identity": identity, "channel_assets": (asset,)}
    )
    package_bytes = _json_bytes(package.model_dump(mode="json"))
    manifest = PublicationManifest(
        schema_version="publication_manifest.v1",
        identity=identity,
        status="QA_PASS",
        immutable_prefix=base_prefix,
        package_checksum=hashlib.sha256(package_bytes).hexdigest(),
        assets=(asset,),
    )
    return (
        {
            f"{base_prefix}/publication_package.json": package_bytes,
            f"{base_prefix}/publication_manifest.json": _json_bytes(
                manifest.model_dump(mode="json")
            ),
            f"{base_prefix}/report.html": html,
        },
        base_prefix,
    )


def _json_bytes(payload: object) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, indent=2
    ).encode("utf-8")


def _png(width: int, height: int, marker: bytes) -> bytes:
    ihdr = struct.pack(">II", width, height) + b"\x01\x00\x00\x00\x00"
    row_bytes = (width + 7) // 8
    row = (marker * ((row_bytes // len(marker)) + 1))[:row_bytes]
    scanlines = (b"\x00" + row) * height
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(scanlines))
        + _png_chunk(b"IEND", b"")
    )


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    checksum = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return (
        struct.pack(">I", len(data))
        + chunk_type
        + data
        + struct.pack(">I", checksum)
    )


if __name__ == "__main__":
    unittest.main()
