from __future__ import annotations

import os
import struct
import tempfile
import unittest
import zlib
from unittest.mock import patch
from pathlib import Path
import re

from market_briefing.instagram_models import InstagramCard
from market_briefing.renderer.instagram import (
    InstagramImageError,
    InstagramRenderResult,
    contrast_ratio,
    render_instagram_card_document,
    render_instagram_png,
    instagram_renderer_version,
)


class CapturingEngine:
    def __init__(
        self,
        *,
        rendered_width: int | None = None,
        rendered_height: int | None = None,
        overflow_x: bool = False,
        overflow_y: bool = False,
    ) -> None:
        self.rendered_width = rendered_width
        self.rendered_height = rendered_height
        self.overflow_x = overflow_x
        self.overflow_y = overflow_y

    def render(self, html: str, width: int, height: int) -> InstagramRenderResult:
        self.html = html
        self.width = width
        self.height = height
        return InstagramRenderResult(
            png=getattr(
                self,
                "rendered_png",
                _png(
                    self.rendered_width or width,
                    self.rendered_height or height,
                ),
            ),
            overflow_x=self.overflow_x,
            overflow_y=self.overflow_y,
        )


class InstagramRendererTests(unittest.TestCase):
    def test_document_is_standalone_script_free_and_escaped(self) -> None:
        card = _card().model_copy(
            update={"title": '<img src=x onerror="alert(1)">'},
        )

        html = render_instagram_card_document(
            card,
            "4x5",
            total_cards=4,
        ).decode("utf-8")

        self.assertIn("<!doctype html>", html.lower())
        self.assertIn("<style>", html)
        self.assertIn("1080 × 1350", html)
        self.assertIn("&lt;img", html)
        self.assertNotIn("<script", html.lower())
        self.assertNotIn("http://", html.lower())
        self.assertNotIn("https://", html.lower())
        self.assertNotIn("<img src=x", html.lower())

    def test_all_layouts_render_exact_png_dimensions(self) -> None:
        for layout, dimensions in (
            ("4x5", (1080, 1350)),
            ("1x1", (1080, 1080)),
            ("9x16", (1080, 1920)),
        ):
            with self.subTest(layout=layout):
                engine = CapturingEngine()
                html = render_instagram_card_document(
                    _card(), layout, total_cards=4
                )
                png = render_instagram_png(html, layout, engine)

                self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
                self.assertEqual((engine.width, engine.height), dimensions)
                self.assertIn("투자 권유 아님", engine.html)

    def test_wrong_dimensions_and_overflow_fail_closed(self) -> None:
        html = render_instagram_card_document(_card(), "4x5", total_cards=4)
        for engine, code in (
            (
                CapturingEngine(rendered_width=1079),
                "invalid_instagram_png_dimensions",
            ),
            (CapturingEngine(overflow_x=True), "instagram_card_overflow"),
            (CapturingEngine(overflow_y=True), "instagram_card_overflow"),
        ):
            with self.subTest(code=code):
                with self.assertRaisesRegex(InstagramImageError, code):
                    render_instagram_png(html, "4x5", engine)

    def test_truncated_png_without_iend_fails_closed(self) -> None:
        html = render_instagram_card_document(_card(), "4x5", total_cards=4)
        engine = CapturingEngine()
        engine.rendered_png = _truncated_png(1080, 1350)

        with self.assertRaisesRegex(
            InstagramImageError,
            "invalid_instagram_png",
        ):
            render_instagram_png(html, "4x5", engine)

    def test_png_crc_duplicate_ihdr_and_trailing_bytes_fail_closed(self) -> None:
        html = render_instagram_card_document(_card(), "4x5", total_cards=4)
        valid = _png(1080, 1350)
        bad_crc = bytearray(valid)
        bad_crc[29] ^= 1
        duplicate_ihdr = valid[:-12] + valid[8:33] + valid[-12:]
        for payload in (
            bytes(bad_crc),
            duplicate_ihdr,
            _png(0, 1350),
            valid + b"trailing",
        ):
            engine = CapturingEngine()
            engine.rendered_png = payload
            with self.subTest(payload_length=len(payload)):
                with self.assertRaisesRegex(
                    InstagramImageError,
                    "invalid_instagram_png",
                ):
                    render_instagram_png(html, "4x5", engine)

    def test_png_with_crc_valid_but_undecodable_idat_fails_closed(self) -> None:
        html = render_instagram_card_document(_card(), "4x5", total_cards=4)
        ihdr = struct.pack(">II", 1080, 1350) + b"\x08\x00\x00\x00\x00"
        engine = CapturingEngine()
        engine.rendered_png = b"\x89PNG\r\n\x1a\n" + b"".join(
            (
                _chunk(b"IHDR", ihdr),
                _chunk(b"IDAT", b"not-zlib-data"),
                _chunk(b"IEND", b""),
            )
        )

        with self.assertRaisesRegex(
            InstagramImageError,
            "invalid_instagram_png",
        ):
            render_instagram_png(html, "4x5", engine)

    def test_png_decompression_rejects_unconsumed_tail_without_flush(self) -> None:
        from market_briefing.renderer.instagram import _validate_png_scanlines

        class BoundedDecoder:
            eof = False
            unused_data = b""
            unconsumed_tail = b"compressed-tail"

            def __init__(self) -> None:
                self.flush_called = False

            def decompress(self, compressed: bytes, max_length: int) -> bytes:
                del compressed
                return b"\x00" * max_length

            def flush(self) -> bytes:
                self.flush_called = True
                return b"x" * 1_000_000

        decoder = BoundedDecoder()
        with (
            patch(
                "market_briefing.renderer.instagram.zlib.decompressobj",
                return_value=decoder,
            ),
            self.assertRaisesRegex(
                InstagramImageError,
                "invalid_instagram_png",
            ),
        ):
            _validate_png_scanlines(b"compressed", (1, 1), 8, 0)

        self.assertFalse(decoder.flush_called)

    def test_palette_meets_wcag_contrast(self) -> None:
        css = Path(
            "market_briefing/publication_static/instagram_card.css"
        ).read_text(encoding="utf-8")
        palette = dict(
            re.findall(r"--([a-z-]+):\s*(#[0-9a-fA-F]{6})", css)
        )

        self.assertGreaterEqual(
            contrast_ratio(palette["ink"], palette["canvas"]), 4.5
        )
        self.assertGreaterEqual(
            contrast_ratio(palette["muted"], palette["canvas"]), 4.5
        )
        self.assertGreaterEqual(
            contrast_ratio(palette["canvas"], palette["accent"]), 4.5
        )

    def test_renderer_version_includes_runtime_environment_fingerprint(self) -> None:
        with patch(
            "market_briefing.renderer.instagram._renderer_environment_fingerprint",
            return_value="runtime-a",
            create=True,
        ):
            first = instagram_renderer_version()
        with patch(
            "market_briefing.renderer.instagram._renderer_environment_fingerprint",
            return_value="runtime-b",
            create=True,
        ):
            second = instagram_renderer_version()

        self.assertNotEqual(first, second)

    def test_font_fingerprint_falls_back_to_windows_font_bytes(self) -> None:
        from market_briefing.renderer.instagram import _resolved_font_paths

        with tempfile.TemporaryDirectory() as tmp:
            windows_dir = Path(tmp)
            fonts_dir = windows_dir / "Fonts"
            fonts_dir.mkdir()
            font_path = fonts_dir / "malgun.ttf"
            font_path.write_bytes(b"deterministic-test-font")
            with (
                patch.dict(os.environ, {"WINDIR": str(windows_dir)}),
                patch(
                    "market_briefing.renderer.instagram.shutil.which",
                    return_value=None,
                ),
            ):
                resolved = _resolved_font_paths()

            self.assertEqual(resolved, (font_path.resolve(),))

    def test_renderer_network_route_aborts_and_records_external_resource(self) -> None:
        from market_briefing.renderer.instagram import (
            PlaywrightInstagramImageEngine,
        )

        class Request:
            url = "https://example.invalid/tracker.png"

        class Route:
            request = Request()

            def __init__(self) -> None:
                self.aborted = False
                self.continued = False

            def abort(self) -> None:
                self.aborted = True

            def continue_(self) -> None:
                self.continued = True

        engine = PlaywrightInstagramImageEngine()
        route = Route()
        engine._guard_route(route)

        self.assertTrue(route.aborted)
        self.assertFalse(route.continued)
        self.assertEqual(
            engine.external_attempts,
            ("https://example.invalid/tracker.png",),
        )


