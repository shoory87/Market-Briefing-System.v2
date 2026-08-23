from __future__ import annotations

from datetime import date, datetime
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from fastapi.testclient import TestClient

from market_briefing.dashboard_app import create_dashboard_app
from market_briefing.dashboard_publications import DashboardPublicationRepository
from market_briefing.dashboard_repository import DashboardSnapshot
from market_briefing.jsonio import write_json_file
from market_briefing.publication_models import PublicationManifest, PublicationPackage
from market_briefing.publication_storage import LocalPublicationArtifactStore
from market_briefing.publication_worker import (
    PublicationBuildRequest,
    PublicationBuildServices,
    build_publication,
)
from tests.test_publication_builder import NAMESPACE, _approved_payloads


class EmptyRunReader:
    def load_date(self, date_kst: date) -> DashboardSnapshot:
        return DashboardSnapshot(date_kst=date_kst, runs=(), issues=())


class DeterministicPdfEngine:
    def render(self, html: str) -> bytes:
        digest = hashlib.sha256(html.encode("utf-8")).hexdigest()
        return f"%PDF-1.7\n% html-sha256={digest}\n".encode("ascii")


class PublicationPhaseAEndToEndTests(unittest.TestCase):
    def test_local_immutable_build_repository_and_dashboard_routes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source_prefix = (
                f"scheduled_outputs/2026-08-03/weekly_strategy_report/{NAMESPACE}"
            )
            source_dir = root / Path(*source_prefix.split("/"))
            source_dir.mkdir(parents=True)
            for filename, payload in _approved_payloads().items():
                write_json_file(source_dir / filename, payload)
            original_sources = {
                path.name: path.read_bytes() for path in source_dir.iterdir()
            }
            store = LocalPublicationArtifactStore(root)

            manifest = build_publication(
                PublicationBuildRequest(
                    source_prefix=source_prefix,
                    namespace=NAMESPACE,
                    publication_prefix="publications",
                    include_pdf=True,
                ),
                PublicationBuildServices(
                    reader=store,
                    writer=store,
                    pdf_engine=DeterministicPdfEngine(),
                ),
                created_at=datetime.fromisoformat(
                    "2026-08-03T20:05:00+09:00"
                ),
            )
            prefix = manifest.immutable_prefix
            stored_package = PublicationPackage.model_validate_json(
                store.read_bytes(f"{prefix}/publication_package.json")
            )
            stored_manifest = PublicationManifest.model_validate_json(
                store.read_bytes(f"{prefix}/publication_manifest.json")
            )
            repository = DashboardPublicationRepository(store, "publications")
            client = TestClient(
                create_dashboard_app(
                    EmptyRunReader(),
                    publication_reader=repository,
                )
            )
            publication_path = "/" + prefix

            library = client.get("/library?date_kst=2026-08-03")
            detail = client.get(publication_path)
            report = client.get(publication_path + "/report")
            html_download = client.get(publication_path + "/download/html")
            pdf_download = client.get(publication_path + "/download/pdf")

            self.assertEqual(
                stored_package.identity.content_hash,
                stored_manifest.identity.content_hash,
            )
            self.assertEqual(stored_manifest, manifest)
            self.assertIn(
                stored_package.editorial.core_judgment,
                report.text,
            )
            self.assertTrue(pdf_download.content.startswith(b"%PDF-"))
            self.assertEqual(library.status_code, 200)
            self.assertEqual(detail.status_code, 200)
            self.assertEqual(report.status_code, 200)
            self.assertEqual(html_download.status_code, 200)
            self.assertEqual(pdf_download.status_code, 200)
            self.assertEqual(
                {
                    path.name: path.read_bytes()
                    for path in source_dir.iterdir()
                },
                original_sources,
            )
            combined = "\n".join(
                (library.text, detail.text, report.text)
            )
            self.assertNotIn("raw-secret", combined)
            self.assertNotIn(str(root), combined)
            self.assertNotIn("확인 필요", combined)
            route_paths = {route.path for route in client.app.routes}
            self.assertFalse(
                any(
                    token in path.lower()
                    for path in route_paths
                    for token in ("/publish", "/post", "/telegram")
                )
            )


if __name__ == "__main__":
    unittest.main()
