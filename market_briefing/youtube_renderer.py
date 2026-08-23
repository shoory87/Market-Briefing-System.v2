from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from .errors import MarketBriefingError
from .youtube_builder import YOUTUBE_TRANSITIONS
from .youtube_models import YouTubePackage, canonical_youtube_hash


_PACKAGE_DIR = Path(__file__).resolve().parent
_TEMPLATE_DIR = _PACKAGE_DIR / "publication_templates"
_TEMPLATE_NAMES = (
    "youtube_long_script.md",
    "youtube_shorts_script.md",
    "youtube_video_prompt.md",
)
_ENV = Environment(
    loader=FileSystemLoader(_TEMPLATE_DIR),
    autoescape=False,
    undefined=StrictUndefined,
    keep_trailing_newline=True,
    newline_sequence="\n",
)
_RAW_HTML = re.compile(r"<\s*/?\s*[A-Za-z!]", re.IGNORECASE)
_RESOURCE_URL = re.compile(
    r"(?<![A-Za-z0-9_])(?:https?|ftp|file|javascript|data):",
    re.IGNORECASE,
)
_PROTOCOL_RELATIVE_URL = re.compile(
    r"(?<![A-Za-z0-9_:/.])//(?:\[[^\]\s]+\]|[^\s/()<>{}\[\]]+)"
    r"(?:[/?#][^\s)]*)?",
    re.IGNORECASE,
)
_MARKDOWN_IMAGE = re.compile(r"!\[")


class YouTubeRenderError(MarketBriefingError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


def youtube_adapter_version() -> str:
    digest = hashlib.sha256(
        b"\0".join(
            (
                *(
                    (_TEMPLATE_DIR / template_name).read_bytes()
                    for template_name in _TEMPLATE_NAMES
                ),
                (_PACKAGE_DIR / "youtube_builder.py").read_bytes(),
                (_PACKAGE_DIR / "youtube_models.py").read_bytes(),
                (_PACKAGE_DIR / "youtube_renderer.py").read_bytes(),
                (_PACKAGE_DIR / "youtube_worker.py").read_bytes(),
                json.dumps(
                    YOUTUBE_TRANSITIONS,
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode("utf-8"),
                b"youtube-markdown-utf8-lf.v1",
            )
        )
    ).hexdigest()[:16]
    return f"youtube-adapter.v1-{digest}"


def render_youtube_artifacts(package: YouTubePackage) -> dict[str, bytes]:
    if package.package_hash != canonical_youtube_hash(package):
        raise YouTubeRenderError("invalid_youtube_package_hash")
    _validate_markdown_inputs(package)
    fact_map = {fact.fact_id: fact for fact in package.editorial.facts}
    chapter_by_segment = {
        segment_id: chapter
        for chapter in package.editorial.chapters
        for segment_id in chapter.segment_ids
    }
    long_segments = tuple(
        {
            "segment": segment,
            "chapter": chapter_by_segment[segment.segment_id],
            "transition": YOUTUBE_TRANSITIONS[segment.transition_id],
            "facts": tuple(fact_map[fact_id] for fact_id in segment.fact_ids),
        }
        for segment in package.editorial.long_script.segments
    )
    shorts_segments = tuple(
        {
            "segment": segment,
            "transition": YOUTUBE_TRANSITIONS[segment.transition_id],
            "facts": tuple(fact_map[fact_id] for fact_id in segment.fact_ids),
        }
        for segment in package.editorial.shorts_script.segments
    )
    segment_map = {
        segment.segment_id: segment
        for segment in (
            *package.editorial.long_script.segments,
            *package.editorial.shorts_script.segments,
        )
    }
    scenes = tuple(
        {
            "scene": scene,
            "segment": segment_map[scene.segment_id],
            "facts": tuple(
                fact_map[fact_id]
                for fact_id in segment_map[scene.segment_id].fact_ids
            ),
        }
        for scene in package.editorial.scenes
    )
    context = {
        "package": package,
        "long_segments": long_segments,
        "shorts_segments": shorts_segments,
        "scenes": scenes,
    }
    package_json = (
        json.dumps(
            package.model_dump(mode="json"),
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        )
        + "\n"
    ).encode("utf-8")
    return {
        "youtube_package.json": package_json,
        "long_script.md": _render_template("youtube_long_script.md", context),
        "shorts_script.md": _render_template("youtube_shorts_script.md", context),
        "video_prompt.md": _render_template("youtube_video_prompt.md", context),
    }


def _render_template(template_name: str, context: dict[str, object]) -> bytes:
    try:
        rendered = _ENV.get_template(template_name).render(**context)
    except Exception as exc:
        raise YouTubeRenderError("youtube_template_failed") from exc
    normalized = rendered.replace("\r\n", "\n").replace("\r", "\n")
    if not normalized.endswith("\n"):
        normalized += "\n"
    return normalized.encode("utf-8")


def _validate_markdown_inputs(package: YouTubePackage) -> None:
    for value in _iter_strings(package.model_dump(mode="json")):
        if (
            _RAW_HTML.search(value)
            or _RESOURCE_URL.search(value)
            or _PROTOCOL_RELATIVE_URL.search(value)
            or _MARKDOWN_IMAGE.search(value)
        ):
            raise YouTubeRenderError("unsafe_youtube_markdown")


def _iter_strings(value: object):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _iter_strings(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _iter_strings(item)
