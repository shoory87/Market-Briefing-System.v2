from __future__ import annotations

from datetime import datetime
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from market_briefing.jsonio import write_json_file
from market_briefing.publication_models import PublicationManifest
from market_briefing.publication_worker import (
    PublicationBuildRequest,
    PublicationBuildServices,
    build_publication,
)
from market_briefing.renderer.pdf import PublicationPdfError
from market_briefing.publication_storage import PublicationStorageError
from tests.test_publication_builder import NAMESPACE, _approved_payloads


class InMemoryReader:
    def __init__(self, objects: dict[str, bytes]) -> None:
        self.objects = objects

    def read_bytes(self, key: str) -> bytes:
        return self.objects[key]

    def read_text(self, key: str) -> str:
        return self.read_bytes(key).decode("utf-8")


class RecordingWriter:
    def __init__(self) -> None:
        self.calls: list[tuple[str, bytes, str]] = []

    def write_create_only(
        self,
        key: str,
        payload: bytes,
        content_type: str,
    ) -> None:
        self.calls.append((key, payload, content_type))


class ReplayableStore(InMemoryReader):
    def __init__(self, objects: dict[str, bytes]) -> None:
        super().__init__(dict(objects))
        self.calls: list[tuple[str, bytes, str]] = []

    def write_create_only(
        self,
        key: str,
        payload: bytes,
        content_type: str,
    ) -> None:
        if key in self.objects:
            raise PublicationStorageError("artifact_already_exists")
        self.objects[key] = payload
        self.calls.append((key, payload, content_type))


class FixturePdfEngine:
    def render(self, html: str) -> bytes:
        self.html = html
        return b"%PDF-1.7\nfixture"


class FailingPdfEngine:
    def render(self, html: str) -> bytes:
        del html
        raise PublicationPdfError("pdf_render_failed")


