from __future__ import annotations

from datetime import date, datetime, UTC
import unittest

from market_briefing.dashboard_history import DashboardHistoryService
from market_briefing.dashboard_models import DashboardRun, DashboardStatus
from market_briefing.dashboard_repository import DashboardSnapshot


def _run(date_kst: date, briefing_type: str, namespace: str) -> DashboardRun:
    return DashboardRun(
        namespace=namespace,
        briefing_type=briefing_type,
        date_kst=date_kst,
        as_of_kst=f"{date_kst.isoformat()} 16:10",
        status=DashboardStatus.NORMAL,
        pipeline_status="completed",
        quality_score=98,
        professional_score=98,
        analyst_score=98,
        delivery_decision="send",
        telegram_dispatch_status="ready",
        telegram_api_call_performed=False,
        live_send_confirmed=False,
        durable_status="completed",
        issue_codes=(),
        updated_at=datetime.combine(date_kst, datetime.min.time(), tzinfo=UTC),
    )


class FakeHistoryReader:
    def __init__(self, snapshots: dict[date, DashboardSnapshot]) -> None:
        self.snapshots = snapshots
        self.requested_dates: list[date] = []

    def load_date(self, date_kst: date) -> DashboardSnapshot:
        self.requested_dates.append(date_kst)
        return self.snapshots.get(
            date_kst,
            DashboardSnapshot(date_kst=date_kst, runs=(), issues=()),
        )


class DashboardHistoryTests(unittest.TestCase):
    def test_history_filters_briefing_and_orders_newest_first(self) -> None:
        older = date(2026, 7, 20)
        newer = date(2026, 7, 21)
        reader = FakeHistoryReader(
            {
                older: DashboardSnapshot(
                    date_kst=older,
                    runs=(_run(older, "closing_briefing", "old"),),
                    issues=(),
                ),
                newer: DashboardSnapshot(
                    date_kst=newer,
                    runs=(
                        _run(newer, "morning_briefing", "other"),
                        _run(newer, "closing_briefing", "new"),
                    ),
                    issues=(),
                ),
            }
        )

        history = DashboardHistoryService(reader).load(
            "closing_briefing",
            end_date=newer,
        )

        self.assertEqual(tuple(run.namespace for run in history), ("new", "old"))
        self.assertEqual(len(reader.requested_dates), 7)

    def test_history_rejects_unknown_briefing_type(self) -> None:
        reader = FakeHistoryReader({})

        with self.assertRaises(ValueError):
            DashboardHistoryService(reader).load("unknown", date(2026, 7, 21))


if __name__ == "__main__":
    unittest.main()
