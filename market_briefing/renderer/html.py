from __future__ import annotations

from pathlib import Path

from jinja2 import (
    Environment,
    FileSystemLoader,
    StrictUndefined,
    select_autoescape,
)

from ..publication_models import PublicationPackage


_PACKAGE_DIR = Path(__file__).resolve().parents[1]
_TEMPLATE_DIR = _PACKAGE_DIR / "publication_templates"
_STATIC_DIR = _PACKAGE_DIR / "publication_static"
_STRATEGY_TYPES = {"weekly_strategy_report", "monthly_strategy_report"}
_VERIFICATION_LABELS = {
    "confirmed": "확인됨",
    "partially_confirmed": "일부 확인",
    "needs_confirmation": "추가 검증 중",
}
_ENV = Environment(
    loader=FileSystemLoader(_TEMPLATE_DIR),
    autoescape=select_autoescape(("html",)),
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
)


def render_publication_html(package: PublicationPackage) -> bytes:
    report_css = (_STATIC_DIR / "report.css").read_text(encoding="utf-8")
    strategy_layout = package.identity.briefing_type in _STRATEGY_TYPES
    rendered = _ENV.get_template("report.html").render(
        publication=package,
        report_css=report_css,
        strategy_layout=strategy_layout,
        verification_labels=_VERIFICATION_LABELS,
    )
    return rendered.encode("utf-8")
