from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from .errors import MarketBriefingError
from .jsonio import load_json_file, write_json_file
from .market_calendar import MarketCalendar, SCHEDULE_LABELS, parse_date
from .time_utils import now_kst


AUTOMATION_PLAN_SCHEMA_VERSION = "automation_plan.v1"
AUTOMATION_STAGE = "phase4_local_dry_run"
PROMOTED_INPUT_FILENAME = "briefing_input.json"
SCHEDULE_TYPES = {"regular_fixed", "non_regular_conditional"}
DELIVERY_MODES = {"fixed_send", "conditional_send"}
REQUIRED_JOB_KEYS = {
    "briefing_type",
    "label",
    "schedule_type",
    "delivery_mode",
    "schedule_label",
    "send_time_kst",
    "cutoff_time_kst",
    "fixture_path",
    "enabled",
}


class AutomationScheduleError(MarketBriefingError):
    """Raised when automation schedule configuration is invalid."""


@dataclass(frozen=True)
class AutomationSchedule:
    data: dict[str, Any]

    @property
    def schema_version(self) -> str:
        return str(self.data["schema_version"])

    @property
    def timezone(self) -> str:
        return str(self.data["timezone"])

    @property
    def jobs(self) -> list[dict[str, Any]]:
        return [job for job in self.data["jobs"] if isinstance(job, dict)]

    def jobs_for_briefing(self, briefing_type: str | None = None) -> list[dict[str, Any]]:
        if briefing_type is None:
            return self.jobs
        jobs = [job for job in self.jobs if job["briefing_type"] == briefing_type]
        if not jobs:
            raise AutomationScheduleError(f"No automation job for briefing_type={briefing_type}")
        return jobs


@dataclass(frozen=True)
class AutomationPlanResult:
    plan_path: Path
    plan: dict[str, Any]


def load_automation_schedule(path: Path) -> AutomationSchedule:
    data = load_json_file(path)
    validate_automation_schedule(data, path)
    return AutomationSchedule(data)


def validate_automation_schedule(data: dict[str, Any], path: Path) -> None:
    for key in ("schema_version", "timezone", "automation_stage", "jobs"):
        if key not in data:
            raise AutomationScheduleError(f"{path} is missing required key: {key}")
    if data["schema_version"] != "automation_schedule.v1":
        raise AutomationScheduleError("automation schedule schema_version must be automation_schedule.v1")
    if data["automation_stage"] != AUTOMATION_STAGE:
        raise AutomationScheduleError(f"automation_stage must be {AUTOMATION_STAGE}")
    if not isinstance(data["jobs"], list) or not data["jobs"]:
        raise AutomationScheduleError("automation schedule jobs must be a non-empty array")

    briefing_types: set[str] = set()
    for index, job in enumerate(data["jobs"]):
        if not isinstance(job, dict):
            raise AutomationScheduleError(f"jobs[{index}] must be an object")
        missing = sorted(REQUIRED_JOB_KEYS - set(job))
        if missing:
            raise AutomationScheduleError(f"jobs[{index}] missing keys: {', '.join(missing)}")
        briefing_type = str(job["briefing_type"])
        if briefing_type in briefing_types:
            raise AutomationScheduleError(f"duplicate automation job: {briefing_type}")
        briefing_types.add(briefing_type)
        if job["schedule_type"] not in SCHEDULE_TYPES:
            raise AutomationScheduleError(f"{briefing_type}.schedule_type is invalid")
        if job["delivery_mode"] not in DELIVERY_MODES:
            raise AutomationScheduleError(f"{briefing_type}.delivery_mode is invalid")
        if job["schedule_label"] not in SCHEDULE_LABELS:
            raise AutomationScheduleError(f"{briefing_type}.schedule_label is invalid")
        if not isinstance(job["enabled"], bool):
            raise AutomationScheduleError(f"{briefing_type}.enabled must be boolean")
        _validate_hhmm(str(job["send_time_kst"]), f"{briefing_type}.send_time_kst")
        _validate_hhmm(str(job["cutoff_time_kst"]), f"{briefing_type}.cutoff_time_kst")


def default_date_kst(timezone: str = "Asia/Seoul") -> str:
    return now_kst(timezone).strftime("%Y-%m-%d")


def build_automation_plan(
    *,
    schedule: AutomationSchedule,
    date_kst: str,
    output_dir: Path,
    briefing_type: str | None = None,
    market_calendar: MarketCalendar | None = None,
    due_only: bool = False,
    llm_mode: str = "sample",
    collector_mode: str = "planned",
    schedule_path: str | None = None,
) -> dict[str, Any]:
    if llm_mode not in {"sample", "live"}:
        raise AutomationScheduleError("llm_mode must be sample or live")
    if collector_mode not in {"planned", "live"}:
        raise AutomationScheduleError("collector_mode must be planned or live")
    jobs = []
    for job in schedule.jobs_for_briefing(briefing_type):
        job_plan = _build_job_plan(
            job=job,
            date_kst=date_kst,
            output_dir=output_dir,
            cloud_run_config=schedule.data.get("cloud_run", {}),
            market_calendar=market_calendar,
            llm_mode=llm_mode,
            collector_mode=collector_mode,
            schedule_path=schedule_path,
        )
        if due_only and job_plan["status"] == "skipped_not_due":
            continue
        jobs.append(job_plan)

    return {
        "schema_version": AUTOMATION_PLAN_SCHEMA_VERSION,
        "automation_stage": AUTOMATION_STAGE,
        "date_kst": date_kst,
        "timezone": schedule.timezone,
        "llm_mode": llm_mode,
        "collector_mode": collector_mode,
        "schedule_path": schedule_path,
        "job_count": len(jobs),
        "due_job_count": sum(1 for job in jobs if job["status"] == "planned"),
        "status_summary": _status_summary(jobs),
        "jobs": jobs,
        "scheduler": schedule.data.get("scheduler", {}),
    }


