from __future__ import annotations

from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from market_briefing.phase15ba_windows import (
    Phase15BAWindowsContext,
    build_phase15ba_windows_scripts,
)


class Phase15BAWindowsStatusTests(unittest.TestCase):
    def test_reports_unregistered_tasks_without_error(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            scripts = build_phase15ba_windows_scripts(
                Phase15BAWindowsContext(
                    date_kst="2026-07-23",
                    report_dir=root / "phase15ba",
                    project_root=root,
                )
            )
            status_script = root / "status.ps1"
            status_script.write_text(scripts.status, encoding="utf-8")
            escaped = str(status_script).replace("'", "''")
            command = (
                "function Get-ScheduledTask { param($TaskPath,$TaskName,$ErrorAction) "
                "return $null }; "
                "function Get-ScheduledTaskInfo { throw 'must not be called' }; "
                f"& '{escaped}'"
            )

            # When
            result = subprocess.run(
                ["powershell", "-NoProfile", "-Command", command],
                capture_output=True,
                text=True,
                check=False,
            )

            # Then
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.count("NOT_REGISTERED"), 4)


if __name__ == "__main__":
    unittest.main()
