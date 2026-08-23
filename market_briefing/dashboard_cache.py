from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from threading import RLock
from time import monotonic
from typing import Protocol

from .dashboard_repository import DashboardLoadIssue, DashboardSnapshot


class _DashboardReader(Protocol):
    def load_date(self, date_kst: date) -> DashboardSnapshot: ...


@dataclass(frozen=True, slots=True)
class _CacheEntry:
    snapshot: DashboardSnapshot
    loaded_at: float


class CachedDashboardReader:
    def __init__(
        self,
        reader: _DashboardReader,
        ttl_seconds: int = 60,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        if ttl_seconds < 1:
            raise ValueError("cache TTL must be positive")
        self._reader = reader
        self._ttl_seconds = ttl_seconds
        self._clock = clock
        self._entries: OrderedDict[date, _CacheEntry] = OrderedDict()
        self._lock = RLock()

    def load_date(self, date_kst: date) -> DashboardSnapshot:
        now = self._clock()
        with self._lock:
            cached = self._entries.get(date_kst)
            if cached and now - cached.loaded_at <= self._ttl_seconds:
                self._entries.move_to_end(date_kst)
                return cached.snapshot
        try:
            snapshot = self._reader.load_date(date_kst)
        except OSError:
            if cached is None:
                raise
            return _stale_snapshot(cached.snapshot)
        with self._lock:
            self._entries[date_kst] = _CacheEntry(snapshot, now)
            self._entries.move_to_end(date_kst)
            while len(self._entries) > 32:
                self._entries.popitem(last=False)
        return snapshot


def _stale_snapshot(snapshot: DashboardSnapshot) -> DashboardSnapshot:
    stale_issue = DashboardLoadIssue(
        namespace="dashboard",
        code="dashboard_source_stale",
    )
    issues = tuple(issue for issue in snapshot.issues if issue.code != stale_issue.code)
    return DashboardSnapshot(
        date_kst=snapshot.date_kst,
        runs=snapshot.runs,
        issues=issues + (stale_issue,),
    )
