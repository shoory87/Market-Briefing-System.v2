from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from market_briefing.subscriber_deployment_plan import build_subscriber_deployment_plan
from market_briefing.subscriber_deployment_scripts import render_readonly_probe


class SubscriberReadonlyProbeTests(unittest.TestCase):
    def test_missing_resource_stderr_is_reported_without_stopping_probe(self) -> None:
        powershell = shutil.which("powershell.exe")
        if powershell is None:
            self.skipTest("powershell.exe is required for the operator-script behavior test")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fake_gcloud = root / "gcloud.cmd"
            fake_gcloud.write_text(
                "@echo off\r\n"
                "if \"%~1\"==\"run\" if \"%~2\"==\"services\" if \"%~3\"==\"describe\" (\r\n"
                "  1>&2 echo missing-resource\r\n"
                "  exit /b 1\r\n"
                ")\r\n"
                "echo {}\r\n"
                "exit /b 0\r\n",
                encoding="ascii",
                newline="",
            )
            probe_file = root / "probe.ps1"
            probe_file.write_text(render_readonly_probe(build_subscriber_deployment_plan()), encoding="utf-8")
            environment = os.environ.copy()
            environment["PATH"] = f"{root}{os.pathsep}{environment.get('PATH', '')}"
            result = subprocess.run(
                [powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(probe_file), "-Project", "test-project", "-Region", "test-region", "-ConfirmReadOnly"],
                capture_output=True,
                text=True,
                check=False,
                env=environment,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(len(payload), 6)
            self.assertEqual([item["exit_code"] for item in payload[:2]], [0, 1])
            self.assertTrue(all("observed_count" in item for item in payload))


if __name__ == "__main__":
    unittest.main()
