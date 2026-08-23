from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from market_briefing.market_calendar import load_market_calendar
from market_briefing.phase15ba_scheduled_closing import (
    Phase15BAScheduledClosingError,
    Phase15BAScheduledClosingRequest,
    generate_phase15ba_scheduled_closing_plan,
)


class Phase15BABudgetContractTests(unittest.TestCase):
    def test_rejects_budget_that_cannot_complete_one_repair_path(self) -> None:
        # Given
        root = Path(__file__).resolve().parents[1]
        calendar = load_market_calendar(
            root / "configs" / "market_calendar.example.json"
        )
        with TemporaryDirectory() as temp_dir:
            request = Phase15BAScheduledClosingRequest(
                date_kst="2026-07-23",
                output_dir=Path(temp_dir),
                project_id="marketsignalnote-v2",
                region="asia-northeast3",
                durable_output_bucket="marketsignalnote-v2-briefing-artifacts",
                expected_image=(
                    "asia-northeast3-docker.pkg.dev/marketsignalnote-v2/"
                    "market-briefing/market-briefing-system-v2:"
                    "phase15bb-closing-safe-baseline-20260722-r1"
                ),
                live_budget=9,
            )

            # When / Then
            with self.assertRaises(Phase15BAScheduledClosingError):
                generate_phase15ba_scheduled_closing_plan(request, calendar)


if __name__ == "__main__":
    unittest.main()
