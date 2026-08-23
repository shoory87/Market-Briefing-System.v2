from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import patch
import unittest

from market_briefing.final_regression_models import RegressionCheck
from market_briefing.final_regression_runner import SubprocessRegressionRunner


class FinalRegressionRunnerTests(unittest.TestCase):
    def test_unittest_does_not_inherit_collector_scope_control(self) -> None:
        runner = SubprocessRegressionRunner()

        with patch.dict(
            os.environ,
            {"FINAL_REGRESSION_COLLECTOR_SCOPE": "secret_free_contract"},
        ), patch(
            "market_briefing.final_regression_runner.subprocess.run"
        ) as run:
            run.return_value.returncode = 0
            run.return_value.stdout = ""
            run.return_value.stderr = ""

            runner.run(RegressionCheck.UNITTEST, project_root=Path("."))

        child_env = run.call_args.kwargs["env"]
        self.assertNotIn("FINAL_REGRESSION_COLLECTOR_SCOPE", child_env)


if __name__ == "__main__":
    unittest.main()
