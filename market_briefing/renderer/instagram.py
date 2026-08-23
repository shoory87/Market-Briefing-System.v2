from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import shutil
import struct
import subprocess
from typing import Protocol
from urllib.parse import urlsplit
import zlib

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from ..errors import MarketBriefingError
from ..instagram_models import InstagramCard, InstagramLayout, layout_dimensions


_PACKAGE_DIR = Path(__file__).resolve().parent.parent
_TEMPLATE_DIR = _PACKAGE_DIR / "publication_templates"
_STATIC_DIR = _PACKAGE_DIR / "publication_static"
_ENV = Environment(
    loader=FileSystemLoader(_TEMPLATE_DIR),
    autoescape=select_autoescape(("html",)),
    undefined=StrictUndefined,
)
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_MAX_PNG_PAYLOAD_BYTES = 32 * 1024 * 1024
_MAX_PNG_DECODED_BYTES = 32 * 1024 * 1024
_PNG_CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
_PNG_BIT_DEPTHS = {
    0: frozenset((1, 2, 4, 8, 16)),
    2: frozenset((8, 16)),
    3: frozenset((1, 2, 4, 8)),
    4: frozenset((8, 16)),
    6: frozenset((8, 16)),
}
_PLAYWRIGHT_RUNTIME_VERSION = "1.62.0"


