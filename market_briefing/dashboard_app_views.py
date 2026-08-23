from __future__ import annotations

from collections.abc import Sequence

from .dashboard_models import DashboardRun, DashboardStatus


def latest_runs(runs: Sequence[DashboardRun]) -> tuple[DashboardRun, ...]:
    latest: dict[str, DashboardRun] = {}
    for run in runs:
        if run.briefing_type not in latest:
            latest[run.briefing_type] = run
    return tuple(latest.values())


def status_counts(runs: Sequence[DashboardRun]) -> dict[str, int]:
    return {
        status.value: sum(run.status == status for run in runs)
        for status in DashboardStatus
    }
