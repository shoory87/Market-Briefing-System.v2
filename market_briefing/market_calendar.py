from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from .errors import MarketBriefingError
from .jsonio import load_json_file


SCHEDULE_LABELS = {
    "business_day",
    "day_before_next_business_day",
    "day_before_next_week_first_business_day",
    "day_before_next_month_first_business_day",
}


class MarketCalendarError(MarketBriefingError):
    """Raised when market calendar configuration is invalid."""


@dataclass(frozen=True)
class MarketCalendar:
    data: dict[str, Any]

    @property
    def schema_version(self) -> str:
        return str(self.data["schema_version"])

    @property
    def timezone(self) -> str:
        return str(self.data["timezone"])

    @property
    def weekend_days(self) -> set[int]:
        return {int(day) for day in self.data["weekend_days"]}

    @property
    def holiday_dates(self) -> set[date]:
        holidays = self.data.get("holidays", [])
        return {
            parse_date(str(holiday["date"]))
            for holiday in holidays
            if isinstance(holiday, dict)
        }

    def is_business_day(self, value: date | str) -> bool:
        current = parse_date(value) if isinstance(value, str) else value
        return current.weekday() not in self.weekend_days and current not in self.holiday_dates

    def next_business_day(self, value: date | str) -> date:
        current = parse_date(value) if isinstance(value, str) else value
        cursor = current + timedelta(days=1)
        while not self.is_business_day(cursor):
            cursor += timedelta(days=1)
        return cursor

    def first_business_day_of_next_week(self, value: date | str) -> date:
        current = parse_date(value) if isinstance(value, str) else value
        days_until_next_monday = 7 - current.weekday()
        cursor = current + timedelta(days=days_until_next_monday)
        while not self.is_business_day(cursor):
            cursor += timedelta(days=1)
        return cursor

    def first_business_day_of_next_month(self, value: date | str) -> date:
        current = parse_date(value) if isinstance(value, str) else value
        if current.month == 12:
            cursor = date(current.year + 1, 1, 1)
        else:
            cursor = date(current.year, current.month + 1, 1)
        while not self.is_business_day(cursor):
            cursor += timedelta(days=1)
        return cursor

    def schedule_due(self, schedule_label: str, value: date | str) -> bool:
        current = parse_date(value) if isinstance(value, str) else value
        next_day = current + timedelta(days=1)
        if schedule_label == "business_day":
            return self.is_business_day(current)
        if schedule_label == "day_before_next_business_day":
            return not self.is_business_day(current) and self.next_business_day(current) == next_day
        if schedule_label == "day_before_next_week_first_business_day":
            return self.first_business_day_of_next_week(current) == next_day
        if schedule_label == "day_before_next_month_first_business_day":
            return self.first_business_day_of_next_month(current) == next_day
        raise MarketCalendarError(f"Unknown schedule_label: {schedule_label}")


def load_market_calendar(path: Path) -> MarketCalendar:
    data = load_json_file(path)
    validate_market_calendar(data, path)
    return MarketCalendar(data)


def validate_market_calendar(data: dict[str, Any], path: Path) -> None:
    for key in ("schema_version", "timezone", "market", "weekend_days", "holidays"):
        if key not in data:
            raise MarketCalendarError(f"{path} is missing required key: {key}")
    if data["schema_version"] != "market_calendar.v1":
        raise MarketCalendarError("market calendar schema_version must be market_calendar.v1")
    if not isinstance(data["weekend_days"], list) or not data["weekend_days"]:
        raise MarketCalendarError("market calendar weekend_days must be a non-empty array")
    for day in data["weekend_days"]:
        if not isinstance(day, int) or day < 0 or day > 6:
            raise MarketCalendarError("market calendar weekend_days must use integers 0..6")
    if not isinstance(data["holidays"], list):
        raise MarketCalendarError("market calendar holidays must be an array")
    for index, holiday in enumerate(data["holidays"]):
        if not isinstance(holiday, dict):
            raise MarketCalendarError(f"holidays[{index}] must be an object")
        if "date" not in holiday or "name" not in holiday:
            raise MarketCalendarError(f"holidays[{index}] must include date and name")
        parse_date(str(holiday["date"]))


def parse_date(value: str) -> date:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise MarketCalendarError(f"Invalid date: {value}") from exc
