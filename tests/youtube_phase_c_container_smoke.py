from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import date
import hashlib
from io import BytesIO
import ipaddress
import json
import os
from pathlib import Path
import socket
import sys
from threading import Thread
import time
from urllib.request import urlopen
import zipfile

import uvicorn


_PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from market_briefing.dashboard_app import create_dashboard_app
from market_briefing.dashboard_iap import IapIdentity
from market_briefing.dashboard_publication_audit import (
    DashboardPublicationAuditServices,
)
from market_briefing.dashboard_publications import (
    DashboardPublicationIdentity,
    DashboardPublicationRepository,
)
from market_briefing.dashboard_repository import DashboardSnapshot
from market_briefing.youtube_models import YouTubePackage
from market_briefing.youtube_worker import (
    YouTubeBuildRequest,
    YouTubeBuildServices,
    build_youtube_publication,
)
from tests.test_instagram_worker import MemoryStore
from tests.test_youtube_worker import _base_objects


_WIDTHS = (375, 768, 1280)
_SCHEMES = ("light", "dark")
_SERVER_HOST = "127.0.0.1"
_SERVER_PORT = 8878
_SERVER_ORIGIN = f"http://{_SERVER_HOST}:{_SERVER_PORT}"
_AUDIENCE = "phase-c-container-smoke-audience"
_AUTH_HEADERS = {
    "X-Goog-IAP-JWT-Assertion": "phase-c-container-smoke-assertion",
    "X-Goog-Authenticated-User-Email": (
        "accounts.google.com:admin@example.com"
    ),
}
_EXPECTED_ASSET_IDS = {
    "youtube-package-json",
    "long-script",
    "shorts-script",
    "video-prompt",
    "youtube-package-zip",
}
_EXPECTED_ZIP_ENTRIES = (
    "long_script.md",
    "shorts_script.md",
    "video_prompt.md",
    "youtube_package.json",
)


class EmptyRunReader:
    def load_date(self, date_kst: date) -> DashboardSnapshot:
        return DashboardSnapshot(date_kst=date_kst, runs=(), issues=())


class FakeIapVerifier:
    def __init__(self) -> None:
        self.verification_count = 0

    def verify(self, token: str, audience: str) -> IapIdentity:
        if token != _AUTH_HEADERS["X-Goog-IAP-JWT-Assertion"]:
            raise RuntimeError("unexpected_iap_assertion")
        if audience != _AUDIENCE:
            raise RuntimeError("unexpected_iap_audience")
        self.verification_count += 1
        return IapIdentity(
            subject="phase-c-container-smoke-admin",
            email="admin@example.com",
        )


