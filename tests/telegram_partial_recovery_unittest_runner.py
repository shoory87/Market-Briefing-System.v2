from __future__ import annotations

import unittest


def run_recovery_suite() -> bool:
    suite = unittest.defaultTestLoader.loadTestsFromNames(
        (
            "tests.test_telegram_partial_recovery_sentinel_lifecycle",
            "tests.test_telegram_partial_recovery_e2e",
        )
    )
    result = unittest.TextTestRunner(verbosity=0).run(suite)
    return result.wasSuccessful()