class PublicationWorkerTests(unittest.TestCase):
    def test_worker_writes_manifest_last_with_html_and_pdf_assets(self) -> None:
        reader = InMemoryReader(_source_objects())
        writer = RecordingWriter()

        manifest = build_publication(
            PublicationBuildRequest(
                source_prefix=f"scheduled_outputs/2026-08-03/weekly_strategy_report/{NAMESPACE}",
                namespace=NAMESPACE,
                publication_prefix="publications",
                include_pdf=True,
            ),
            PublicationBuildServices(
                reader=reader,
                writer=writer,
                pdf_engine=FixturePdfEngine(),
            ),
            created_at=datetime.fromisoformat("2026-08-03T20:05:00+09:00"),
        )

        self.assertEqual(manifest.status, "QA_PASS")
        self.assertEqual(
            [asset.asset_id for asset in manifest.assets],
            ["report_html", "report_pdf"],
        )
        self.assertTrue(
            writer.calls[-1][0].endswith("/publication_manifest.json")
        )
        self.assertEqual(
            [Path(key).name for key, _, _ in writer.calls],
            [
                "report.html",
                "publication_package.json",
                "report.pdf",
                "publication_manifest.json",
            ],
        )
        stored_manifest = PublicationManifest.model_validate_json(
            writer.calls[-1][1]
        )
        self.assertEqual(stored_manifest, manifest)

    def test_worker_package_records_exact_asset_checksums(self) -> None:
        writer = RecordingWriter()

        manifest = build_publication(
            _request(include_pdf=False),
            PublicationBuildServices(
                reader=InMemoryReader(_source_objects()),
                writer=writer,
                pdf_engine=None,
            ),
            created_at=datetime.fromisoformat("2026-08-03T20:05:00+09:00"),
        )

        package_payload = json.loads(writer.calls[0][1].decode("utf-8"))
        html_call = next(call for call in writer.calls if call[0].endswith("report.html"))
        self.assertEqual(
            package_payload["channel_assets"][0]["checksum"],
            hashlib.sha256(html_call[1]).hexdigest(),
        )
        self.assertEqual(manifest.assets[0].checksum, hashlib.sha256(html_call[1]).hexdigest())
        self.assertNotIn("report_pdf", [asset.asset_id for asset in manifest.assets])

    def test_pdf_failure_never_writes_completed_manifest(self) -> None:
        writer = RecordingWriter()

        with self.assertRaises(PublicationPdfError):
            build_publication(
                _request(include_pdf=True),
                PublicationBuildServices(
                    reader=InMemoryReader(_source_objects()),
                    writer=writer,
                    pdf_engine=FailingPdfEngine(),
                ),
                created_at=datetime.fromisoformat(
                    "2026-08-03T20:05:00+09:00"
                ),
            )

        self.assertFalse(
            any(key.endswith("publication_manifest.json") for key, _, _ in writer.calls)
        )
        self.assertEqual(
            [Path(key).name for key, _, _ in writer.calls],
            ["report.html"],
        )

    def test_default_created_at_is_deterministic_from_source_run(self) -> None:
        source_objects = _source_objects(
            started_at_utc="2026-08-03T11:05:00Z"
        )
        writers = (RecordingWriter(), RecordingWriter())

        manifests = tuple(
            build_publication(
                _request(include_pdf=False),
                PublicationBuildServices(
                    reader=InMemoryReader(source_objects),
                    writer=writer,
                    pdf_engine=None,
                ),
            )
            for writer in writers
        )

        self.assertEqual(manifests[0].identity.created_at, manifests[1].identity.created_at)
        self.assertEqual(manifests[0].identity.created_at.isoformat(), "2026-08-03T11:05:00+00:00")
        self.assertEqual(writers[0].calls, writers[1].calls)

    def test_retry_accepts_identical_partial_html_and_completes_manifest(self) -> None:
        store = ReplayableStore(_source_objects())
        request = _request(include_pdf=True)

        with self.assertRaises(PublicationPdfError):
            build_publication(
                request,
                PublicationBuildServices(
                    reader=store,
                    writer=store,
                    existing_reader=store,
                    pdf_engine=FailingPdfEngine(),
                ),
            )

        manifest = build_publication(
            request,
            PublicationBuildServices(
                reader=store,
                writer=store,
                existing_reader=store,
                pdf_engine=FixturePdfEngine(),
            ),
        )

        self.assertEqual(manifest.status, "QA_PASS")
        self.assertEqual(
            [Path(key).name for key, _, _ in store.calls],
            [
                "report.html",
                "publication_package.json",
                "report.pdf",
                "publication_manifest.json",
            ],
        )

    def test_retry_rejects_conflicting_partial_html(self) -> None:
        store = ReplayableStore(_source_objects())
        request = _request(include_pdf=True)
        services = PublicationBuildServices(
            reader=store,
            writer=store,
            existing_reader=store,
            pdf_engine=FailingPdfEngine(),
        )
        with self.assertRaises(PublicationPdfError):
            build_publication(request, services)
        html_key = store.calls[0][0]
        store.objects[html_key] = b"tampered"

        with self.assertRaises(PublicationStorageError) as captured:
            build_publication(
                request,
                PublicationBuildServices(
                    reader=store,
                    writer=store,
                    existing_reader=store,
                    pdf_engine=FixturePdfEngine(),
                ),
            )

        self.assertEqual(
            captured.exception.code,
            "artifact_content_mismatch",
        )

    def test_pdf_request_requires_explicit_engine(self) -> None:
        with self.assertRaisesRegex(
            PublicationPdfError,
            "pdf_engine_unavailable",
        ):
            build_publication(
                _request(include_pdf=True),
                PublicationBuildServices(
                    reader=InMemoryReader(_source_objects()),
                    writer=RecordingWriter(),
                    pdf_engine=None,
                ),
                created_at=datetime.fromisoformat(
                    "2026-08-03T20:05:00+09:00"
                ),
            )


def _request(*, include_pdf: bool) -> PublicationBuildRequest:
    return PublicationBuildRequest(
        source_prefix=f"scheduled_outputs/2026-08-03/weekly_strategy_report/{NAMESPACE}",
        namespace=NAMESPACE,
        publication_prefix="publications",
        include_pdf=include_pdf,
    )


def _source_objects(*, started_at_utc: str | None = None) -> dict[str, bytes]:
    prefix = f"scheduled_outputs/2026-08-03/weekly_strategy_report/{NAMESPACE}"
    result: dict[str, bytes] = {}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        payloads = _approved_payloads()
        if started_at_utc is not None:
            payloads["scheduled_job_run_manifest.json"][
                "started_at_utc"
            ] = started_at_utc
        for filename, payload in payloads.items():
            write_json_file(root / filename, payload)
            result[f"{prefix}/{filename}"] = (root / filename).read_bytes()
    return result


if __name__ == "__main__":
    unittest.main()