class RecordingAuditStore:
    def __init__(self) -> None:
        self.events: list[object] = []

    def append(self, event: object) -> None:
        self.events.append(event)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output-dir",
        default="output/youtube/phase22-youtube-review-package",
    )
    args = parser.parse_args()
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    network_guard = _OutboundNetworkGuard()
    with network_guard:
        store = MemoryStore({})
        identities: dict[str, DashboardPublicationIdentity] = {}
        manifests: dict[str, object] = {}
        base_unchanged: dict[str, bool] = {}
        for briefing_type in (
            "weekly_strategy_report",
            "monthly_strategy_report",
        ):
            objects, prefix = _base_objects(briefing_type=briefing_type)
            original = dict(objects)
            store.objects.update(objects)
            manifest = build_youtube_publication(
                YouTubeBuildRequest(publication_prefix=prefix),
                YouTubeBuildServices(
                    reader=store,
                    writer=store,
                    existing_reader=store,
                ),
            )
            identities[briefing_type] = _identity(prefix)
            manifests[briefing_type] = manifest
            base_unchanged[briefing_type] = all(
                store.objects.get(key) == payload
                for key, payload in original.items()
            )
            _save_package_assets(
                store,
                manifest,
                output_dir / briefing_type,
            )

        repository = DashboardPublicationRepository(store, "publications")
        verifier = FakeIapVerifier()
        audit_store = RecordingAuditStore()
        app = create_dashboard_app(
            EmptyRunReader(),
            publication_reader=repository,
            publication_audit_services=DashboardPublicationAuditServices(
                identity_verifier=verifier,
                audit_store=audit_store,
            ),
        )
        server = uvicorn.Server(
            uvicorn.Config(
                app,
                host=_SERVER_HOST,
                port=_SERVER_PORT,
                log_level="warning",
            )
        )
        thread = Thread(target=server.run, daemon=True)
        with _temporary_environment("DASHBOARD_IAP_AUDIENCE", _AUDIENCE):
            thread.start()
            _wait_for_server(_SERVER_ORIGIN + "/healthz")
            try:
                browser_results = _browser_qa(
                    identities["weekly_strategy_report"],
                    output_dir,
                )
            finally:
                server.should_exit = True
                thread.join(timeout=10)

    package_results = {
        briefing_type: _package_result(
            store,
            manifest,
            base_unchanged[briefing_type],
        )
        for briefing_type, manifest in manifests.items()
    }
    browser_external_targets = [
        target
        for result in browser_results
        for target in result["external_request_targets"]
    ]
    observed_external_targets = (
        list(network_guard.external_attempts) + browser_external_targets
    )
    service_result = _service_result(
        verifier,
        audit_store,
        expected_reviews=len(browser_results),
    )
    passed = bool(
        all(result["status"] == "PASS" for result in package_results.values())
        and all(result["status"] == "PASS" for result in browser_results)
        and service_result["status"] == "PASS"
        and not observed_external_targets
    )
    report = {
        "schema_version": "youtube_phase_c_container_smoke.v1",
        "status": "PASS" if passed else "FAIL",
        "package_results": package_results,
        "browser_results": browser_results,
        "service_result": service_result,
        "python_external_attempt_targets": list(
            network_guard.external_attempts
        ),
        "browser_external_attempt_targets": browser_external_targets,
        "observed_external_target_count": len(observed_external_targets),
        "gcp_external_target_count": _target_count(
            observed_external_targets,
            ("googleapis.com", "gstatic.com", "cloud.google.com"),
        ),
        "gcp_mutation_count": _target_count(
            observed_external_targets,
            ("googleapis.com", "gstatic.com", "cloud.google.com"),
        ),
        "youtube_api_call_count": _target_count(
            observed_external_targets,
            ("youtube.com", "youtu.be", "googlevideo.com", "ytimg.com"),
        ),
        "instagram_api_call_count": _target_count(
            observed_external_targets,
            ("instagram.com", "facebook.com", "fbcdn.net"),
        ),
        "telegram_api_call_count": _target_count(
            observed_external_targets,
            ("api.telegram.org",),
        ),
    }
    report_path = output_dir / "youtube-phase-c-container-smoke.json"
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    if not passed:
        raise RuntimeError("youtube_phase_c_container_smoke_failed")
    return 0


