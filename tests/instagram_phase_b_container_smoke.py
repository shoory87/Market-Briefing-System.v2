from __future__ import annotations

import argparse
from datetime import date
import hashlib
import ipaddress
import json
from pathlib import Path
import socket
import struct
from threading import Thread
import time
from urllib.request import urlopen

import uvicorn

from market_briefing.dashboard_app import create_dashboard_app
from market_briefing.dashboard_publications import (
    DashboardPublicationIdentity,
    DashboardPublicationRepository,
)
from market_briefing.dashboard_repository import DashboardSnapshot
from market_briefing.instagram_worker import (
    InstagramBuildRequest,
    InstagramBuildServices,
    build_instagram_publication,
)
from market_briefing.renderer.instagram import PlaywrightInstagramImageEngine
from tests.test_instagram_worker import MemoryStore, _base_objects


_WIDTHS = (375, 768, 1280)
_SCHEMES = ("light", "dark")


class EmptyRunReader:
    def load_date(self, date_kst: date) -> DashboardSnapshot:
        return DashboardSnapshot(date_kst=date_kst, runs=(), issues=())


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    network_guard = _OutboundNetworkGuard()
    with network_guard:
        store = MemoryStore({})
        identities: dict[str, DashboardPublicationIdentity] = {}
        manifests = {}
        engine = PlaywrightInstagramImageEngine()
        for briefing_type in (
            "weekly_strategy_report",
            "monthly_strategy_report",
        ):
            objects, prefix = _base_objects(
                briefing_type=briefing_type,
                include_context_card=(
                    briefing_type == "monthly_strategy_report"
                ),
            )
            store.objects.update(objects)
            manifest = build_instagram_publication(
                InstagramBuildRequest(publication_prefix=prefix),
                InstagramBuildServices(
                    reader=store,
                    writer=store,
                    existing_reader=store,
                    image_engine=engine,
                ),
            )
            identity = _identity(prefix)
            identities[briefing_type] = identity
            manifests[briefing_type] = manifest
            _save_package_assets(store, manifest, output_dir / briefing_type)
        renderer_external_targets = list(engine.external_attempts)

        repository = DashboardPublicationRepository(store, "publications")
        app = create_dashboard_app(
            EmptyRunReader(),
            publication_reader=repository,
        )
        server = uvicorn.Server(
            uvicorn.Config(
                app,
                host="127.0.0.1",
                port=8877,
                log_level="warning",
            )
        )
        thread = Thread(target=server.run, daemon=True)
        thread.start()
        _wait_for_server("http://127.0.0.1:8877/healthz")
        try:
            browser_results = _browser_qa(
                identities["weekly_strategy_report"],
                output_dir,
            )
        finally:
            server.should_exit = True
            thread.join(timeout=10)

    package_results = {
        briefing_type: _package_result(store, manifest)
        for briefing_type, manifest in manifests.items()
    }
    browser_external_targets = [
        target
        for result in browser_results
        for target in result["external_request_targets"]
    ]
    external_targets = (
        list(network_guard.external_attempts)
        + renderer_external_targets
        + browser_external_targets
    )
    passed = bool(
        all(result["status"] == "PASS" for result in browser_results)
        and all(result["status"] == "PASS" for result in package_results.values())
        and not external_targets
    )
    report = {
        "schema_version": "instagram_phase_b_container_smoke.v1",
        "status": "PASS" if passed else "FAIL",
        "package_results": package_results,
        "browser_results": browser_results,
        "python_external_attempt_targets": list(network_guard.external_attempts),
        "renderer_external_attempt_targets": renderer_external_targets,
        "gcp_mutation_count": _target_count(external_targets, ("googleapis.com",)),
        "instagram_api_call_count": _target_count(external_targets, ("instagram.com", "facebook.com")),
        "external_publication_count": len(external_targets),
        "telegram_api_call_count": _target_count(external_targets, ("api.telegram.org",)),
    }
    (output_dir / "instagram-phase-b-container-smoke.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    if not passed:
        raise RuntimeError("instagram_phase_b_container_smoke_failed")
    return 0


def _browser_qa(
    identity: DashboardPublicationIdentity,
    output_dir: Path,
) -> list[dict[str, object]]:
    from playwright.sync_api import sync_playwright

    results: list[dict[str, object]] = []
    path = _path(identity) + "/instagram"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            for scheme in _SCHEMES:
                for width in _WIDTHS:
                    context = browser.new_context(
                        viewport={"width": width, "height": 900},
                        color_scheme=scheme,
                    )
                    page = context.new_page()
                    console_errors: list[str] = []
                    external_requests: list[str] = []
                    page.route(
                        "**/*",
                        lambda route: _route_request(route, external_requests),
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
                        "http://127.0.0.1:8877" + path,
                        wait_until="networkidle",
                    )
                    page.wait_for_function(
                        """() => Array.from(document.images).every(image => image.complete && image.naturalWidth > 0)"""
                    )
                    page.keyboard.press("Tab")
                    metrics = page.evaluate(
                        """() => {
                            const cards = Array.from(document.querySelectorAll('.instagram-preview-card'));
                            const links = Array.from(document.querySelectorAll('a'));
                            const active = getComputedStyle(document.activeElement);
                            return {
                                overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth,
                                cardCount: cards.length,
                                imageCount: document.querySelectorAll('.instagram-preview-card img').length,
                                missingAltCount: Array.from(document.querySelectorAll('.instagram-preview-card img')).filter(image => !image.alt.trim()).length,
                                minSaveLinkHeight: Math.min(...Array.from(document.querySelectorAll('.instagram-preview-card a')).map(link => link.getBoundingClientRect().height)),
                                postControlCount: links.concat(Array.from(document.querySelectorAll('button, form'))).filter(element => /게시|post|publish/i.test(element.innerText || '')).length,
                                focusOutlineWidth: parseFloat(active.outlineWidth || '0')
                            };
                        }"""
                    )
                    passed = bool(
                        not metrics["overflow"]
                        and metrics["cardCount"] == 12
                        and metrics["imageCount"] == 12
                        and metrics["missingAltCount"] == 0
                        and metrics["minSaveLinkHeight"] >= 44
                        and metrics["postControlCount"] == 0
                        and metrics["focusOutlineWidth"] >= 2
                        and not console_errors
                        and not external_requests
                    )
                    page.screenshot(
                        path=output_dir / f"dashboard-{scheme}-{width}.png",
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


def _package_result(store: MemoryStore, manifest: object) -> dict[str, object]:
    card_assets = [asset for asset in manifest.assets if asset.kind == "card_png"]
    valid = True
    dimensions: dict[str, set[tuple[int, int]]] = {}
    for asset in card_assets:
        payload = store.read_bytes(asset.object_key)
        actual = _png_dimensions(payload)
        dimensions.setdefault(str(asset.layout), set()).add(actual)
        valid = bool(
            valid
            and actual == (asset.width, asset.height)
            and hashlib.sha256(payload).hexdigest() == asset.checksum
            and len(payload) > 10000
        )
    normalized_dimensions = {
        layout: [list(value) for value in sorted(values)]
        for layout, values in dimensions.items()
    }
    return {
        "status": (
            "PASS"
            if valid and len(card_assets) in {12, 15}
            else "FAIL"
        ),
        "base_content_hash": manifest.base_identity.content_hash,
        "card_count": len(card_assets),
        "asset_count": len(manifest.assets),
        "dimensions": normalized_dimensions,
    }


def _save_package_assets(
    store: MemoryStore,
    manifest: object,
    output_dir: Path,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    prefix = manifest.immutable_prefix + "/"
    for asset in manifest.assets:
        relative = asset.object_key.removeprefix(prefix)
        path = output_dir.joinpath(*relative.split("/"))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(store.read_bytes(asset.object_key))
    manifest_path = output_dir / "instagram_manifest.json"
    manifest_path.write_text(
        json.dumps(
            manifest.model_dump(mode="json"),
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        ),
        encoding="utf-8",
    )


def _png_dimensions(payload: bytes) -> tuple[int, int]:
    if len(payload) < 24 or payload[12:16] != b"IHDR":
        raise RuntimeError("invalid_png")
    return struct.unpack(">II", payload[16:24])


def _identity(prefix: str) -> DashboardPublicationIdentity:
    parts = prefix.split("/")
    return DashboardPublicationIdentity(
        date_kst=parts[-4],
        briefing_type=parts[-3],
        namespace=parts[-2],
        content_hash=parts[-1],
    )


def _path(identity: DashboardPublicationIdentity) -> str:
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


if __name__ == "__main__":
    raise SystemExit(main())
