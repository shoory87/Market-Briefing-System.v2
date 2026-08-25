from __future__ import annotations

import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from pydantic import TypeAdapter

from market_briefing.dashboard_operations_deployment_plan import (
    DashboardOperationsDeploymentError,
    DashboardOperationsDeploymentRequest,
    generate_dashboard_operations_deployment_plan,
)
from market_briefing.dashboard_telegram_recovery_policy import (
    RecoveryStoragePolicy,
)
from tests.dashboard_recovery_deployment_test_support import (
    FakeGcloudHarness,
)
from tests.dashboard_recovery_security_test_support import (
    ROLLBACK_SCRIPT,
    VERIFY_SCRIPT,
    enable_recovery,
    run_recovery_script,
)

_POLICY_ADAPTER = TypeAdapter(RecoveryStoragePolicy)
_MUTATION_TOKENS = (
    " add-iam-policy-binding ",
    " remove-iam-policy-binding ",
    " run services update ",
    " iam roles create ",
)


def _request(output_dir: Path) -> DashboardOperationsDeploymentRequest:
    return DashboardOperationsDeploymentRequest(
        date_kst="2026-08-24",
        output_dir=output_dir,
        project_id="marketsignalnote-v2",
        region="asia-northeast3",
        repository="market-briefing",
        image_name="market-briefing-system-v2",
        image_tag="dashboard-recovery-20260824",
        service_name="market-briefing-dashboard",
        runtime_service_account="market-briefing-dashboard",
        artifact_bucket="marketsignalnote-v2-briefing-artifacts",
    )


def _generate(output_dir: Path) -> Path:
    _ = generate_dashboard_operations_deployment_plan(_request(output_dir))
    return output_dir / "2026-08-24"


