from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .errors import MarketBriefingError
from .jsonio import load_json_file


REQUIRED_FIXTURE_KEYS = (
    "fixture_id",
    "as_of_kst",
    "briefing_type",
    "timezone",
    "delivery_schedule",
    "raw_data",
    "analysis_input",
    "expected_evidence_pack",
)

SUPPORTED_BRIEFING_TYPES = {
    "morning_briefing",
    "morning_intraday_briefing",
    "afternoon_briefing",
    "afternoon_intraday_briefing",
    "closing_briefing",
    "weekend_news_briefing",
    "weekly_strategy_report",
    "monthly_strategy_report",
    "after_hours_briefing",
}


class FixtureError(MarketBriefingError):
    """Raised when fixture loading fails."""


@dataclass(frozen=True)
class FixtureInput:
    path: Path
    data: dict[str, Any]

    @property
    def fixture_id(self) -> str:
        return str(self.data["fixture_id"])

    @property
    def briefing_type(self) -> str:
        return str(self.data["briefing_type"])

    @property
    def as_of_kst(self) -> str:
        return str(self.data["as_of_kst"])

    @property
    def timezone(self) -> str:
        return str(self.data["timezone"])

    @property
    def delivery_schedule(self) -> dict[str, Any]:
        schedule = self.data["delivery_schedule"]
        if not isinstance(schedule, dict):
            raise FixtureError("delivery_schedule must be an object")
        return schedule


def validate_fixture_shape(data: dict[str, Any], path: Path) -> None:
    missing = [key for key in REQUIRED_FIXTURE_KEYS if key not in data]
    if missing:
        raise FixtureError(f"{path} is missing required keys: {', '.join(missing)}")

    if data["briefing_type"] not in SUPPORTED_BRIEFING_TYPES:
        raise FixtureError(
            "fixture briefing_type must be one of: "
            + ", ".join(sorted(SUPPORTED_BRIEFING_TYPES))
        )

    schedule = data["delivery_schedule"]
    if not isinstance(schedule, dict):
        raise FixtureError("delivery_schedule must be an object")

    if schedule.get("cutoff_rule") != "send_at_kst - 10m":
        raise FixtureError("delivery_schedule.cutoff_rule must be send_at_kst - 10m")

    for object_key in ("raw_data", "analysis_input", "expected_evidence_pack"):
        if not isinstance(data[object_key], dict):
            raise FixtureError(f"{object_key} must be an object")


def load_fixture(path: Path) -> FixtureInput:
    data = load_json_file(path)
    validate_fixture_shape(data, path)
    return FixtureInput(path=path, data=data)
