from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Final

from .final_regression_models import (
    RegressionCheck,
    RegressionCommandResult,
)

FINAL_REGRESSION_TIMEOUT_SECONDS: Final = 1500

_ARGS: Final = {
    RegressionCheck.UNITTEST: ("-m", "unittest"),
    RegressionCheck.TELEGRAM_PARTIAL_RECOVERY: (
        "-m",
        "tests.telegram_partial_recovery_e2e_bootstrap",
    ),
    RegressionCheck.SAMPLE_VALIDATION: (
        "-m",
        "market_briefing",
        "validate-samples",
    ),
    RegressionCheck.EVAL_REPORT: (
        "-m",
        "market_briefing",
        "eval-report",
    ),
    RegressionCheck.COLLECTOR_READINESS: (
        "-m",
        "market_briefing",
        "collector-secrets",
        "--env-file",
        ".env",
    ),
}


class SubprocessRegressionRunner:
    def run(
        self,
        check: RegressionCheck,
        *,
        project_root: Path,
    ) -> RegressionCommandResult:
        child_env = os.environ.copy()
        if check is RegressionCheck.UNITTEST:
            _ = child_env.pop("FINAL_REGRESSION_COLLECTOR_SCOPE", None)
        try:
            completed = subprocess.run(
                (sys.executable, *_ARGS[check]),
                cwd=project_root,
                env=child_env,
                capture_output=True,
                check=False,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=FINAL_REGRESSION_TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired:
            return RegressionCommandResult(
                return_code=124,
                stdout="",
                stderr="command_timeout",
            )
        except OSError:
            return RegressionCommandResult(
                return_code=127,
                stdout="",
                stderr="process_start_failed",
            )
        return RegressionCommandResult(
            return_code=completed.returncode,
            stdout=completed.stdout,
            stderr=completed.stderr,
        )
