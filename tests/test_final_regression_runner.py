from __future__ import annotations

import os
import re
import subprocess
import sys
import unittest
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import ClassVar, Literal
from unittest.mock import patch

from pydantic import BaseModel, ConfigDict

from market_briefing.final_regression_models import RegressionCheck
from market_briefing.final_regression_runner import (
    FINAL_REGRESSION_TIMEOUT_SECONDS,
    SubprocessRegressionRunner,
)


class _BootstrapRecord(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["telegram_recovery_bootstrap.v1"]
    bootstrap_order: Literal[
        "sentinel_before_fixtures",
        "aliases_before_sentinel",
    ]
    accepted: bool


def _run_bootstrap(
    *, negative_control: bool
) -> tuple[subprocess.CompletedProcess[str], _BootstrapRecord]:
    args = [sys.executable, "-m", "tests.telegram_partial_recovery_e2e_bootstrap"]
    if negative_control:
        args.append("--negative-control")
    completed = subprocess.run(
        args,
        capture_output=True,
        check=False,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )
    marker = "TELEGRAM_RECOVERY_BOOTSTRAP "
    payload = next(
        line.removeprefix(marker)
        for line in completed.stdout.splitlines()
        if line.startswith(marker)
    )
    return completed, _BootstrapRecord.model_validate_json(payload)


class FinalRegressionRunnerTests(unittest.TestCase):
    def test_named_telegram_partial_recovery_gate_is_part_of_closeout(self) -> None:
        self.assertIn(
            "telegram_partial_recovery",
            tuple(check.value for check in RegressionCheck),
        )

    def test_named_gate_runs_only_the_canonical_recovery_module(self) -> None:
        runner = SubprocessRegressionRunner()
        observed: list[Sequence[str]] = []

        def complete(
            args: Sequence[str],
            *,
            cwd: Path,
            env: Mapping[str, str],
            capture_output: bool,
            check: bool,
            text: bool,
            encoding: str,
            errors: str,
            timeout: int,
        ) -> subprocess.CompletedProcess[str]:
            del cwd, env, capture_output, check, text, encoding, errors, timeout
            observed.append(args)
            return subprocess.CompletedProcess(args, 0, "", "")

        with patch(
            "market_briefing.final_regression_runner.subprocess.run",
            new=complete,
        ):
            _ = runner.run(
                RegressionCheck.TELEGRAM_PARTIAL_RECOVERY,
                project_root=Path("."),
            )

        self.assertEqual(
            tuple(observed[0][1:]),
            (
                "-m",
                "tests.telegram_partial_recovery_e2e_bootstrap",
            ),
        )

    def test_canonical_bootstrap_precedes_fixtures_and_runs_named_suite(self) -> None:
        # Given / When
        completed, record = _run_bootstrap(negative_control=False)

        # Then
        self.assertEqual(completed.returncode, 0)
        self.assertEqual(record.bootstrap_order, "sentinel_before_fixtures")
        self.assertTrue(record.accepted)
        count = re.search(r"Ran (\d+) tests", completed.stderr)
        self.assertIsNotNone(count)
        assert count is not None
        self.assertGreaterEqual(int(count.group(1)), 140)

    def test_reversed_bootstrap_order_is_refused_without_claiming_armed(self) -> None:
        # Given / When
        completed, record = _run_bootstrap(negative_control=True)

        # Then
        self.assertEqual(completed.returncode, 3)
        self.assertEqual(record.bootstrap_order, "aliases_before_sentinel")
        self.assertFalse(record.accepted)
        self.assertNotIn("armed=true", completed.stdout)

    def test_unittest_does_not_inherit_collector_scope_control(self) -> None:
        runner = SubprocessRegressionRunner()
        observed_environments: list[Mapping[str, str]] = []

        def complete(
            args: Sequence[str],
            *,
            cwd: Path,
            env: Mapping[str, str],
            capture_output: bool,
            check: bool,
            text: bool,
            encoding: str,
            errors: str,
            timeout: int,
        ) -> subprocess.CompletedProcess[str]:
            del cwd, capture_output, check, text, encoding, errors, timeout
            observed_environments.append(env)
            return subprocess.CompletedProcess(args, 0, "", "")

        with (
            patch.dict(
                os.environ,
                {"FINAL_REGRESSION_COLLECTOR_SCOPE": "secret_free_contract"},
            ),
            patch(
                "market_briefing.final_regression_runner.subprocess.run",
                new=complete,
            ),
        ):
            _ = runner.run(RegressionCheck.UNITTEST, project_root=Path("."))

        self.assertEqual(len(observed_environments), 1)
        self.assertNotIn(
            "FINAL_REGRESSION_COLLECTOR_SCOPE",
            observed_environments[0],
        )

    def test_runner_uses_bounded_closeout_timeout_without_waiting(self) -> None:
        runner = SubprocessRegressionRunner()
        observed_timeouts: list[int] = []

        def time_out(
            args: Sequence[str],
            *,
            cwd: Path,
            env: Mapping[str, str],
            capture_output: bool,
            check: bool,
            text: bool,
            encoding: str,
            errors: str,
            timeout: int,
        ) -> subprocess.CompletedProcess[str]:
            del cwd, env, capture_output, check, text, encoding, errors
            observed_timeouts.append(timeout)
            raise subprocess.TimeoutExpired(args, timeout)

        with patch(
            "market_briefing.final_regression_runner.subprocess.run",
            new=time_out,
        ):
            result = runner.run(RegressionCheck.UNITTEST, project_root=Path("."))

        self.assertEqual(FINAL_REGRESSION_TIMEOUT_SECONDS, 1500)
        self.assertEqual(observed_timeouts, [1500])
        self.assertEqual(result.return_code, 124)
        self.assertEqual(result.stderr, "command_timeout")


if __name__ == "__main__":
    _ = unittest.main()