def _card() -> InstagramCard:
    return InstagramCard(
        card_id="cover",
        sequence=1,
        role="cover",
        eyebrow="WEEKLY STRATEGY",
        title="주간 전략 리포트",
        body="대형주 수급 확인 장세\n수급의 지속성을 확인합니다.",
        bullets=("외국인 현물 순매수", "프로그램 매매 방향"),
        source_labels=("KRX 공식 데이터",),
        alt_text="주간 전략 리포트 표지",
    )


def _png(width: int, height: int) -> bytes:
    ihdr = struct.pack(">II", width, height) + b"\x08\x00\x00\x00\x00"
    rows = (b"\x00" + (b"\x00" * width)) * height
    return b"\x89PNG\r\n\x1a\n" + b"".join(
        (
            _chunk(b"IHDR", ihdr),
            _chunk(b"IDAT", zlib.compress(rows)),
            _chunk(b"IEND", b""),
        )
    )


def _truncated_png(width: int, height: int) -> bytes:
    return b"\x89PNG\r\n\x1a\n" + _chunk(
        b"IHDR",
        struct.pack(">II", width, height) + b"\x08\x06\x00\x00\x00",
    )


def _chunk(chunk_type: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + chunk_type
        + data
        + struct.pack(">I", zlib.crc32(chunk_type + data) & 0xFFFFFFFF)
    )


if __name__ == "__main__":
    unittest.main()
