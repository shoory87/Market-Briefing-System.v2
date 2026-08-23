from __future__ import annotations

from typing import Protocol

from ..errors import MarketBriefingError


class PublicationPdfError(MarketBriefingError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class HtmlToPdfEngine(Protocol):
    def render(self, html: str) -> bytes: ...


def render_publication_pdf(
    html: bytes,
    engine: HtmlToPdfEngine,
) -> bytes:
    try:
        decoded = html.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise PublicationPdfError("invalid_html_encoding") from exc
    try:
        pdf = engine.render(decoded)
    except PublicationPdfError:
        raise
    except Exception as exc:
        raise PublicationPdfError("pdf_render_failed") from exc
    if not isinstance(pdf, bytes) or not pdf.startswith(b"%PDF-"):
        raise PublicationPdfError("invalid_pdf_output")
    return pdf


class PlaywrightPdfEngine:
    def render(self, html: str) -> bytes:
        try:
            from playwright.sync_api import sync_playwright
        except (ImportError, ModuleNotFoundError) as exc:
            raise PublicationPdfError("pdf_engine_unavailable") from exc
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True)
                try:
                    page = browser.new_page()
                    page.set_content(html, wait_until="load")
                    output = page.pdf(
                        format="A4",
                        tagged=True,
                        print_background=True,
                        prefer_css_page_size=True,
                        margin={
                            "top": "12mm",
                            "right": "12mm",
                            "bottom": "14mm",
                            "left": "12mm",
                        },
                    )
                finally:
                    browser.close()
        except PublicationPdfError:
            raise
        except Exception as exc:
            raise PublicationPdfError("pdf_render_failed") from exc
        return bytes(output)