def _browser_qa(
    identity: DashboardPublicationIdentity,
    output_dir: Path,
) -> list[dict[str, object]]:
    from playwright.sync_api import sync_playwright

    results: list[dict[str, object]] = []
    page_path = _publication_path(identity) + "/youtube"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            for scheme in _SCHEMES:
                for width in _WIDTHS:
                    context = browser.new_context(
                        viewport={"width": width, "height": 900},
                        color_scheme=scheme,
                        extra_http_headers=_AUTH_HEADERS,
                    )
                    page = context.new_page()
                    console_errors: list[str] = []
                    external_requests: list[str] = []
                    page.route(
                        "**/*",
                        lambda route: _route_request(
                            route,
                            external_requests,
                        ),
                    )
                    page.on(
                        "console",
                        lambda message: (
                            console_errors.append("console_error")
                            if message.type == "error"
                            else None
                        ),
                    )
                    page.on(
                        "pageerror",
                        lambda error: console_errors.append("page_error"),
                    )
                    page.goto(
                        _SERVER_ORIGIN + page_path,
                        wait_until="networkidle",
                    )
                    page.keyboard.press("Tab")
                    metrics = page.evaluate(
                        """() => {
                            const actions = Array.from(document.querySelectorAll('.publication-action'));
                            const activeStyle = getComputedStyle(document.activeElement);
                            const headings = Array.from(document.querySelectorAll('.youtube-review-section h2')).map(node => (node.textContent || '').trim().toLowerCase());
                            const requiredPanels = ['long-form script', 'shorts script', 'video prompt'];
                            const interactive = Array.from(document.querySelectorAll('main a, main button, main form, main input, main select, main textarea'));
                            const forbidden = /generate|upload|post|publish|schedule|생성|업로드|게시|예약/i;
                            const unlabeled = interactive.filter(element => {
                                const label = (element.getAttribute('aria-label') || element.textContent || element.getAttribute('value') || '').trim();
                                return element.getBoundingClientRect().height > 0 && !label;
                            });
                            return {
                                overflowCount: document.documentElement.scrollWidth > document.documentElement.clientWidth ? 1 : 0,
                                titleCandidateCount: document.querySelectorAll('.youtube-title-candidate').length,
                                thumbnailCandidateCount: document.querySelectorAll('.youtube-thumbnail-candidate').length,
                                reviewPanelCount: document.querySelectorAll('.youtube-review-text').length,
                                requiredPanelCount: requiredPanels.filter(label => headings.includes(label)).length,
                                actionCount: actions.length,
                                minActionHeight: actions.length ? Math.min(...actions.map(action => action.getBoundingClientRect().height)) : 0,
                                missingLabelCount: unlabeled.length,
                                forbiddenControlCount: interactive.filter(element => forbidden.test((element.textContent || element.getAttribute('aria-label') || element.getAttribute('value') || '').trim())).length,
                                focusOutlineWidth: parseFloat(activeStyle.outlineWidth || '0'),
                                focusVisible: document.activeElement.matches(':focus-visible')
                            };
                        }"""
                    )
                    passed = bool(
                        metrics["overflowCount"] == 0
                        and metrics["titleCandidateCount"] == 3
                        and 2 <= metrics["thumbnailCandidateCount"] <= 3
                        and metrics["reviewPanelCount"] == 3
                        and metrics["requiredPanelCount"] == 3
                        and metrics["actionCount"] == 5
                        and metrics["minActionHeight"] >= 44
                        and metrics["missingLabelCount"] == 0
                        and metrics["forbiddenControlCount"] == 0
                        and metrics["focusOutlineWidth"] >= 2
                        and metrics["focusVisible"]
                        and not console_errors
                        and not external_requests
                    )
                    page.screenshot(
                        path=output_dir / f"dashboard-youtube-{scheme}-{width}.png",
                        full_page=True,
                    )
                    results.append(
                        {
                            "scheme": scheme,
                            "width": width,
                            "status": "PASS" if passed else "FAIL",
                            "metrics": metrics,
                            "console_error_count": len(console_errors),
                            "external_request_targets": external_requests,
                        }
                    )
                    context.close()
        finally:
            browser.close()
    return results


def _package_result(
    store: MemoryStore,
    manifest: object,
    base_artifacts_unchanged: bool,
) -> dict[str, object]:
    assets = tuple(manifest.assets)
    asset_ids = {asset.asset_id for asset in assets}
    checksums_valid = all(
        hashlib.sha256(store.read_bytes(asset.object_key)).hexdigest()
        == asset.checksum
        for asset in assets
    )
    statuses_valid = all(
        asset.generation_status == "GENERATED"
        and asset.qa_status == "QA_PASS"
        for asset in assets
    )
    package_payload = store.read_bytes(
        manifest.immutable_prefix + "/youtube_package.json"
    )
    package = YouTubePackage.model_validate_json(package_payload)
    zip_payload = store.read_bytes(
        manifest.immutable_prefix + "/youtube-package.zip"
    )
    zip_valid = False
    zip_entries: tuple[str, ...] = ()
    try:
        with zipfile.ZipFile(BytesIO(zip_payload), mode="r") as archive:
            zip_entries = tuple(archive.namelist())
            zip_valid = bool(
                zip_entries == _EXPECTED_ZIP_ENTRIES
                and all(archive.read(name) for name in zip_entries)
            )
    except (OSError, RuntimeError, ValueError, zipfile.BadZipFile):
        zip_valid = False
    valid = bool(
        manifest.status == "QA_PASS"
        and len(assets) == 5
        and asset_ids == _EXPECTED_ASSET_IDS
        and checksums_valid
        and statuses_valid
        and base_artifacts_unchanged
        and len(package.editorial.title_candidates) == 3
        and 2 <= len(package.editorial.thumbnail_candidates) <= 3
        and 300 <= package.editorial.long_script.estimated_seconds <= 480
        and package.editorial.shorts_script.estimated_seconds <= 60
        and zip_valid
    )
    return {
        "status": "PASS" if valid else "FAIL",
        "base_content_hash": manifest.base_identity.content_hash,
        "package_hash": package.package_hash,
        "adapter_version": package.adapter_version,
        "long_duration_seconds": package.editorial.long_script.estimated_seconds,
        "shorts_duration_seconds": package.editorial.shorts_script.estimated_seconds,
        "fact_count": len(package.editorial.facts),
        "long_segment_count": len(package.editorial.long_script.segments),
        "shorts_segment_count": len(package.editorial.shorts_script.segments),
        "chapter_count": len(package.editorial.chapters),
        "scene_count": len(package.editorial.scenes),
        "review_artifact_count": len(assets) - 1,
        "zip_artifact_count": sum(
            asset.asset_id == "youtube-package-zip" for asset in assets
        ),
        "asset_count": len(assets),
        "zip_entry_count": len(zip_entries),
        "base_artifacts_unchanged": base_artifacts_unchanged,
        "checksums_valid": checksums_valid,
    }


