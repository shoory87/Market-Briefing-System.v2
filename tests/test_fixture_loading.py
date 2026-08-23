from pathlib import Path
from unittest.mock import patch
import unittest

from market_briefing.fixture import load_fixture
from market_briefing.routing import load_model_routing
from market_briefing.config import RuntimeConfig


class FixtureLoadingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]

    def test_loads_morning_intraday_fixture(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "intraday_sample_input.json")

        self.assertEqual(fixture.fixture_id, "intraday_sample_input_v1")
        self.assertEqual(fixture.briefing_type, "morning_intraday_briefing")
        self.assertEqual(fixture.delivery_schedule["cutoff_rule"], "send_at_kst - 10m")

    def test_loads_morning_fixture(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "morning_sample_input.json")

        self.assertEqual(fixture.fixture_id, "morning_sample_input_v1")
        self.assertEqual(fixture.briefing_type, "morning_briefing")
        self.assertEqual(fixture.delivery_schedule["send_at_kst"], "2026-06-04 08:00")
        self.assertEqual(fixture.delivery_schedule["data_cutoff_kst"], "2026-06-04 07:50")

    def test_loads_afternoon_fixture(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "afternoon_sample_input.json")

        self.assertEqual(fixture.fixture_id, "afternoon_sample_input_v1")
        self.assertEqual(fixture.briefing_type, "afternoon_briefing")
        self.assertEqual(fixture.delivery_schedule["send_at_kst"], "2026-06-03 12:30")
        self.assertEqual(fixture.delivery_schedule["data_cutoff_kst"], "2026-06-03 12:20")

    def test_loads_afternoon_intraday_fixture(self) -> None:
        fixture = load_fixture(
            self.root / "fixtures" / "afternoon_intraday_sample_input.json"
        )

        self.assertEqual(fixture.fixture_id, "afternoon_intraday_sample_input_v1")
        self.assertEqual(fixture.briefing_type, "afternoon_intraday_briefing")
        self.assertEqual(fixture.delivery_schedule["send_at_kst"], "2026-06-03 14:20")
        self.assertEqual(fixture.delivery_schedule["data_cutoff_kst"], "2026-06-03 14:10")

    def test_loads_closing_fixture(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "closing_sample_input.json")

        self.assertEqual(fixture.fixture_id, "closing_sample_input_v1")
        self.assertEqual(fixture.briefing_type, "closing_briefing")
        self.assertEqual(fixture.delivery_schedule["send_at_kst"], "2026-06-04 16:20")
        self.assertEqual(fixture.delivery_schedule["data_cutoff_kst"], "2026-06-04 16:10")

    def test_loads_weekend_news_fixture(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "weekend_news_sample_input.json")

        self.assertEqual(fixture.fixture_id, "weekend_news_sample_input_v1")
        self.assertEqual(fixture.briefing_type, "weekend_news_briefing")
        self.assertEqual(fixture.delivery_schedule["send_at_kst"], "2026-06-07 07:40")
        self.assertEqual(fixture.delivery_schedule["data_cutoff_kst"], "2026-06-07 07:30")

    def test_loads_weekly_strategy_fixture(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "weekly_strategy_sample_input.json")

        self.assertEqual(fixture.fixture_id, "weekly_strategy_sample_input_v1")
        self.assertEqual(fixture.briefing_type, "weekly_strategy_report")
        self.assertEqual(fixture.delivery_schedule["send_at_kst"], "2026-06-07 20:00")
        self.assertEqual(fixture.delivery_schedule["data_cutoff_kst"], "2026-06-07 19:50")

    def test_loads_monthly_strategy_fixture(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "monthly_strategy_sample_input.json")

        self.assertEqual(fixture.fixture_id, "monthly_strategy_sample_input_v1")
        self.assertEqual(fixture.briefing_type, "monthly_strategy_report")
        self.assertEqual(fixture.delivery_schedule["send_at_kst"], "2026-06-30 20:00")
        self.assertEqual(fixture.delivery_schedule["data_cutoff_kst"], "2026-06-30 19:50")

    def test_loads_after_hours_fixture(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "after_hours_sample_input.json")

        self.assertEqual(fixture.fixture_id, "after_hours_sample_input_v1")
        self.assertEqual(fixture.briefing_type, "after_hours_briefing")
        self.assertEqual(fixture.delivery_schedule["send_at_kst"], "2026-06-03 20:30")
        self.assertEqual(fixture.delivery_schedule["data_cutoff_kst"], "2026-06-03 20:20")
        self.assertEqual(fixture.delivery_schedule["schedule_type"], "non_regular")

    def test_model_routing_resolves_fixture_route(self) -> None:
        with patch.dict("os.environ", {}, clear=True):
            runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.missing")
        routing = load_model_routing(
            self.root / "configs" / "model_routing.example.json"
        )

        resolved = routing.resolve_route("morning_intraday_briefing", runtime)

        self.assertEqual(resolved["primary"]["provider"], "gemini")
        self.assertEqual(resolved["primary"]["model_env"], "MODEL_GEMINI_FLASH")
        self.assertEqual(resolved["primary"]["model_id"], "gemini-3.5-flash")
        self.assertEqual(resolved["fallback"]["provider"], "gemini")
        self.assertEqual(resolved["fallback"]["model_env"], "MODEL_GEMINI_LITE")
        self.assertEqual(resolved["fallback"]["model_id"], "gemini-3.1-flash-lite")

    def test_model_routing_resolves_afternoon_route(self) -> None:
        with patch.dict("os.environ", {}, clear=True):
            runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.missing")
        routing = load_model_routing(
            self.root / "configs" / "model_routing.example.json"
        )

        resolved = routing.resolve_route("afternoon_briefing", runtime)

        self.assertEqual(resolved["primary"]["provider"], "gemini")
        self.assertEqual(resolved["primary"]["model_env"], "MODEL_GEMINI_FLASH")
        self.assertEqual(resolved["primary"]["model_id"], "gemini-3.5-flash")
        self.assertEqual(resolved["fallback"]["provider"], "gemini")
        self.assertEqual(resolved["fallback"]["model_env"], "MODEL_GEMINI_LITE")
        self.assertEqual(resolved["fallback"]["model_id"], "gemini-3.1-flash-lite")


if __name__ == "__main__":
    unittest.main()
