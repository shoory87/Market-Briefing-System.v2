"""Strict presentation boundary for immutable Core report HTML."""
from __future__ import annotations
from html import escape
from html.parser import HTMLParser
from urllib.parse import urlparse

class SafeReaderHtml(str):
    """HTML produced only by sanitize_reader_html and safe for the reader template."""

_TAGS = {"article", "section", "main", "header", "footer", "h1", "h2", "h3", "h4", "p", "ul", "ol", "li", "strong", "em", "b", "i", "blockquote", "br", "hr", "table", "thead", "tbody", "tr", "th", "td", "a", "span", "div"}
_VOID = {"br", "hr"}
_DROP_CONTENT = {"script", "style", "iframe", "object", "embed", "svg", "math"}
_ATTRS = {"a": {"href", "title"}, "th": {"colspan", "rowspan", "scope"}, "td": {"colspan", "rowspan"}}

def _safe_href(value: str) -> bool:
    parsed = urlparse(value)
    return not parsed.scheme or parsed.scheme in {"http", "https", "mailto"}

class _ReaderSanitizer(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True); self.parts: list[str] = []; self.drop_depth = 0
    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag in _DROP_CONTENT: self.drop_depth += 1; return
        if self.drop_depth or tag not in _TAGS: return
        clean = []
        for key, value in attrs:
            key, value = key.lower(), value or ""
            if key not in _ATTRS.get(tag, set()) or key.startswith("on") or (key == "href" and not _safe_href(value)): continue
            clean.append(f' {key}="{escape(value, quote=True)}"')
        self.parts.append(f"<{tag}{''.join(clean)}>")
    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in _DROP_CONTENT: self.drop_depth = max(0, self.drop_depth - 1)
        elif not self.drop_depth and tag in _TAGS and tag not in _VOID: self.parts.append(f"</{tag}>")
    def handle_data(self, data: str) -> None:
        if not self.drop_depth: self.parts.append(escape(data))

def sanitize_reader_html(value: str) -> SafeReaderHtml:
    parser = _ReaderSanitizer(); parser.feed(value); parser.close()
    return SafeReaderHtml("".join(parser.parts))