def write_automation_plan(
    *,
    schedule: AutomationSchedule,
    date_kst: str,
    output_dir: Path,
    briefing_type: str | None = None,
    market_calendar: MarketCalendar | None = None,
    due_only: bool = False,
    llm_mode: str = "sample",
    collector_mode: str = "planned",
    schedule_path: str | None = None,
) -> AutomationPlanResult:
    plan = build_automation_plan(
        schedule=schedule,
        date_kst=date_kst,
        output_dir=output_dir,
        briefing_type=briefing_type,
        market_calendar=market_calendar,
        due_only=due_only,
        llm_mode=llm_mode,
        collector_mode=collector_mode,
        schedule_path=schedule_path,
    )
    plan_path = output_dir / date_kst / "automation" / "automation_plan.json"
    write_json_file(plan_path, plan)
    return AutomationPlanResult(plan_path=plan_path, plan=plan)


def _build_job_plan(
    *,
    job: dict[str, Any],
    date_kst: str,
    output_dir: Path,
    cloud_run_config: dict[str, Any],
    market_calendar: MarketCalendar | None,
    llm_mode: str,
    collector_mode: str,
    schedule_path: str | None,
) -> dict[str, Any]:
    briefing_type = str(job["briefing_type"])
    cutoff_as_of = f"{date_kst} {job['cutoff_time_kst']}"
    output_arg = str(output_dir)
    job_name_prefix = str(cloud_run_config.get("job_name_prefix", "market-briefing"))
    cloud_run_job_name = f"{job_name_prefix}-{briefing_type.replace('_', '-')}"
    promoted_input_path = output_dir / date_kst / briefing_type / PROMOTED_INPUT_FILENAME
    schedule_due = _schedule_due(job, date_kst, market_calendar)
    if not job["enabled"]:
        status = "disabled"
    elif not schedule_due:
        status = "skipped_not_due"
    else:
        status = "planned"
    commands = [
        (
            "python -m market_briefing collect-sources "
            f"--briefing-type {briefing_type} "
            f"--as-of-kst \"{cutoff_as_of}\" "
            f"--collector-mode {collector_mode} "
            f"{_schedule_arg(schedule_path)}"
            f"--output-dir \"{output_arg}\""
        ),
        (
            "python -m market_briefing run "
            f"--input \"{promoted_input_path}\" "
            f"--llm-mode {llm_mode} "
            f"--output-dir \"{output_arg}\""
        ),
    ]
    return {
        "job_id": f"{date_kst}-{briefing_type}",
        "briefing_type": briefing_type,
        "label": job["label"],
        "schedule_type": job["schedule_type"],
        "delivery_mode": job["delivery_mode"],
        "schedule_label": job["schedule_label"],
        "send_time_kst": job["send_time_kst"],
        "cutoff_time_kst": job["cutoff_time_kst"],
        "as_of_kst": cutoff_as_of,
        "schedule_due": schedule_due,
        "fixture_path": job["fixture_path"],
        "briefing_input_path": str(promoted_input_path),
        "enabled": job["enabled"],
        "status": status,
        "execution_policy": {
            "llm_mode": llm_mode,
            "collector_mode": collector_mode,
            "telegram_delivery": "preview_only",
            "cloud_run_scheduler": "future_handoff_only",
        },
        "commands": commands,
        "cloud_run_job_name": cloud_run_job_name,
        "scheduler_handoff": {
            "timezone": "Asia/Seoul",
            "execution_mode": "future_handoff_only",
            "target": "Cloud Run Job",
        },
    }


def _status_summary(jobs: list[dict[str, Any]]) -> dict[str, int]:
    summary = {"planned": 0, "skipped_not_due": 0, "disabled": 0}
    for job in jobs:
        status = str(job["status"])
        summary[status] = summary.get(status, 0) + 1
    return summary


def _schedule_arg(schedule_path: str | None) -> str:
    if not schedule_path:
        return ""
    return f"--schedule \"{schedule_path}\" "


def _schedule_due(
    job: dict[str, Any],
    date_kst: str,
    market_calendar: MarketCalendar | None,
) -> bool:
    if market_calendar is None:
        return True
    return market_calendar.schedule_due(str(job["schedule_label"]), parse_date(date_kst))


def _validate_hhmm(value: str, label: str) -> None:
    try:
        datetime.strptime(value, "%H:%M")
    except ValueError as exc:
        raise AutomationScheduleError(f"{label} must use HH:MM format") from exc
