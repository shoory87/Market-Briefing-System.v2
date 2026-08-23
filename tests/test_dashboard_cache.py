from __future__ import annotations

from datetime import date
import unittest

from market_briefing.dashboard_cache import CachedDashboardReader
from market_briefing.dashboard_repository import DashboardSnapshot


class FakeReader:
    def __init__(self, snapshot: DashboardSnapshot) -> None:
        self.snapshot = snapshot
        self.calls = 0
        self.fail = False

    def load_date(self, date_kst: date) -> DashboardSnapshot:
        del date_kst
        self.calls += 1
        if self.fail:
            raise OSError("GCS unavailable")
        return self.snapshot


class FakeClock:
    def __init__(self) -> None:
        self.value = 100.0

    def __call__(self) -> float:
        return self.value


class DashboardCacheTests(unittest.TestCase):
    def setUp(self) -> None:
        self.date_kst = date(2026, 7, 21)
        self.snapshot = DashboardSnapshot(
            date_kst=self.date_kst,
            runs=(),
            issues=(),
        )
        self.reader = FakeReader(self.snapshot)
        self.clock = FakeClock()
        self.cache = CachedDashboardReader(
            self.reader,
            ttl_seconds=60,
            clock=self.clock,
        )

    def test_reuses_snapshot_within_ttl(self) -> None:
        first = self.cache.load_date(self.date_kst)
        second = self.cache.load_date(self.date_kst)

        self.assertIs(first, second)
        self.assertEqual(self.reader.calls, 1)

    def test_refreshes_snapshot_after_ttl(self) -> None:
        self.cache.load_date(self.date_kst)
        self.clock.value += 61

        self.cache.load_date(self.date_kst)

        self.assertEqual(self.reader.calls, 2)

    def test_returns_stale_snapshot_when_refresh_fails(self) -> None:
        self.cache.load_date(self.date_kst)
        self.clock.value += 61
        self.reader.fail = True

        stale = self.cache.load_date(self.date_kst)

        self.assertEqual(self.reader.calls, 2)
        self.assertEqual(stale.issues[-1].code, "dashboard_source_stale")


if __name__ == "__main__":
    unittest.main()
