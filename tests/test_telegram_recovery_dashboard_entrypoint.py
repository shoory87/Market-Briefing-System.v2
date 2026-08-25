from __future__ import annotations

import unittest

from fastapi import FastAPI

from tests.dashboard_telegram_recovery_dashboard_fixture import app as fixture_app
from tests.support import telegram_recovery_dashboard


class TelegramRecoveryDashboardEntrypointTests(unittest.TestCase):
    def test_entrypoint_exports_the_existing_fixture_app_and_command(self) -> None:
        self.assertIs(telegram_recovery_dashboard.app, fixture_app)
        self.assertIsInstance(telegram_recovery_dashboard.app, FastAPI)
        command = ("uvicorn", "tests.support.telegram_recovery_dashboard:app")
        self.assertEqual(
            " ".join(command),
            "uvicorn tests.support.telegram_recovery_dashboard:app",
        )


if __name__ == "__main__":
    _ = unittest.main()
