from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from typing import Protocol

from .dashboard_dry_run import BRIEFING_TYPES
from .dashboard_models import DashboardRun
from .dashboard_repository import DashboardSnapshot


class _DashboardReader(Protocol):
    def load_date(self, date_kst: date) -> DashboardSnapshot: ...


class DashboardHistoryService:
    def __init__(self, reader: _DashboardReader, window_days: int = 7) -> None:
        if window_days < 1 or window_days > 31:
            raise ValueError("history window must be between 1 and 31 days")
        self._reader = reader
        self._window_days = window_days

    def load(self, briefing_type: str, end_date: date) -> tuple[DashboardRun, ...]:
        if briefing_type not in BRIEFING_TYPES:
            raise ValueError("unsupported briefing type")
        runs: list[DashboardRun] = []
        dates = tuple(
            end_date - timedelta(days=offset)
            for offset in range(self._window_days)
        )
        with ThreadPoolExecutor(max_workers=min(4, self._window_days)) as executor:
            snapshots = executor.map(self._reader.load_date, dates)
        for snapshot in snapshots:
            runs.extend(
                run for run in snapshot.runs if run.briefing_type == briefing_type
            )
        runs.sort(
            key=lambda run: (
                run.updated_at.timestamp() if run.updated_at else 0.0,
                run.date_kst.toordinal(),
            ),
            reverse=True,
        )
        return tuple(runs)
