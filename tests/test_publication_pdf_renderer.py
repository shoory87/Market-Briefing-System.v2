from __future__ import annotations

import sys
from pathlib import Path
from types import ModuleType
import unittest
from unittest.mock import MagicMock, patch

from market_briefing.renderer.pdf import (
    PlaywrightPdfEngine,
    PublicationPdfError,
    render_publication_pdf,
)


class CapturingPdfEngine:
    def __init__(self, output: bytes = b"%PDF-1.7\nfixture") -> None:
        self.output = output
        self.html = ""

    def render(self, html: str) -> bytes:
        self.html = html
        return self.output


class FailingPdfEngine:
    def render(self, html: str) -> bytes:
        del html
        raise RuntimeError("credential-like provider detail")


class PublicationPdfRendererTests(unittest.TestCase):
    def test_pdf_renderer_passes_exact_utf8_html_to_engine(self) -> None:
        engine = CapturingPdfEngine()
        html = "<!doctype html><main>사실 잠금</main>".encode("utf-8")

        pdf = render_publication_pdf(html, engine)

        self.assertEqual(engine.html, html.decode("utf-8"))
        self.assertTrue(pdf.startswith(b"%PDF-"))

    def test_pdf_renderer_rejects_non_pdf_output(self) -> None:
        engine = CapturingPdfEngine(output=b"not a pdf")

        with self.assertRaises(PublicationPdfError) as captured:
            render_publication_pdf(b"<!doctype html>", engine)

        self.assertEqual(captured.exception.code, "invalid_pdf_output")
        self.assertEqual(str(captured.exception), "invalid_pdf_output")

    def test_pdf_renderer_normalizes_engine_error_without_raw_detail(self) -> None:
        with self.assertRaises(PublicationPdfError) as captured:
            render_publication_pdf(b"<!doctype html>", FailingPdfEngine())

        self.assertEqual(captured.exception.code, "pdf_render_failed")
        self.assertNotIn("credential-like", str(captured.exception))

    def test_pdf_renderer_rejects_non_utf8_html(self) -> None:
        with self.assertRaises(PublicationPdfError) as captured:
            render_publication_pdf(b"\xff\xfe", CapturingPdfEngine())

        self.assertEqual(captured.exception.code, "invalid_html_encoding")

    def test_playwright_engine_normalizes_missing_optional_runtime(self) -> None:
        with patch.dict(
            sys.modules,
            {"playwright": None, "playwright.sync_api": None},
        ):
            with self.assertRaises(PublicationPdfError) as captured:
                PlaywrightPdfEngine().render("<!doctype html>")

        self.assertEqual(captured.exception.code, "pdf_engine_unavailable")

    def test_playwright_engine_requests_tagged_pdf_output(self) -> None:
        page = MagicMock()
        page.pdf.return_value = b"%PDF-1.7\nfixture"
        browser = MagicMock()
        browser.new_page.return_value = page
        playwright = MagicMock()
        playwright.chromium.launch.return_value = browser
        context_manager = MagicMock()
        context_manager.__enter__.return_value = playwright
        sync_api = ModuleType("playwright.sync_api")
        sync_api.sync_playwright = MagicMock(return_value=context_manager)
        playwright_module = ModuleType("playwright")
        playwright_module.sync_api = sync_api

        with patch.dict(
            sys.modules,
            {
                "playwright": playwright_module,
                "playwright.sync_api": sync_api,
            },
        ):
            output = PlaywrightPdfEngine().render("<!doctype html>")

        self.assertEqual(output, b"%PDF-1.7\nfixture")
        self.assertIn("tagged", page.pdf.call_args.kwargs)
        self.assertIs(page.pdf.call_args.kwargs["tagged"], True)

    def test_publisher_container_uses_shared_browser_path_for_appuser(self) -> None:
        dockerfile = Path("Dockerfile.publisher").read_text(encoding="utf-8")
        pinned_browser_image = (
            "FROM mcr.microsoft.com/playwright/python:v1.62.0-noble@"
            "sha256:51d31fdfacb0cff99a1a724152e34ae408d2bd4e7da310ff157450f49261cc59"
        )

        self.assertIn(pinned_browser_image, dockerfile)
        self.assertIn(
            "PLAYWRIGHT_BROWSERS_PATH=/ms-playwright",
            dockerfile,
        )
        self.assertLess(
            dockerfile.index(pinned_browser_image),
            dockerfile.index("PLAYWRIGHT_BROWSERS_PATH=/ms-playwright"),
        )
        self.assertNotIn("playwright install", dockerfile)
        self.assertLess(
            dockerfile.index("chmod -R a+rX /ms-playwright"),
            dockerfile.index("USER appuser"),
        )
        self.assertIn("USER appuser", dockerfile)


if __name__ == "__main__":
    unittest.main()
