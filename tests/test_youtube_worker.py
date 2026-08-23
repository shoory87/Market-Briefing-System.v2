from __future__ import annotations

from io import BytesIO
import hashlib
import json
import unittest
import zipfile

from market_briefing.publication_models import (
    PublicationAsset,
    PublicationManifest,
    PublicationPackage,
    canonical_content_hash,
)
from market_briefing.publication_storage import PublicationStorageError
from market_briefing.youtube_models import YouTubeManifest
from market_briefing.youtube_renderer import YouTubeRenderError
from market_briefing.youtube_worker import (
    YouTubeBuildError,
    YouTubeBuildRequest,
    YouTubeBuildServices,
    build_youtube_publication,
)
from tests.test_instagram_worker import MemoryStore
from tests.test_youtube_models import _rich_publication_payload


class YouTubeWorkerTests(unittest.TestCase):
    def test_worker_writes_five_assets_and_manifest_last_without_source_mutation(
        self,
    ) -> None:
        objects, prefix = _base_objects()
        original = dict(objects)
        store = MemoryStore(objects)

        manifest = build_youtube_publication(
            YouTubeBuildRequest(publication_prefix=prefix),
            YouTubeBuildServices(
                reader=store,
                writer=store,
                existing_reader=store,
            ),
        )

        self.assertEqual(manifest.status, "QA_PASS")
        self.assertEqual(len(manifest.assets), 5)
        self.assertEqual(
            {asset.kind for asset in manifest.assets},
            {
                "package_json",
                "long_script",
                "shorts_script",
                "video_prompt",
                "package_zip",
            },
        )
        self.assertEqual(len(store.calls), 6)
        self.assertTrue(store.calls[-1][0].endswith("youtube_manifest.json"))
        self.assertEqual(
            YouTubeManifest.model_validate_json(store.calls[-1][1]),
            manifest,
        )
        self.assertEqual({key: store.objects[key] for key in original}, original)
        self.assertEqual(
            store.read_limits[:2],
            [
                (prefix + "/publication_package.json", 2 * 1024 * 1024),
                (prefix + "/publication_manifest.json", 2 * 1024 * 1024),
            ],
        )

        package_payload = next(
            payload
            for key, payload, _ in store.calls
            if key.endswith("youtube_package.json")
        )
        package = json.loads(package_payload.decode("utf-8"))
        self.assertEqual(
            manifest.immutable_prefix,
            "/".join(
                (
                    prefix,
                    "youtube",
                    package["adapter_version"],
                    package["package_hash"],
                )
            ),
        )

    def test_zip_and_repeated_build_are_byte_deterministic(self) -> None:
        stores = []
        manifests = []
        for _ in range(2):
            objects, prefix = _base_objects()
            store = MemoryStore(objects)
            manifests.append(
                build_youtube_publication(
                    YouTubeBuildRequest(publication_prefix=prefix),
                    YouTubeBuildServices(
                        reader=store,
                        writer=store,
                        existing_reader=store,
                    ),
                )
            )
            stores.append(store)

        self.assertEqual(manifests[0], manifests[1])
        self.assertEqual(stores[0].calls, stores[1].calls)
        zip_payload = next(
            payload
            for key, payload, _ in stores[0].calls
            if key.endswith("youtube-package.zip")
        )
        with zipfile.ZipFile(BytesIO(zip_payload)) as archive:
            self.assertEqual(
                archive.namelist(),
                [
                    "long_script.md",
                    "shorts_script.md",
                    "video_prompt.md",
                    "youtube_package.json",
                ],
            )
            self.assertTrue(
                all(
                    info.date_time == (1980, 1, 1, 0, 0, 0)
                    for info in archive.infolist()
                )
            )
            self.assertTrue(
                all(
                    info.compress_type == zipfile.ZIP_STORED
                    for info in archive.infolist()
                )
            )

    def test_render_failure_writes_nothing(self) -> None:
        objects, prefix = _base_objects()
        store = MemoryStore(objects)

        def fail_renderer(package):
            del package
            raise YouTubeRenderError("fixture_youtube_render_failed")

        with self.assertRaisesRegex(
            YouTubeRenderError,
            "fixture_youtube_render_failed",
        ):
            build_youtube_publication(
                YouTubeBuildRequest(publication_prefix=prefix),
                YouTubeBuildServices(
                    reader=store,
                    writer=store,
                    existing_reader=store,
                    artifact_renderer=fail_renderer,
                ),
            )

        self.assertEqual(store.calls, [])
        self.assertFalse(any("/youtube/" in key for key in store.objects))

    def test_partial_write_failure_never_writes_completed_manifest(self) -> None:
        objects, prefix = _base_objects()

        class FailingStore(MemoryStore):
            def write_create_only(self, key, payload, content_type):
                if len(self.calls) >= 2:
                    raise PublicationStorageError("fixture_write_failed")
                super().write_create_only(key, payload, content_type)

        store = FailingStore(objects)
        with self.assertRaisesRegex(PublicationStorageError, "fixture_write_failed"):
            build_youtube_publication(
                YouTubeBuildRequest(publication_prefix=prefix),
                YouTubeBuildServices(reader=store, writer=store),
            )

        self.assertFalse(
            any(key.endswith("youtube_manifest.json") for key in store.objects)
        )

    def test_exact_retry_is_idempotent_and_different_collision_fails(self) -> None:
        objects, prefix = _base_objects()
        store = MemoryStore(objects)
        services = YouTubeBuildServices(
            reader=store,
            writer=store,
            existing_reader=store,
        )
        first = build_youtube_publication(
            YouTubeBuildRequest(publication_prefix=prefix), services
        )
        call_count = len(store.calls)
        second = build_youtube_publication(
            YouTubeBuildRequest(publication_prefix=prefix), services
        )
        self.assertEqual(first, second)
        self.assertEqual(len(store.calls), call_count)

        key = next(
            asset.object_key for asset in first.assets if asset.kind == "long_script"
        )
        store.objects[key] = b"different"
        with self.assertRaisesRegex(
            PublicationStorageError,
            "artifact_content_mismatch",
        ):
            build_youtube_publication(
                YouTubeBuildRequest(publication_prefix=prefix), services
            )

    def test_base_checksum_mismatch_is_fixed_error_and_writes_nothing(self) -> None:
        objects, prefix = _base_objects()
        manifest_key = prefix + "/publication_manifest.json"
        manifest = json.loads(objects[manifest_key].decode("utf-8"))
        manifest["package_checksum"] = "0" * 64
        objects[manifest_key] = _json_bytes(manifest)
        store = MemoryStore(objects)

        with self.assertRaisesRegex(
            YouTubeBuildError,
            "base_package_checksum_mismatch",
        ):
            build_youtube_publication(
                YouTubeBuildRequest(publication_prefix=prefix),
                YouTubeBuildServices(reader=store, writer=store),
            )
        self.assertEqual(store.calls, [])


def _base_objects(
    *,
    briefing_type: str = "weekly_strategy_report",
) -> tuple[dict[str, bytes], str]:
    payload = _rich_publication_payload()
    payload["identity"]["briefing_type"] = briefing_type
    if briefing_type == "monthly_strategy_report":
        payload["editorial"]["title"] = "월간 전략 리포트"
    package = PublicationPackage.model_validate(payload)
    content_hash = canonical_content_hash(package)
    identity = package.identity.model_copy(update={"content_hash": content_hash})
    prefix = "/".join(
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
        object_key=f"{prefix}/report.html",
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
        immutable_prefix=prefix,
        package_checksum=hashlib.sha256(package_bytes).hexdigest(),
        assets=(asset,),
    )
    return (
        {
            prefix + "/publication_package.json": package_bytes,
            prefix + "/publication_manifest.json": _json_bytes(
                manifest.model_dump(mode="json")
            ),
            prefix + "/report.html": html,
        },
        prefix,
    )


def _json_bytes(payload: object) -> bytes:
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        indent=2,
    ).encode("utf-8")


if __name__ == "__main__":
    unittest.main()