class DashboardTelegramRecoveryIamTests(unittest.TestCase):
    def test_recovery_policy_is_exact_when_plan_is_generated(self) -> None:
        # Given / When
        with TemporaryDirectory() as temp_dir:
            root = _generate(Path(temp_dir))
            policy = _POLICY_ADAPTER.validate_json(
                (root / "telegram_recovery_storage_policy.json").read_bytes()
            )

        # Then
        roles = {role["role_id"]: role for role in policy["roles"]}
        self.assertEqual(
            roles["marketBriefing.telegramRecoveryState"]["permissions"],
            [
                "storage.objects.create",
                "storage.objects.get",
                "storage.objects.update",
            ],
        )
        self.assertEqual(
            roles["marketBriefing.telegramRecoveryAuditCreate"]["permissions"],
            ["storage.objects.create"],
        )
        self.assertEqual(
            roles["marketBriefing.telegramRecoveryAuditRead"]["permissions"],
            ["storage.objects.get"],
        )
        self.assertEqual(
            roles["marketBriefing.telegramRecoveryEvidence"]["permissions"],
            ["storage.objects.create", "storage.objects.get"],
        )
        self.assertIn(
            "telegram_recovery_transport_evidence/v1/cases/",
            roles["marketBriefing.telegramRecoveryEvidence"]["condition_expression"],
        )
        serialized = str(policy)
        self.assertNotIn("storage.objects.delete", serialized)
        self.assertNotIn("storage.objects.list", serialized)
        self.assertFalse(policy["wildcard_resources"])
        self.assertTrue(all("*" not in path for path in policy["artifact_point_reads"]))
        self.assertEqual(
            roles["marketBriefing.telegramRecoveryState"]["condition_expression"],
            "resource.name.startsWith('projects/_/buckets/"
            + "marketsignalnote-v2-briefing-artifacts/objects/telegram_recovery/')",
        )

    def test_prefixes_normalize_and_generation_is_byte_identical(self) -> None:
        # Given
        with TemporaryDirectory() as first_temp, TemporaryDirectory() as second_temp:
            first_request = replace(
                _request(Path(first_temp)),
                recovery_prefix="telegram_recovery",
                recovery_audit_prefix="telegram_recovery_audit/v1/cases",
                recovery_audit_recovery_prefix=(
                    "telegram_recovery_audit_recovery/v1/cases"
                ),
            )
            second_request = replace(first_request, output_dir=Path(second_temp))

            # When
            _ = generate_dashboard_operations_deployment_plan(first_request)
            _ = generate_dashboard_operations_deployment_plan(second_request)
            first = Path(first_temp) / "2026-08-24"
            second = Path(second_temp) / "2026-08-24"
            first_files = {path.name: path.read_bytes() for path in first.iterdir()}
            second_files = {path.name: path.read_bytes() for path in second.iterdir()}

        # Then
        self.assertEqual(first_files, second_files)

    def test_unsafe_recovery_inputs_fail_closed_when_parsed(self) -> None:
        # Given
        invalid = (
            {"project_id": ""},
            {"project_id": "MARKETSIGNALNOTE-V2"},
            {"artifact_bucket": " bucket"},
            {"runtime_service_account": "dashboard;gcloud"},
            {"telegram_bot_token_secret": "BOT\r\nTOKEN"},
            {"telegram_chat_id_secret": "TELEGRAM_СHAT_ID"},
            {"telegram_thread_id_secret": "x" * 256},
            {"recovery_prefix": "../telegram_recovery/"},
            {"recovery_prefix": "/"},
            {"recovery_audit_prefix": "telegram_recovery/"},
            {"recovery_audit_recovery_prefix": "telegram_recovery_audit//"},
        )
        with TemporaryDirectory() as temp_dir:
            request = _request(Path(temp_dir))

            # When / Then
            for changes in invalid:
                with (
                    self.subTest(changes=changes),
                    self.assertRaises(DashboardOperationsDeploymentError),
                ):
                    _ = generate_dashboard_operations_deployment_plan(
                        replace(request, **changes)
                    )

    def test_scripts_separate_confirmations_and_never_emit_secret_values(self) -> None:
        # Given / When
        with TemporaryDirectory() as temp_dir:
            root = _generate(Path(temp_dir))
            scripts = {
                path.name: path.read_text(encoding="utf-8")
                for path in root.glob("*telegram_recovery*.ps1")
            }

        # Then
        self.assertIn(
            "ConfirmRecoveryIam",
            scripts["gcloud_18_telegram_recovery_iam_enable.operator_run.ps1"],
        )
        self.assertIn(
            "ConfirmRecoverySecretBindings",
            scripts["gcloud_18_telegram_recovery_secret_bindings.operator_run.ps1"],
        )
        self.assertIn(
            "ConfirmRecoveryPreparation",
            scripts["gcloud_18_telegram_recovery_prepare.operator_run.ps1"],
        )
        self.assertIn(
            "ConfirmRecoveryActivation",
            scripts["gcloud_18_telegram_recovery_activate.operator_run.ps1"],
        )
        self.assertIn(
            "ConfirmRecoveryRollback",
            scripts["gcloud_18_telegram_recovery_rollback.operator_run.ps1"],
        )
        for name, script in scripts.items():
            with self.subTest(name=name):
                self.assertNotIn("secrets versions access", script)
                self.assertNotIn("secrets versions add", script)
                self.assertNotIn("api.telegram.org", script)
                self.assertNotIn("storage.objects.delete", script)
                self.assertNotIn("storage.objects.list", script)
        for name in (
            "gcloud_18_telegram_recovery_inspect.dry_run.ps1",
            "gcloud_18_telegram_recovery_verify.dry_run.ps1",
        ):
            padded = f" {scripts[name]} "
            self.assertTrue(all(token not in padded for token in _MUTATION_TOKENS))

    def test_mutations_make_no_gcloud_call_without_confirmation(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            root = _generate(Path(temp_dir))
            harness = FakeGcloudHarness.create(Path(temp_dir) / "fake")

            # When
            guarded = (
                ("gcloud_18_telegram_recovery_iam_enable.operator_run.ps1", ()),
                (
                    "gcloud_18_telegram_recovery_iam_enable.operator_run.ps1",
                    ("-ConfirmRecoveryIam:$false",),
                ),
                ("gcloud_18_telegram_recovery_secret_bindings.operator_run.ps1", ()),
                ("gcloud_18_telegram_recovery_prepare.operator_run.ps1", ()),
                ("gcloud_18_telegram_recovery_activate.operator_run.ps1", ()),
                ("gcloud_18_telegram_recovery_rollback.operator_run.ps1", ()),
            )
            results = [
                harness.run_script(root / name, arguments)
                for name, arguments in guarded
            ]

            # Then
            self.assertTrue(all(result.returncode != 0 for result in results))
            self.assertEqual(harness.argv(), [])

    def test_fake_gcloud_exercises_inspect_enable_verify_and_rollback(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            root = _generate(Path(temp_dir))
            fake_root = Path(temp_dir) / "fake"
            fake_root.mkdir()
            harness = FakeGcloudHarness.create(fake_root)

            # When
            inspected = harness.run_script(
                root / "gcloud_18_telegram_recovery_inspect.dry_run.ps1"
            ).returncode
            enabled = enable_recovery(root, harness)
            verified = run_recovery_script(root, harness, VERIFY_SCRIPT)
            rolled_back = run_recovery_script(root, harness, ROLLBACK_SCRIPT)
            argv = harness.argv()

        # Then
        self.assertEqual(
            [inspected, *enabled, verified, rolled_back], [0, 0, 0, 0, 0, 0]
        )
        serialized = "\n".join(" ".join(call) for call in argv)
        self.assertNotIn("versions access", serialized)
        self.assertNotIn("versions add", serialized)
        self.assertNotIn("storage.objects.delete", serialized)
        self.assertNotIn("storage.objects.list", serialized)
        self.assertEqual(serialized.count("iam roles create"), 5)
        self.assertEqual(serialized.count("storage buckets add-iam-policy-binding"), 5)
        self.assertEqual(serialized.count("secrets add-iam-policy-binding"), 3)
        self.assertIn(
            "--update-secrets=TELEGRAM_BOT_TOKEN=TELEGRAM_BOT_TOKEN:latest", serialized
        )
        self.assertIn("storage buckets remove-iam-policy-binding", serialized)
        self.assertNotIn("storage objects delete", serialized)


if __name__ == "__main__":
    _ = unittest.main()
