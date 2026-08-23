from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .errors import MarketBriefingError


class JsonFileError(MarketBriefingError):
    """Raised when a JSON file cannot be read or written."""


def load_json_file(path: Path) -> dict[str, Any]:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise JsonFileError(f"Cannot read JSON file: {path}") from exc

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise JsonFileError(f"Invalid JSON in {path}: {exc.msg}") from exc

    if not isinstance(data, dict):
        raise JsonFileError(f"Expected JSON object in {path}")

    return data


def write_json_file(path: Path, data: dict[str, Any]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    except OSError as exc:
        raise JsonFileError(f"Cannot write JSON file: {path}") from exc