def _service_result(
    verifier: FakeIapVerifier,
    audit_store: RecordingAuditStore,
    *,
    expected_reviews: int,
) -> dict[str, object]:
    audit_valid = bool(
        len(audit_store.events) == expected_reviews
        and all(
            getattr(event, "asset_id", None) == "youtube-package-json"
            and getattr(event, "action", None) == "inline"
            and getattr(event, "actor_email", None) == "admin@example.com"
            for event in audit_store.events
        )
    )
    valid = bool(
        verifier.verification_count == expected_reviews and audit_valid
    )
    return {
        "status": "PASS" if valid else "FAIL",
        "iap_verification_count": verifier.verification_count,
        "audit_event_count": len(audit_store.events),
        "expected_review_count": expected_reviews,
    }


def _save_package_assets(
    store: MemoryStore,
    manifest: object,
    output_dir: Path,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    for asset in manifest.assets:
        filename = asset.object_key.rsplit("/", maxsplit=1)[-1]
        (output_dir / filename).write_bytes(
            store.read_bytes(asset.object_key)
        )


def _identity(prefix: str) -> DashboardPublicationIdentity:
    parts = prefix.split("/")
    return DashboardPublicationIdentity(
        date_kst=parts[-4],
        briefing_type=parts[-3],
        namespace=parts[-2],
        content_hash=parts[-1],
    )


def _publication_path(identity: DashboardPublicationIdentity) -> str:
    return "/".join(
        (
            "/publications",
            identity.date_kst.isoformat(),
            identity.briefing_type,
            identity.namespace,
            identity.content_hash,
        )
    )


def _wait_for_server(url: str) -> None:
    for _ in range(40):
        try:
            with urlopen(url, timeout=1) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(0.25)
    raise RuntimeError("preview_server_not_ready")


class _OutboundNetworkGuard:
    def __init__(self) -> None:
        self.external_attempts: list[str] = []
        self._original_connect = socket.socket.connect

    def __enter__(self) -> _OutboundNetworkGuard:
        guard = self

        def guarded_connect(sock: socket.socket, address: object):
            if isinstance(address, tuple) and address:
                host = str(address[0])
                if not _is_loopback_host(host):
                    target = f"{host}:{address[1]}"
                    guard.external_attempts.append(target)
                    raise RuntimeError("external_network_blocked")
            return guard._original_connect(sock, address)

        socket.socket.connect = guarded_connect
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        del exc_type, exc, traceback
        socket.socket.connect = self._original_connect


def _route_request(route: object, external_requests: list[str]) -> None:
    from urllib.parse import urlsplit

    url = route.request.url
    parsed = urlsplit(url)
    if (
        parsed.scheme in {"http", "https"}
        and parsed.hostname is not None
        and not _is_loopback_host(parsed.hostname)
    ):
        external_requests.append(url)
        route.abort()
        return
    route.continue_()


def _is_loopback_host(host: str) -> bool:
    if host.casefold() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _target_count(targets: list[str], domains: tuple[str, ...]) -> int:
    return sum(
        any(domain in target.casefold() for domain in domains)
        for target in targets
    )


@contextmanager
def _temporary_environment(name: str, value: str):
    previous = os.environ.get(name)
    os.environ[name] = value
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = previous


if __name__ == "__main__":
    raise SystemExit(main())
