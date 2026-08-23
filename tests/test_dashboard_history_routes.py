from __future__ import annotations

from datetime import date, datetime, UTC
import unittest

from fastapi.testclient import TestClient

from market_briefing.dashboard_app import create_dashboard_app
from market_briefing.dashboard_models import DashboardRun, DashboardStatus
from market_briefing.dashboard_repository import DashboardSnapshot


class FakeReader:
    def __init__(self, run: DashboardRun) -> None:
        self.run = run

    def load_date(self, date_kst: date) -> DashboardSnapshot:
        runs = (self.run,) if date_kst == self.run.date_kst else ()
        return DashboardSnapshot(date_kst=date_kst, runs=runs, issues=())


def _run() -> DashboardRun:
    return DashboardRun(
        namespace="closing-history-run",
        briefing_type="closing_briefing",
        date_kst=date(2026, 7, 21),
        as_of_kst="2026-07-21 16:10",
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
        updated_at=datetime(2026, 7, 21, 8, 0, tzinfo=UTC),
    )


class DashboardHistoryRouteTests(unittest.TestCase):
    def test_history_page_renders_safe_recent_runs(self) -> None:
        client = TestClient(create_dashboard_app(FakeReader(_run())))

        response = client.get(
            "/history?briefing_type=closing_briefing&end_date=2026-07-21"
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("브리핑 이력", response.text)
        self.assertIn("장마감", response.text)
        self.assertIn("closing-history-run", response.text)
        self.assertIn('href="/history" aria-current="page"', response.text)
        self.assertEqual(response.text.count('class="pipeline-stage"'), 4)
        self.assertIn('data-stage="pipeline"', response.text)
        self.assertIn('data-stage="quality"', response.text)
        self.assertIn('data-stage="telegram"', response.text)
        self.assertIn('data-stage="durable"', response.text)
        self.assertIn('class="row-action">상세 보기</span>', response.text)

    def test_history_page_rejects_unknown_briefing_type(self) -> None:
        client = TestClient(create_dashboard_app(FakeReader(_run())))

        response = client.get(
            "/history?briefing_type=unknown&end_date=2026-07-21"
        )

        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
