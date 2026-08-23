from datetime import datetime, timedelta
import unittest

from market_briefing.time_utils import timezone_or_kst


class TimeUtilsTests(unittest.TestCase):
    def test_invalid_timezone_falls_back_to_fixed_kst_offset(self) -> None:
        tzinfo = timezone_or_kst("Invalid/Timezone")

        self.assertEqual(
            datetime(2026, 1, 1, tzinfo=tzinfo).utcoffset(),
            timedelta(hours=9),
        )


if __name__ == "__main__":
    unittest.main()
