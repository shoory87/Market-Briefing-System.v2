from __future__ import annotations

from datetime import date
import unittest

from fastapi.testclient import TestClient

from market_briefing.dashboard_app import create_dashboard_app
from market_briefing.dashboard_content import (
    DashboardBriefingContent,
    DashboardRepairState,
)
from market_briefing.dashboard_models import DashboardRun, DashboardStatus
from market_briefing.dashboard_repository import DashboardSnapshot


class FakeReader:
    def __init__(self, run: DashboardRun) -> None:
        self.run = run

    def load_date(self, date_kst: date) -> DashboardSnapshot:
        return DashboardSnapshot(date_kst=date_kst, runs=(self.run,), issues=())


class FakeContentReader:
    def load(self, run: DashboardRun) -> DashboardBriefingContent:
        del run
        return DashboardBriefingContent(
            generated_one_line="최초 생성된 수급 판단입니다.",
            generated_core_judgment="최초 생성된 핵심 판단입니다.",
            repaired_one_line="보정된 수급 판단입니다.",
            repaired_core_judgment="보정된 핵심 판단입니다.",
            repair_state=DashboardRepairState.APPLIED,
            final_title="장마감 브리핑",
            final_parts=("최종 발송 후보 문장입니다.",),
            facts_locked=True,
        )


def _run() -> DashboardRun:
    return DashboardRun(
        namespace="content-run",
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
        updated_at=None,
    )


class DashboardContentRouteTests(unittest.TestCase):
    def test_run_detail_renders_safe_judgment_and_final_parts(self) -> None:
        run = _run()
        client = TestClient(
            create_dashboard_app(FakeReader(run), None, FakeContentReader())
        )

        response = client.get(
            "/runs/2026-07-21/closing_briefing/content-run"
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("생성문", response.text)
        self.assertIn("최초 생성된 핵심 판단입니다.", response.text)
        self.assertIn("보정문", response.text)
        self.assertIn("보정된 핵심 판단입니다.", response.text)
        self.assertIn("최종 발송문", response.text)
        self.assertIn("최종 발송 후보 문장입니다.", response.text)
        self.assertIn("사실 고정", response.text)


if __name__ == "__main__":
    unittest.main()
