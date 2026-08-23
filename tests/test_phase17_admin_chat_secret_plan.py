from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from market_briefing.phase17_admin_alert_plan import (
    Phase17AdminAlertPlanRequest,
    generate_phase17_admin_alert_plan,
)


class Phase17AdminChatSecretPlanTests(unittest.TestCase):
    def test_secret_registration_uses_masked_stdin_without_file_storage(
        self,
    ) -> None:
        with TemporaryDirectory() as temp_dir:
            report = generate_phase17_admin_alert_plan(
                Phase17AdminAlertPlanRequest(
                    project_id="marketsignalnote-v2",
                    region="asia-northeast3",
                    artifact_repository="market-briefing",
                    image_tag="phase17-admin-alert-20260725-r1",
                    bucket_name="marketsignalnote-v2-briefing-artifacts",
                    date_kst="2026-07-25",
                    output_dir=Path(temp_dir),
                )
            )
            script = (
                Path(report["report_dir"])
                / "gcloud_17a_register_admin_chat_secret.operator_run.ps1"
            ).read_text(encoding="utf-8")

        self.assertIn("[switch]$ConfirmSecretRegistration", script)
        self.assertIn("Read-Host -AsSecureString", script)
        self.assertIn(
            "gcloud.cmd secrets versions add TELEGRAM_ADMIN_CHAT_ID",
            script,
        )
        self.assertIn("--data-file=-", script)
        self.assertIn("ZeroFreeBSTR", script)
        self.assertIn("enabled version already exists", script)
        self.assertNotIn("secrets versions access", script)
        self.assertNotIn("Set-Content", script)
        self.assertNotIn("Out-File", script)
        self.assertNotIn(".env", script)
        self.assertEqual(
            report["security"]["telegram_identity_call_limit"],
            1,
        )
        self.assertEqual(
            report["security"]["telegram_updates_call_limit"],
            1,
        )
        self.assertEqual(
            report["security"]["telegram_api_call_limit"],
            2,
        )
        self.assertNotIn("api.telegram.org", script)

    def test_discovery_registers_private_chat_without_printing_identifiers(
        self,
    ) -> None:
        with TemporaryDirectory() as temp_dir:
            report = generate_phase17_admin_alert_plan(
                Phase17AdminAlertPlanRequest(
                    project_id="marketsignalnote-v2",
                    region="asia-northeast3",
                    artifact_repository="market-briefing",
                    image_tag="phase17-admin-alert-20260725-r1",
                    bucket_name="marketsignalnote-v2-briefing-artifacts",
                    date_kst="2026-07-25",
                    output_dir=Path(temp_dir),
                )
            )
            script = (
                Path(report["report_dir"])
                / "gcloud_17a_discover_register_admin_chat.operator_run.ps1"
            ).read_text(encoding="utf-8")

        self.assertIn(
            "[switch]$ConfirmTelegramLookupAndSecretRegistration",
            script,
        )
        self.assertIn(
            "gcloud.cmd secrets versions access latest "
            "--secret=TELEGRAM_BOT_TOKEN",
            script,
        )
        self.assertEqual(script.count("/getMe"), 1)
        self.assertEqual(script.count("/getUpdates"), 1)
        self.assertIn("Configured bot: @$BotUsername", script)
        self.assertIn("https://t.me/$BotUsername", script)
        self.assertIn(
            "$Marker = 'admin-alert-setup-' + "
            "[Guid]::NewGuid().ToString('N').Substring(0, 12)",
            script,
        )
        self.assertIn(
            "After sending the marker, press Enter",
            script,
        )
        self.assertIn(
            "getUpdates?offset=-100&limit=100&timeout=0",
            script,
        )
        self.assertIn("chat.type -eq 'private'", script)
        self.assertIn(
            "gcloud.cmd secrets versions add TELEGRAM_ADMIN_CHAT_ID",
            script,
        )
        self.assertIn("--data-file=-", script)
        self.assertIn("ZeroFreeBSTR", script)
        self.assertNotIn("Write-Output $BotToken", script)
        self.assertNotIn("Write-Output $ChatId", script)
        self.assertNotIn("ConvertTo-Json", script)
        self.assertNotIn("Set-Content", script)
        self.assertNotIn("Out-File", script)
        self.assertNotIn(".env", script)

    def test_discovery_checks_secret_inventory_before_listing_versions(
        self,
    ) -> None:
        with TemporaryDirectory() as temp_dir:
            report = generate_phase17_admin_alert_plan(
                Phase17AdminAlertPlanRequest(
                    project_id="marketsignalnote-v2",
                    region="asia-northeast3",
                    artifact_repository="market-briefing",
                    image_tag="phase17-admin-alert-20260725-r1",
                    bucket_name="marketsignalnote-v2-briefing-artifacts",
                    date_kst="2026-07-25",
                    output_dir=Path(temp_dir),
                )
            )
            script = (
                Path(report["report_dir"])
                / "gcloud_17a_discover_register_admin_chat.operator_run.ps1"
            ).read_text(encoding="utf-8")

        inventory_index = script.index(
            "gcloud.cmd secrets list --project $ProjectId"
        )
        versions_index = script.index(
            "gcloud.cmd secrets versions list $AdminChatSecret"
        )
        self.assertLess(inventory_index, versions_index)
        self.assertNotIn('--filter="name=$AdminChatSecret"', script)
        self.assertIn(
            "if ($AdminChatSecretExists) {\n"
            "  $ExistingVersions = @(gcloud.cmd secrets versions list",
            script,
        )
        self.assertIn(
            "throw 'Admin Chat Secret resource precheck failed.'",
            script,
        )

    def test_manual_registration_checks_inventory_before_versions(
        self,
    ) -> None:
        with TemporaryDirectory() as temp_dir:
            report = generate_phase17_admin_alert_plan(
                Phase17AdminAlertPlanRequest(
                    project_id="marketsignalnote-v2",
                    region="asia-northeast3",
                    artifact_repository="market-briefing",
                    image_tag="phase17-admin-alert-20260725-r1",
                    bucket_name="marketsignalnote-v2-briefing-artifacts",
                    date_kst="2026-07-25",
                    output_dir=Path(temp_dir),
                )
            )
            script = (
                Path(report["report_dir"])
                / "gcloud_17a_register_admin_chat_secret.operator_run.ps1"
            ).read_text(encoding="utf-8")

        inventory_index = script.index(
            "gcloud.cmd secrets list --project $ProjectId"
        )
        versions_index = script.index(
            "gcloud.cmd secrets versions list $SecretName"
        )
        self.assertLess(inventory_index, versions_index)
        self.assertNotIn('--filter="name=$SecretName"', script)
        self.assertIn(
            "if ($SecretExists) {\n"
            "  $EnabledVersions = @(gcloud.cmd secrets versions list",
            script,
        )


if __name__ == "__main__":
    unittest.main()
