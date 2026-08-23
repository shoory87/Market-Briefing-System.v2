from __future__ import annotations

import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from market_briefing.phase15az_fix_pack_deployment import (
    Phase15AZDeploymentRequest,
    generate_phase15az_fix_pack_deployment_plan,
)


class Phase15AZPrecheckRuntimeTests(unittest.TestCase):
    def test_precheck_ignores_secret_value_from_entries(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            request = Phase15AZDeploymentRequest(
                date_kst="2026-07-16",
                output_dir=root / "outputs",
                project_id="marketsignalnote-v2",
                region="asia-northeast3",
                repository="market-briefing",
                image_name="market-briefing-system-v2",
                current_image_tag="phase15aw-mixed-market-scope-20260715-r1",
                target_image_tag="phase15az-final-source-guard-20260716-r1",
            )
            generate_phase15az_fix_pack_deployment_plan(request)
            fake_bin = root / "fake-bin"
            fake_bin.mkdir()
            _write_fake_gcloud(fake_bin, request.current_image)
            env = os.environ.copy()
            env["PATH"] = f"{fake_bin}{os.pathsep}{env['PATH']}"
            script = (
                request.output_dir
                / request.date_kst
                / "gcloud_15az_precheck.dry_run.ps1"
            )

            # When
            result = subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(script),
                ],
                check=False,
                capture_output=True,
                env=env,
                text=True,
                timeout=30,
            )

            # Then
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Phase 15AZ runtime guard PASS: 9/9", result.stdout)


def _write_fake_gcloud(fake_bin: Path, current_image: str) -> None:
    python_path = fake_bin / "fake_gcloud.py"
    python_path.write_text(
        "\n".join(
            [
                "import json",
                "import sys",
                f"CURRENT_IMAGE = {current_image!r}",
                "job_name = sys.argv[4]",
                "llm_mode = 'sample' if 'closing-briefing' in job_name else 'live'",
                "container = {",
                "    'image': CURRENT_IMAGE,",
                "    'args': ['scheduled-briefing-job', '--due-only'],",
                "    'env': [",
                "        {'name': 'TELEGRAM_MODE', 'value': 'dry_run'},",
                "        {'name': 'LLM_RUN_CALL_BUDGET', 'value': '2'},",
                "        {'name': 'LLM_MAX_RETRIES', 'value': '0'},",
                "        {'name': 'COLLECTOR_MODE', 'value': 'live'},",
                "        {'name': 'LLM_MODE', 'value': llm_mode},",
                "        {'name': 'TELEGRAM_BOT_TOKEN', 'valueFrom': {'secretKeyRef': {'secret': 'redacted'}}},",
                "    ],",
                "}",
                "payload = {'spec': {'template': {'spec': {'template': {'spec': {'containers': [container]}}}}}}",
                "print(json.dumps(payload))",
            ]
        ),
        encoding="utf-8",
    )
    if os.name == "nt":
        (fake_bin / "gcloud.cmd").write_text(
            f'@"{sys.executable}" "{python_path}" %*\r\n',
            encoding="ascii",
        )
        return
    launcher = fake_bin / "gcloud"
    launcher.write_text(
        (
            "#!/bin/sh\n"
            f"exec {shlex.quote(sys.executable)} "
            f"{shlex.quote(str(python_path))} \"$@\"\n"
        ),
        encoding="utf-8",
    )
    launcher.chmod(0o755)


if __name__ == "__main__":
    unittest.main()
