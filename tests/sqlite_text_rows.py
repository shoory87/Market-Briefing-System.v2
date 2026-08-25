from __future__ import annotations

from typing import Protocol


class _TextRowCursor(Protocol):
    def fetchone(self) -> tuple[str, ...] | None: ...


def fetch_text_row(cursor: _TextRowCursor) -> tuple[str, ...] | None:
    return cursor.fetchone()
