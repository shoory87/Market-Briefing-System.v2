from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
import subprocess
import tempfile

from market_briefing.dashboard_app import create_dashboard_app
from market_briefing.dashboard_publications import DashboardPublicationRepository
from market_briefing.dashboard_repository import DashboardSnapshot
from market_briefing.jsonio import write_json_file
from market_briefing.publication_storage import LocalPublicationArtifactStore
from market_briefing.publication_worker import (
    PublicationBuildRequest,
    PublicationBuildServices,
    build_publication,
)
from tests.test_channel_release_queue_end_to_end import (
    ReleaseQueueVerificationResult,
    StaticScanResult,
    exercise_release_queue as _exercise_release_queue,
)
from tests.test_publication_builder import NAMESPACE, _approved_payloads


class _RunReader:
    def load_date(self, date_kst: date) -> DashboardSnapshot:
        return DashboardSnapshot(date_kst=date_kst, runs=(), issues=())


class _PreviewPdfEngine:
    def render(self, html: str) -> bytes:
        del html
        return b"%PDF-1.7\nlocal-browser-preview"


_fixture_dir = tempfile.TemporaryDirectory()
_fixture_root = Path(_fixture_dir.name)
_source_prefix = (
    f"scheduled_outputs/2026-08-03/weekly_strategy_report/{NAMESPACE}"
)
_source_dir = _fixture_root / Path(*_source_prefix.split("/"))
_source_dir.mkdir(parents=True)
for _filename, _payload in _approved_payloads().items():
    write_json_file(_source_dir / _filename, _payload)
_store = LocalPublicationArtifactStore(_fixture_root)
build_publication(
    PublicationBuildRequest(
        source_prefix=_source_prefix,
        namespace=NAMESPACE,
        publication_prefix="publications",
        include_pdf=True,
    ),
    PublicationBuildServices(
        reader=_store,
        writer=_store,
        pdf_engine=_PreviewPdfEngine(),
    ),
    created_at=datetime.fromisoformat("2026-08-03T20:05:00+09:00"),
)
_publication_repository = DashboardPublicationRepository(_store, "publications")


def exercise_release_queue(evidence_path: Path) -> ReleaseQueueVerificationResult:
    scan = subprocess.run(
        (
            "rg",
            "-n",
            "-i",
            "--glob",
            "dashboard_channel_release*.py",
            "--glob",
            "dashboard_app*.py",
            (
                "instagram.*(api|client)|youtube.*(api|client)|"
                "telegram.*(api|client)|requests\\.post|httpx\\.post"
            ),
            "market_briefing",
        ),
        check=False,
        capture_output=True,
        text=True,
    )
    match_count = len(scan.stdout.splitlines())
    expected_no_match = scan.returncode == 1 and match_count == 0
    static_scan = StaticScanResult(
        exit_code=scan.returncode,
        match_count=match_count,
        status="EXPECTED_NO_MATCH" if expected_no_match else "UNEXPECTED_RESULT",
    )
    return _exercise_release_queue(
        _publication_repository,
        evidence_path,
        static_scan,
    )

app = create_dashboard_app(
    _RunReader(),
    publication_reader=_publication_repository,
)
