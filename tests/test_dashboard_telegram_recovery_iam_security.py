from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from tests.dashboard_recovery_deployment_test_support import FakeGcloudHarness
from tests.dashboard_recovery_security_test_support import (
    DEPLOY_SCRIPT,
    IAM_SCRIPT,
    ROLLBACK_SCRIPT,
    count_calls,
    enable_recovery,
    generate_recovery_plan,
    prepare_recovery,
    recovery_request,
    run_recovery_script,
)


class _PlanFingerprintDocument(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="ignore", frozen=True)

    plan_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")


class DashboardTelegramRecoveryIamSecurityTests(unittest.TestCase):
    def test_second_enable_fails_closed_and_preserves_first_receipts(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            root = generate_recovery_plan(recovery_request(Path(temp_dir)))
            harness = FakeGcloudHarness.create(Path(temp_dir) / "fake")
            first = enable_recovery(root, harness)

            # When
            second = enable_recovery(root, harness)
            iam_receipt = (root / "telegram_recovery_iam_receipt.json").read_text()
            secret_receipt = (
                root / "telegram_recovery_secret_binding_receipt.json"
            ).read_text()
            deployment_receipt = (
                root / "telegram_recovery_deployment_receipt.json"
            ).read_text()
            harness.clear_argv()
            rollback = run_recovery_script(root, harness, ROLLBACK_SCRIPT)
            argv = harness.argv()

        # Then
        self.assertEqual(first + second, [0, 0, 0, 0, 0, 1])
        self.assertIn("telegram-recovery-state-exact-prefix", iam_receipt)
        self.assertIn("TELEGRAM_BOT_TOKEN", secret_receipt)
        self.assertIn('"deployment_added":true', deployment_receipt)
        self.assertEqual(rollback, 0)
        self.assertEqual(
            count_calls(argv, ("storage", "buckets", "remove-iam-policy-binding")),
            5,
        )
        self.assertEqual(
            count_calls(argv, ("secrets", "remove-iam-policy-binding")),
            3,
        )
        self.assertEqual(count_calls(argv, ("iam", "roles", "delete")), 5)
        self.assertEqual(count_calls(argv, ("run", "services", "update")), 3)

    def test_failed_role_create_preserves_and_rolls_back_prior_success(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            root = generate_recovery_plan(recovery_request(Path(temp_dir)))
            harness = FakeGcloudHarness.create(Path(temp_dir) / "fake")
            harness.arm_failure(
                (
                    "iam",
                    "roles",
                    "create",
                    "marketBriefing.telegramRecoveryAuditCreate",
                )
            )

            # When
            result = run_recovery_script(root, harness, IAM_SCRIPT)
            receipt_path = root / "telegram_recovery_iam_receipt.json"
            receipt = receipt_path.read_text(encoding="utf-8")
            harness.clear_argv()
            rollback = run_recovery_script(root, harness, ROLLBACK_SCRIPT)

            # Then
            self.assertNotEqual(result, 0)
            self.assertIn("marketBriefing.telegramRecoveryState", receipt)
            self.assertNotIn("marketBriefing.telegramRecoveryAuditCreate", receipt)
            self.assertEqual(rollback, 0)
            self.assertEqual(
                count_calls(harness.argv(), ("iam", "roles", "delete")),
                1,
            )

    def test_failed_deployment_update_never_claims_success(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            root = generate_recovery_plan(recovery_request(Path(temp_dir)))
            harness = FakeGcloudHarness.create(Path(temp_dir) / "fake")
            self.assertEqual(prepare_recovery(root, harness), [0, 0])
            deployment_receipt = root / "telegram_recovery_deployment_receipt.json"
            harness.arm_failure(("run", "services", "update"))

            # When
            result = run_recovery_script(root, harness, DEPLOY_SCRIPT)

            # Then
            self.assertNotEqual(result, 0)
            self.assertTrue(deployment_receipt.exists())
            receipt = deployment_receipt.read_text(encoding="utf-8")
            self.assertIn('"preparation_attempted":true', receipt)
            self.assertIn('"preparation_completed":false', receipt)

    def test_untrusted_receipts_fail_before_rollback_gcloud(self) -> None:
        with TemporaryDirectory() as plan_temp:
            plan_root = generate_recovery_plan(recovery_request(Path(plan_temp)))
            fingerprint = _PlanFingerprintDocument.model_validate_json(
                (
                    plan_root / "dashboard_telegram_recovery_deployment_plan.json"
                ).read_bytes()
            ).plan_fingerprint
        identity = (
            f'"plan_fingerprint":"{fingerprint}","project_id":"marketsignalnote-v2",'
            '"region":"asia-northeast3","service_name":"market-briefing-dashboard"'
        )
        deployment = (
            '"schema_version":"dashboard_telegram_recovery_deployment_receipt.v3",'
            + identity
        )
        deployment_tail = (
            ',"environment_added":[],"preparation_attempted":false,'
            '"preparation_completed":false,"rollback_completed":false,'
            '"deployment_added":false'
        )
        cases = (
            (
                "stale",
                "telegram_recovery_deployment_receipt.json",
                "{" + deployment.replace(fingerprint, "0" * 64) + deployment_tail + "}",
            ),
            (
                "foreign",
                "telegram_recovery_secret_binding_receipt.json",
                '{"schema_version":"dashboard_telegram_recovery_secret_receipt.v3",'
                + identity
                + ',"runtime_member":"serviceAccount:market-briefing-dashboard@marketsignalnote-v2.iam.gserviceaccount.com",'
                + '"accessors_added":["DATABASE_PASSWORD"],"service_refs_added":[],'
                + '"preparation_attempted":true,"preparation_completed":true,'
                + '"rollback_completed":false}',
            ),
            (
                "unknown_field",
                "telegram_recovery_deployment_receipt.json",
                "{" + deployment + deployment_tail + ',"foreign":true}',
            ),
            (
                "partial",
                "telegram_recovery_deployment_receipt.json",
                "{" + deployment + "}",
            ),
            (
                "duplicate",
                "telegram_recovery_deployment_receipt.json",
                "{" + deployment + deployment_tail + ',"deployment_added":true}',
            ),
            (
                "type_invalid",
                "telegram_recovery_deployment_receipt.json",
                "{"
                + deployment
                + deployment_tail.replace(
                    '"preparation_attempted":false',
                    '"preparation_attempted":"false"',
                )
                + "}",
            ),
        )
        for label, filename, payload in cases:
            with self.subTest(label=label), TemporaryDirectory() as temp_dir:
                # Given
                root = generate_recovery_plan(recovery_request(Path(temp_dir)))
                harness = FakeGcloudHarness.create(Path(temp_dir) / "fake")
                _ = (root / filename).write_text(payload, encoding="utf-8")

                # When
                result = run_recovery_script(root, harness, ROLLBACK_SCRIPT)

                # Then
                self.assertNotEqual(result, 0)
                self.assertEqual(harness.argv(), [])


if __name__ == "__main__":
    _ = unittest.main()
