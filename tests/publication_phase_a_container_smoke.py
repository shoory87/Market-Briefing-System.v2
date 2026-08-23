from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path
import re
from threading import Thread
import time
from urllib.request import urlopen

import uvicorn

from market_briefing.dashboard_publications import DashboardPublicationRepository
from market_briefing.renderer.pdf import PlaywrightPdfEngine, render_publication_pdf
from tests.dashboard_publications_preview_app import _store, app


_WIDTHS = (375, 768, 1280)
_SCHEMES = ("light", "dark")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    repository = DashboardPublicationRepository(_store, "publications")
    publication = repository.load_date(date(2026, 8, 3)).publications[0]
    html = repository.read_asset(publication.identity, "html")
    pdf = render_publication_pdf(html, PlaywrightPdfEngine())
    pdf_signature_valid = pdf.startswith(b"%PDF-")
    pdf_page_count = len(re.findall(rb"/Type\s*/Page\b", pdf))
    if not pdf_signature_valid or pdf_page_count < 1:
        raise RuntimeError("pdf_integrity_check_failed")
    (output_dir / "weekly-strategy-report.html").write_bytes(html)
    (output_dir / "weekly-strategy-report.pdf").write_bytes(pdf)

    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host="127.0.0.1",
            port=8876,
            log_level="warning",
        )
    )
    thread = Thread(target=server.run, daemon=True)
    thread.start()
    _wait_for_server("http://127.0.0.1:8876/healthz")
    try:
        browser_results = _run_browser_qa(output_dir)
    finally:
        server.should_exit = True
        thread.join(timeout=10)

    passed = all(result["status"] == "PASS" for result in browser_results)
    report = {
        "schema_version": "publication_phase_a_container_smoke.v1",
        "status": "PASS" if passed else "FAIL",
        "content_hash": publication.identity.content_hash,
        "pdf_signature_valid": pdf_signature_valid,
        "pdf_page_count": pdf_page_count,
        "pdf_size_bytes": len(pdf),
        "browser_results": browser_results,
        "gcp_mutation_count": 0,
        "external_publication_count": 0,
        "telegram_api_call_count": 0,
    }
    (output_dir / "container-smoke-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


def _run_browser_qa(output_dir: Path) -> list[dict[str, object]]:
    from playwright.sync_api import sync_playwright

    results: list[dict[str, object]] = []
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
                    library_url = (
                        "http://127.0.0.1:8876/library?date_kst=2026-08-03"
                    )
                    page.goto(library_url, wait_until="networkidle")
                    library = page.evaluate(
                        """() => ({
                            overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth,
                            rowCount: document.querySelectorAll('.publication-row').length,
                            navVisible: Array.from(document.querySelectorAll('a[href="/library"]')).some(el => el.getBoundingClientRect().height >= 44)
                        })"""
                    )
                    detail_href = page.locator(".publication-row").get_attribute(
                        "href"
                    )
                    page.screenshot(
                        path=output_dir / f"{scheme}-{width}-library.png",
                        full_page=True,
                    )
                    page.goto(
                        "http://127.0.0.1:8876" + str(detail_href),
                        wait_until="networkidle",
                    )
                    page.keyboard.press("Tab")
                    detail = page.evaluate(
                        """() => {
                            const actions = Array.from(document.querySelectorAll('.publication-action'));
                            const activeStyle = getComputedStyle(document.activeElement);
                            return {
                                overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth,
                                actionCount: actions.length,
                                minActionHeight: Math.min(...actions.map(el => el.getBoundingClientRect().height)),
                                futureDisabled: Array.from(document.querySelectorAll('.future-channel')).every(el => el.getAttribute('aria-disabled') === 'true'),
                                futureInteractiveCount: document.querySelectorAll('.future-channel a, .future-channel button, .future-channel form').length,
                                focusOutlineWidth: parseFloat(activeStyle.outlineWidth || '0')
                            };
                        }"""
                    )
                    page.screenshot(
                        path=output_dir / f"{scheme}-{width}-detail.png",
                        full_page=True,
                    )
                    page.goto(
                        "http://127.0.0.1:8876"
                        + str(detail_href)
                        + "/report",
                        wait_until="networkidle",
                    )
                    report_page = page.evaluate(
                        """() => ({
                            overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth,
                            scriptCount: document.querySelectorAll('script').length,
                            sourceSectionCount: document.querySelectorAll('#sources').length,
                            hasDisclosure: document.body.innerText.includes('투자 권유가 아닙니다')
                        })"""
                    )
                    page.screenshot(
                        path=output_dir / f"{scheme}-{width}-report.png",
                        full_page=True,
                    )
                    passed = bool(
                        not library["overflow"]
                        and library["rowCount"] == 1
                        and library["navVisible"]
                        and not detail["overflow"]
                        and detail["actionCount"] == 3
                        and detail["minActionHeight"] >= 44
                        and detail["futureDisabled"]
                        and detail["futureInteractiveCount"] == 0
                        and detail["focusOutlineWidth"] >= 2
                        and not report_page["overflow"]
                        and report_page["scriptCount"] == 0
                        and report_page["sourceSectionCount"] == 1
                        and report_page["hasDisclosure"]
                        and not console_errors
                    )
                    result = {
                        "scheme": scheme,
                        "width": width,
                        "status": "PASS" if passed else "FAIL",
                        "library": library,
                        "detail": detail,
                        "report": report_page,
                        "console_error_count": len(console_errors),
                    }
                    results.append(result)
                    context.close()
                    if not passed:
                        raise RuntimeError("browser_qa_failed")
        finally:
            browser.close()
    return results


def _wait_for_server(url: str) -> None:
    for _ in range(40):
        try:
            with urlopen(url, timeout=1) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(0.25)
    raise RuntimeError("preview_server_not_ready")


if __name__ == "__main__":
    raise SystemExit(main())
