from __future__ import annotations

from datetime import UTC, date, datetime
import unittest

from market_briefing.dashboard_live_eligibility import (
    DashboardLiveEligibilityGate,
)
from market_briefing.dashboard_models import (
    DashboardRun,
    DashboardStatus,
)
from market_briefing.dashboard_operation_executor import (
    DashboardOperationExecutionError,
)
from market_briefing.dashboard_operation_models import (
    DashboardOperationKind,
    DashboardOperationRequest,
)
from market_briefing.dashboard_operations import build_operation_plan
from market_briefing.dashboard_repository import DashboardSnapshot


TARGET_DATE = date(2026, 7, 27)
AFTER_CUTOFF = datetime(2026, 7, 27, 7, 11, tzinfo=UTC)
BEFORE_CUTOFF = datetime(2026, 7, 27, 7, 9, tzinfo=UTC)


def _run(
    *,
    issue_codes: tuple[str, ...] = (),
    durable_status: str = "completed",
    quality_score: int = 94,
) -> DashboardRun:
    return DashboardRun(
        namespace="closing_briefing/execution-1",
        briefing_type="closing_briefing",
        date_kst=TARGET_DATE,
        as_of_kst="2026-07-27 16:10",
        status=DashboardStatus.NORMAL,
        pipeline_status="completed",
        quality_score=quality_score,
        professional_score=98,
        analyst_score=94,
        delivery_decision="send",
        telegram_dispatch_status="ready_to_send",
        telegram_api_call_performed=False,
        live_send_confirmed=False,
        durable_status=durable_status,
        issue_codes=issue_codes,
        updated_at=datetime(2026, 7, 27, 7, 10, tzinfo=UTC),
    )


class _Repository:
    def __init__(self, runs: tuple[DashboardRun, ...]) -> None:
        self.runs = runs

    def load_date(self, date_kst: date) -> DashboardSnapshot:
        return DashboardSnapshot(date_kst=date_kst, runs=self.runs, issues=())


class _Calendar:
    def __init__(self, business_day: bool = True) -> None:
        self.business_day = business_day

    def is_business_day(self, value: date) -> bool:
        del value
        return self.business_day


def _plan():
    return build_operation_plan(
        DashboardOperationRequest(
            kind=DashboardOperationKind.RUN_LIVE_DUE,
            briefing_type="closing_briefing",
        )
    )


class DashboardLiveEligibilityTests(unittest.TestCase):
    def test_accepts_current_normal_run_after_cutoff(self) -> None:
        gate = DashboardLiveEligibilityGate(
            repository=_Repository((_run(),)),
            market_calendar=_Calendar(),
        )

        gate.ensure_eligible(_plan(), now=AFTER_CUTOFF)

    def test_rejects_before_cutoff(self) -> None:
        gate = DashboardLiveEligibilityGate(
            repository=_Repository((_run(),)),
            market_calendar=_Calendar(),
        )

        with self.assertRaises(DashboardOperationExecutionError) as raised:
            gate.ensure_eligible(_plan(), now=BEFORE_CUTOFF)

        self.assertEqual(str(raised.exception), "live_before_cutoff")

    def test_rejects_source_or_quality_issue(self) -> None:
        gate = DashboardLiveEligibilityGate(
            repository=_Repository(
                (_run(issue_codes=("source_required_gap",)),)
            ),
            market_calendar=_Calendar(),
        )

        with self.assertRaises(DashboardOperationExecutionError) as raised:
            gate.ensure_eligible(_plan(), now=AFTER_CUTOFF)

        self.assertEqual(str(raised.exception), "live_evidence_not_ready")

    def test_rejects_missing_durable_completion(self) -> None:
        gate = DashboardLiveEligibilityGate(
            repository=_Repository((_run(durable_status="failed"),)),
            market_calendar=_Calendar(),
        )

        with self.assertRaises(DashboardOperationExecutionError) as raised:
            gate.ensure_eligible(_plan(), now=AFTER_CUTOFF)

        self.assertEqual(str(raised.exception), "live_evidence_not_ready")

    def test_rejects_market_holiday(self) -> None:
        gate = DashboardLiveEligibilityGate(
            repository=_Repository((_run(),)),
            market_calendar=_Calendar(business_day=False),
        )

        with self.assertRaises(DashboardOperationExecutionError) as raised:
            gate.ensure_eligible(_plan(), now=AFTER_CUTOFF)

        self.assertEqual(str(raised.exception), "live_not_business_day")


if __name__ == "__main__":
    unittest.main()
