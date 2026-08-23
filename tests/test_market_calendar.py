import unittest
from pathlib import Path

from market_briefing.market_calendar import load_market_calendar


class MarketCalendarTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]
        self.calendar = load_market_calendar(
            self.root / "configs" / "market_calendar.example.json"
        )

    def test_weekday_is_business_day_and_weekend_is_not(self) -> None:
        self.assertTrue(self.calendar.is_business_day("2026-06-04"))
        self.assertFalse(self.calendar.is_business_day("2026-06-07"))

    def test_confirmed_2026_krx_closures_are_not_business_days(self) -> None:
        self.assertFalse(self.calendar.is_business_day("2026-06-03"))
        self.assertFalse(self.calendar.is_business_day("2026-07-17"))
        self.assertTrue(self.calendar.is_business_day("2026-07-20"))

    def test_day_before_next_business_day(self) -> None:
        self.assertTrue(
            self.calendar.schedule_due("day_before_next_business_day", "2026-06-07")
        )
        self.assertFalse(
            self.calendar.schedule_due("day_before_next_business_day", "2026-06-05")
        )

    def test_next_week_and_next_month_first_business_day_rules(self) -> None:
        self.assertTrue(
            self.calendar.schedule_due(
                "day_before_next_week_first_business_day",
                "2026-06-07",
            )
        )
        self.assertTrue(
            self.calendar.schedule_due(
                "day_before_next_month_first_business_day",
                "2026-06-30",
            )
        )


if __name__ == "__main__":
    unittest.main()
