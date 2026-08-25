from __future__ import annotations

import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.dashboard_recovery_deployment_test_support import FakeGcloudHarness
from tests.dashboard_recovery_security_test_support import (
    DEPLOY_SCRIPT,
    ROLLBACK_SCRIPT,
    VERIFY_SCRIPT,
    count_calls,
    enable_recovery,
    generate_recovery_plan,
    prepare_recovery,
    recovery_request,
    run_recovery_script,
)


class DashboardTelegramRecoveryDeploymentSecurityTests(unittest.TestCase):
    def test_role_permission_drift_blocks_deployment_mutation(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            root = generate_recovery_plan(recovery_request(Path(temp_dir)))
            harness = FakeGcloudHarness.create(Path(temp_dir) / "fake")
            self.assertEqual(prepare_recovery(root, harness), [0, 0])
            harness.drift_role_permissions(
                "marketBriefing.telegramRecoveryState",
                "storage.objects.delete",
            )
            harness.clear_argv()

            # When
            result = run_recovery_script(root, harness, DEPLOY_SCRIPT)
            argv = harness.argv()

        # Then
        self.assertNotEqual(result, 0)
        self.assertEqual(count_calls(argv, ("run", "services", "update")), 0)

    def test_absent_optional_thread_is_omitted_end_to_end(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            request = replace(
                recovery_request(Path(temp_dir)),
                telegram_thread_id_secret=None,
            )

            # When
            root = generate_recovery_plan(request)
            harness = FakeGcloudHarness.create(Path(temp_dir) / "fake")
            enabled = enable_recovery(root, harness)
            verified = run_recovery_script(root, harness, VERIFY_SCRIPT)
            rolled_back = run_recovery_script(root, harness, ROLLBACK_SCRIPT)
            scripts = "\n".join(
                path.read_text(encoding="utf-8")
                for path in root.glob("*telegram_recovery*.ps1")
            )
            argv = harness.argv()

        # Then
        self.assertEqual(enabled + [verified, rolled_back], [0, 0, 0, 0, 0])
        self.assertNotIn("TELEGRAM_MESSAGE_THREAD_ID", scripts)
        self.assertTrue(
            all(
                "TELEGRAM_MESSAGE_THREAD_ID" not in argument
                for call in argv
                for argument in call
            )
        )
        self.assertEqual(
            count_calls(argv, ("secrets", "add-iam-policy-binding")),
            2,
        )
        self.assertEqual(
            count_calls(argv, ("secrets", "remove-iam-policy-binding")),
            2,
        )


if __name__ == "__main__":
    _ = unittest.main()