class InstagramImageError(MarketBriefingError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


@dataclass(frozen=True, slots=True)
class InstagramRenderResult:
    png: bytes
    overflow_x: bool
    overflow_y: bool


class InstagramImageEngine(Protocol):
    def render(
        self,
        html: str,
        width: int,
        height: int,
    ) -> InstagramRenderResult: ...


class PlaywrightInstagramImageEngine:
    def __init__(self) -> None:
        self._playwright = None
        self._browser = None
        self._page = None
        self._external_attempts: list[str] = []

    @property
    def external_attempts(self) -> tuple[str, ...]:
        return tuple(self._external_attempts)

    def __enter__(self) -> PlaywrightInstagramImageEngine:
        try:
            from playwright.sync_api import sync_playwright

            self._playwright = sync_playwright().start()
            self._browser = self._playwright.chromium.launch(headless=True)
            self._page = self._browser.new_page(
                viewport={"width": 1080, "height": 1350},
                device_scale_factor=1,
            )
            self._page.route("**/*", self._guard_route)
            return self
        except Exception as exc:
            self._close()
            raise InstagramImageError(
                "instagram_engine_unavailable"
            ) from exc

    def __exit__(self, exc_type, exc, traceback) -> None:
        del exc_type, exc, traceback
        self._close()

    def render(
        self,
        html: str,
        width: int,
        height: int,
    ) -> InstagramRenderResult:
        if self._page is None:
            with self:
                return self._render_page(html, width, height)
        return self._render_page(html, width, height)

    def _render_page(
        self,
        html: str,
        width: int,
        height: int,
    ) -> InstagramRenderResult:
        external_attempt_count = len(self._external_attempts)
        try:
            page = self._page
            if page is None:
                raise InstagramImageError("instagram_engine_unavailable")
            page.set_viewport_size({"width": width, "height": height})
            page.set_content(html, wait_until="load")
            if len(self._external_attempts) != external_attempt_count:
                raise InstagramImageError("instagram_external_resource")
            card = page.locator(".instagram-card")
            metrics = card.evaluate(
                """element => ({
                    overflowX: element.scrollWidth > element.clientWidth,
                    overflowY: element.scrollHeight > element.clientHeight
                })"""
            )
            png = card.screenshot(type="png")
            if len(self._external_attempts) != external_attempt_count:
                raise InstagramImageError("instagram_external_resource")
            return InstagramRenderResult(
                png=png,
                overflow_x=bool(metrics["overflowX"]),
                overflow_y=bool(metrics["overflowY"]),
            )
        except InstagramImageError:
            raise
        except Exception as exc:
            if len(self._external_attempts) != external_attempt_count:
                raise InstagramImageError(
                    "instagram_external_resource"
                ) from exc
            raise InstagramImageError(
                "instagram_engine_unavailable"
            ) from exc

    def _guard_route(self, route: object) -> None:
        url = str(route.request.url)
        scheme = urlsplit(url).scheme.casefold()
        if scheme not in {"", "about", "blob", "data"}:
            self._external_attempts.append(url)
            route.abort()
            return
        route.continue_()

    def _close(self) -> None:
        try:
            if self._browser is not None:
                self._browser.close()
        finally:
            self._browser = None
            self._page = None
            if self._playwright is not None:
                self._playwright.stop()
                self._playwright = None


def instagram_renderer_version() -> str:
    digest = hashlib.sha256(
        b"\0".join(
            (
                (_TEMPLATE_DIR / "instagram_card.html").read_bytes(),
                (_STATIC_DIR / "instagram_card.css").read_bytes(),
                (
                    "playwright="
                    + _PLAYWRIGHT_RUNTIME_VERSION
                    + ";viewport-screenshot=v1"
                ).encode("ascii"),
                _renderer_environment_fingerprint().encode("ascii"),
            )
        )
    ).hexdigest()[:16]
    return f"instagram-renderer.v1-{digest}"


@lru_cache(maxsize=1)
def _renderer_environment_fingerprint() -> str:
    digest = hashlib.sha256()
    declared = os.environ.get(
        "INSTAGRAM_RENDERER_ENVIRONMENT_ID",
        "host-environment",
    )
    digest.update(declared.encode("utf-8", errors="replace"))
    digest.update(platform.platform().encode("utf-8", errors="replace"))
    digest.update(_playwright_browser_profile().encode("utf-8"))
    for font_path in _resolved_font_paths():
        digest.update(str(font_path).encode("utf-8", errors="replace"))
        try:
            digest.update(font_path.read_bytes())
        except OSError:
            digest.update(b"unreadable-font")
    return digest.hexdigest()


def _playwright_browser_profile() -> str:
    try:
        spec = importlib.util.find_spec("playwright")
        if spec is None or spec.origin is None:
            return "playwright-browser=unavailable"
        metadata_path = (
            Path(spec.origin).parent / "driver" / "package" / "browsers.json"
        )
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        profiles = sorted(
            f"{item['name']}:{item['revision']}:{item.get('browserVersion', '')}"
            for item in metadata.get("browsers", ())
            if item.get("name") in {"chromium", "chromium-headless-shell"}
        )
        return "playwright-browser=" + ",".join(profiles)
    except (ImportError, KeyError, OSError, TypeError, ValueError):
        return "playwright-browser=unavailable"


def _resolved_font_paths() -> tuple[Path, ...]:
    command = shutil.which("fc-match")
    paths: set[Path] = set()
    if command is not None:
        for family in (
            "Noto Sans KR",
            "Malgun Gothic",
            "Apple SD Gothic Neo",
            "sans-serif",
        ):
            try:
                result = subprocess.run(
                    [command, "--format=%{file}\n", family],
                    check=True,
                    capture_output=True,
                    text=True,
                    timeout=3,
                )
            except (OSError, subprocess.SubprocessError):
                continue
            for raw_path in result.stdout.splitlines():
                candidate = Path(raw_path.strip())
                if candidate.is_file():
                    paths.add(candidate.resolve())
    if not paths:
        paths.update(_fallback_font_paths())
    return tuple(sorted(paths, key=lambda path: str(path).casefold()))


def _fallback_font_paths() -> tuple[Path, ...]:
    directories: list[Path] = []
    windows_dir = os.environ.get("WINDIR")
    local_app_data = os.environ.get("LOCALAPPDATA")
    if windows_dir:
        directories.append(Path(windows_dir) / "Fonts")
    if local_app_data:
        directories.append(
            Path(local_app_data) / "Microsoft" / "Windows" / "Fonts"
        )
    directories.extend(
        (
            Path("/System/Library/Fonts"),
            Path("/Library/Fonts"),
        )
    )
    family_markers = (
        "applesdgothic",
        "arial",
        "malgun",
        "noto",
        "segoeui",
    )
    paths: set[Path] = set()
    for directory in directories:
        if not directory.is_dir():
            continue
        try:
            candidates = directory.iterdir()
            for candidate in candidates:
                name = candidate.name.casefold().replace(" ", "")
                if (
                    candidate.is_file()
                    and candidate.suffix.casefold() in {".otf", ".ttc", ".ttf"}
                    and any(marker in name for marker in family_markers)
                ):
                    paths.add(candidate.resolve())
        except OSError:
            continue
    return tuple(sorted(paths, key=lambda path: str(path).casefold()))


def render_instagram_card_document(
    card: InstagramCard,
    layout: InstagramLayout,
    *,
    total_cards: int,
) -> bytes:
    width, height = layout_dimensions(layout)
    try:
        css = (_STATIC_DIR / "instagram_card.css").read_text(encoding="utf-8")
        rendered = _ENV.get_template("instagram_card.html").render(
            card=card,
            layout=layout,
            width=width,
            height=height,
            total_cards=total_cards,
            card_css=css,
        )
    except (OSError, UnicodeError) as exc:
        raise InstagramImageError("instagram_template_unavailable") from exc
    return rendered.encode("utf-8")


def render_instagram_png(
    html: bytes,
    layout: InstagramLayout,
    engine: InstagramImageEngine,
) -> bytes:
    width, height = layout_dimensions(layout)
    try:
        rendered = engine.render(html.decode("utf-8"), width, height)
    except UnicodeDecodeError as exc:
        raise InstagramImageError("invalid_instagram_html") from exc
    if rendered.overflow_x or rendered.overflow_y:
        raise InstagramImageError("instagram_card_overflow")
    validate_instagram_png(rendered.png, (width, height))
    return rendered.png


def validate_instagram_png(
    payload: bytes,
    expected_dimensions: tuple[int, int] | None = None,
) -> tuple[int, int]:
    dimensions = _png_dimensions(payload)
    if expected_dimensions is not None and dimensions != expected_dimensions:
        raise InstagramImageError("invalid_instagram_png_dimensions")
    return dimensions


def contrast_ratio(foreground: str, background: str) -> float:
    high, low = sorted(
        (_relative_luminance(foreground), _relative_luminance(background)),
        reverse=True,
    )
    return (high + 0.05) / (low + 0.05)


def _png_dimensions(payload: bytes) -> tuple[int, int]:
    if (
        not payload.startswith(_PNG_SIGNATURE)
        or len(payload) > _MAX_PNG_PAYLOAD_BYTES
    ):
        raise InstagramImageError("invalid_instagram_png")
    offset = len(_PNG_SIGNATURE)
    dimensions: tuple[int, int] | None = None
    bit_depth: int | None = None
    color_type: int | None = None
    ihdr_count = 0
    idat_parts: list[bytes] = []
    idat_closed = False
    seen_plte = False
    chunk_index = 0
    while offset < len(payload):
        if len(payload) - offset < 12:
            raise InstagramImageError("invalid_instagram_png")
        length = struct.unpack(">I", payload[offset : offset + 4])[0]
        chunk_type = payload[offset + 4 : offset + 8]
        chunk_end = offset + 12 + length
        if chunk_end > len(payload):
            raise InstagramImageError("invalid_instagram_png")
        data = payload[offset + 8 : offset + 8 + length]
        expected_crc = struct.unpack(">I", payload[offset + 8 + length : chunk_end])[0]
        actual_crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
        if expected_crc != actual_crc:
            raise InstagramImageError("invalid_instagram_png")
        if chunk_type == b"IHDR":
            ihdr_count += 1
            if chunk_index != 0 or ihdr_count != 1 or length != 13:
                raise InstagramImageError("invalid_instagram_png")
            (
                width,
                height,
                bit_depth,
                color_type,
                compression_method,
                filter_method,
                interlace_method,
            ) = struct.unpack(">IIBBBBB", data)
            if (
                width <= 0
                or height <= 0
                or color_type not in _PNG_CHANNELS
                or bit_depth not in _PNG_BIT_DEPTHS[color_type]
                or compression_method != 0
                or filter_method != 0
                or interlace_method != 0
            ):
                raise InstagramImageError("invalid_instagram_png")
            dimensions = (width, height)
        elif chunk_type == b"PLTE":
            if dimensions is None or idat_parts or seen_plte:
                raise InstagramImageError("invalid_instagram_png")
            if length == 0 or length % 3 != 0 or length > 768:
                raise InstagramImageError("invalid_instagram_png")
            seen_plte = True
        elif chunk_type == b"IDAT":
            if dimensions is None or idat_closed:
                raise InstagramImageError("invalid_instagram_png")
            idat_parts.append(data)
        elif chunk_type == b"IEND":
            if length != 0 or dimensions is None or not idat_parts:
                raise InstagramImageError("invalid_instagram_png")
            if chunk_end != len(payload):
                raise InstagramImageError("invalid_instagram_png")
            if color_type == 3 and not seen_plte:
                raise InstagramImageError("invalid_instagram_png")
            _validate_png_scanlines(
                b"".join(idat_parts),
                dimensions,
                bit_depth,
                color_type,
            )
            return dimensions
        elif dimensions is None:
            raise InstagramImageError("invalid_instagram_png")
        elif chunk_type[0] & 0x20 == 0:
            raise InstagramImageError("invalid_instagram_png")
        if idat_parts and chunk_type not in (b"IDAT", b"IEND"):
            idat_closed = True
        offset = chunk_end
        chunk_index += 1
    raise InstagramImageError("invalid_instagram_png")


def _validate_png_scanlines(
    compressed: bytes,
    dimensions: tuple[int, int],
    bit_depth: int | None,
    color_type: int | None,
) -> None:
    if bit_depth is None or color_type is None:
        raise InstagramImageError("invalid_instagram_png")
    width, height = dimensions
    bits_per_row = width * _PNG_CHANNELS[color_type] * bit_depth
    row_bytes = (bits_per_row + 7) // 8
    expected_size = height * (row_bytes + 1)
    if expected_size <= 0 or expected_size > _MAX_PNG_DECODED_BYTES:
        raise InstagramImageError("invalid_instagram_png")
    decoder = zlib.decompressobj()
    try:
        decoded = decoder.decompress(compressed, expected_size + 1)
    except zlib.error as exc:
        raise InstagramImageError("invalid_instagram_png") from exc
    if (
        len(decoded) != expected_size
        or not decoder.eof
        or decoder.unused_data
        or decoder.unconsumed_tail
    ):
        raise InstagramImageError("invalid_instagram_png")
    if any(decoded[row * (row_bytes + 1)] > 4 for row in range(height)):
        raise InstagramImageError("invalid_instagram_png")


def _relative_luminance(color: str) -> float:
    if len(color) != 7 or not color.startswith("#"):
        raise ValueError("invalid_hex_color")
    try:
        channels = tuple(int(color[index : index + 2], 16) / 255 for index in (1, 3, 5))
    except ValueError as exc:
        raise ValueError("invalid_hex_color") from exc
    linear = tuple(
        value / 12.92
        if value <= 0.04045
        else ((value + 0.055) / 1.055) ** 2.4
        for value in channels
    )
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]
