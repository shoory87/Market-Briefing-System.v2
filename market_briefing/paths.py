from __future__ import annotations

from pathlib import Path

from .errors import MarketBriefingError


PROJECT_MARKERS = ("docs", "fixtures", "configs")


class PathResolutionError(MarketBriefingError):
    """Raised when project-relative paths cannot be resolved."""


def find_project_root(start: Path | None = None) -> Path:
    current = (start or Path.cwd()).resolve()
    if current.is_file():
        current = current.parent

    for candidate in (current, *current.parents):
        if all((candidate / marker).exists() for marker in PROJECT_MARKERS):
            return candidate

    raise PathResolutionError(
        f"Cannot find project root from {current}. "
        f"Expected markers: {', '.join(PROJECT_MARKERS)}"
    )


def resolve_project_path(project_root: Path, value: str | Path) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path
    return (project_root / path).resolve()


def output_date_from_as_of(as_of_kst: str) -> str:
    if "T" in as_of_kst:
        return as_of_kst.split("T", 1)[0]
    return as_of_kst.split(" ", 1)[0]


def build_run_dir(output_dir: Path, as_of_kst: str, briefing_type: str) -> Path:
    return output_dir / output_date_from_as_of(as_of_kst) / briefing_type
