from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from market_briefing.jsonio import load_json_file
from market_briefing.phase17_admin_alert_plan import (
    Phase17AdminAlertPlanError,
    Phase17AdminAlertPlanRequest,
    generate_phase17_admin_alert_plan,
)


def _request(output_dir: Path) -> Phase17AdminAlertPlanRequest:
    return Phase17AdminAlertPlanRequest(
        project_id="marketsignalnote-v2",
        region="asia-northeast3",
        artifact_repository="market-briefing",
        image_tag="phase17-admin-alert-20260725-r1",
        bucket_name="marketsignalnote-v2-briefing-artifacts",
        date_kst="2026-07-25",
        output_dir=output_dir,
    )


class Phase17AdminAlertPlanTests(unittest.TestCase):
    def test_plan_generates_separated_approval_gated_artifacts(self) -> None:
        with TemporaryDirectory() as temp_dir:
            report = generate_phase17_admin_alert_plan(
                _request(Path(temp_dir))
            )
            report_dir = Path(report["report_dir"])
            saved = load_json_file(
                report_dir / "phase17_admin_alert_plan.json"
            )
            build = (
                report_dir / "gcloud_17a_build.operator_run.ps1"
            ).read_text(encoding="utf-8")
            deploy = (
                report_dir / "gcloud_17a_deploy.operator_run.ps1"
            ).read_text(encoding="utf-8")
            precheck = (
                report_dir / "gcloud_17a_precheck.dry_run.ps1"
            ).read_text(encoding="utf-8")
            verify = (
                report_dir / "gcloud_17a_verify.dry_run.ps1"
            ).read_text(encoding="utf-8")
            smoke = (
                report_dir / "gcloud_17a_private_alert_smoke.operator_run.ps1"
            ).read_text(encoding="utf-8")
            restore = (
                report_dir / "gcloud_17a_safety_restore.operator_run.ps1"
            ).read_text(encoding="utf-8")
            channel = load_json_file(
                report_dir / "notification_channel.pubsub.json"
            )

        self.assertEqual(saved["status"], "READY_FOR_IAM_SECRET_APPROVAL")
        self.assertFalse(saved["gcp_mutation_performed"])
        self.assertFalse(saved["telegram_api_call_performed"])
        self.assertEqual(
            saved["security"]["idempotency_prefix"],
            "telegram_idempotency/admin_alert/",
        )
        self.assertEqual(
            saved["required_secrets"],
            ["TELEGRAM_BOT_TOKEN", "TELEGRAM_ADMIN_CHAT_ID"],
        )
        self.assertIn("[switch]$ConfirmBuild", build)
        self.assertIn("gcloud builds submit", build)
        self.assertNotIn("gcloud run deploy", build)
        self.assertIn(
            "[switch]$ConfirmIamAndSecretBindings",
            deploy,
        )
        self.assertIn("--no-allow-unauthenticated", deploy)
        self.assertIn("--max-instances=1", deploy)
        self.assertIn("--concurrency=1", deploy)
        self.assertIn(
            '--args="-m,uvicorn,'
            'market_briefing.admin_alert_app:create_default_admin_alert_app,'
            '--factory,--host,0.0.0.0,--port,8080"',
            deploy,
        )
        self.assertNotIn(
            "--args=-m,uvicorn,",
            deploy,
        )
        self.assertIn(
            "ADMIN_ALERT_IDEMPOTENCY_GCS_PREFIX=telegram_idempotency/admin_alert",
            deploy,
        )
        self.assertIn(
            "objects/telegram_idempotency/admin_alert/",
            deploy,
        )
        self.assertIn("TELEGRAM_ADMIN_CHAT_ID=TELEGRAM_ADMIN_CHAT_ID:latest", deploy)
        self.assertIn("gcloud pubsub topics create", deploy)
        self.assertIn("gcloud pubsub subscriptions create", deploy)
        self.assertIn("gcloud alpha monitoring channels create", deploy)
        self.assertNotIn("& gcloud monitoring channels create", deploy)
        self.assertIn("--push-auth-token-audience=$ServiceUri", deploy)
        self.assertIn("--expiration-period=never", deploy)
        self.assertIn(
            "gcloud iam service-accounts add-iam-policy-binding $PushAccount",
            deploy,
        )
        self.assertIn(
            "gcloud projects get-iam-policy $ProjectId --format=json",
            deploy,
        )
        self.assertIn(
            "roles/monitoring.notificationServiceAgent",
            deploy,
        )
        self.assertNotIn(
            "gcloud iam service-accounts list --project $ProjectId "
            "--filter=\"email:$MonitoringAgent\"",
            deploy,
        )
        self.assertNotIn(
            "gcloud projects add-iam-policy-binding $ProjectId "
            "--member=\"serviceAccount:$PubSubAgent\"",
            deploy,
        )
        self.assertIn("--display-name=\"$($Spec[1])\"", deploy)
        self.assertNotIn("--display-name=$Spec[1]", deploy)
        self.assertIn("subscription_contract_mismatch", deploy)
        self.assertNotIn(
            "Push subscription already exists; manual review is required.",
            deploy,
        )
        self.assertIn("userLabels.route='admin-telegram'", deploy)
        channel_filter = (
            "--filter=\"userLabels.phase='phase17' AND "
            "userLabels.route='admin-telegram'\""
        )
        policy_filter = "--filter=\"userLabels.phase='phase17'\""
        self.assertIn(channel_filter, deploy)
        self.assertIn(channel_filter, verify)
        self.assertIn(policy_filter, precheck)
        self.assertIn(policy_filter, verify)
        self.assertIn(policy_filter, restore)
        self.assertNotIn(
            '--filter="userLabels.phase=phase17',
            deploy,
        )
        self.assertNotIn(
            '--filter="userLabels.phase=phase17',
            verify,
        )
        self.assertNotIn(
            '--filter="userLabels.phase=phase17',
            restore,
        )
        self.assertLess(
            deploy.index("gcloud alpha monitoring channels create"),
            deploy.index(
                "gcloud pubsub topics add-iam-policy-binding $Topic"
            ),
        )
        self.assertIn("gcloud monitoring policies create", deploy)
        self.assertIn(
            "$null -ne $_ -and "
            "$_.displayName -eq $Policy.displayName",
            deploy,
        )
        self.assertIn(
            "gcloud monitoring policies update $ExistingPolicy.name "
            "--project $ProjectId --policy-from-file=$Temp --quiet",
            deploy,
        )
        self.assertIn("$MutationStarted = $false", deploy)
        self.assertLess(
            deploy.index("Service account creation failed."),
            deploy.index("$MutationStarted = $true"),
        )
        self.assertIn("catch {", deploy)
        self.assertIn(
            "gcloud_17a_safety_restore.operator_run.ps1",
            deploy,
        )
        self.assertIn(
            "deployment failed and safety restore was incomplete",
            deploy,
        )
        self.assertNotIn("gcloud secrets versions add", deploy)
        self.assertNotIn("get secret value", deploy.lower())
        self.assertIn("gcloud secrets versions list", precheck)
        self.assertNotIn("gcloud secrets versions access", precheck)
        self.assertIn(
            "gcloud secrets versions list $Secret --project $ProjectId "
            "--filter='state=ENABLED' --format='value(name)'",
            precheck,
        )
        self.assertIn("function Invoke-SilentGcloud", precheck)
        self.assertIn("Invoke-SilentGcloud { gcloud secrets", precheck)
        self.assertNotIn("$Enabled = @(& gcloud secrets", precheck)
        self.assertIn("function Invoke-SilentGcloud", deploy)
        self.assertIn("function Invoke-SilentGcloud", verify)
        self.assertNotIn("2>&1", deploy)
        self.assertNotIn("api.telegram.org", precheck)
        self.assertIn("notification_channel_bound_count", verify)
        self.assertIn("gcloud alpha monitoring channels list", verify)
        self.assertNotIn("& gcloud monitoring channels list", verify)
        self.assertIn("push_endpoint_matches", verify)
        self.assertIn("push_oidc_service_account_matches", verify)
        self.assertIn("push_oidc_audience_matches", verify)
        self.assertIn("run_invoker_exact_match", verify)
        self.assertIn("runtime_service_account_matches", verify)
        self.assertIn("channel_topic_matches", verify)
        self.assertIn("policy_channel_exact_match_count", verify)
        self.assertIn("topic_publisher_binding_matches", verify)
        self.assertIn("push_token_creator_binding_matches", verify)
        self.assertIn("gcs_idempotency_binding_matches", verify)
        self.assertIn("secret_refs_exact_match", verify)
        self.assertIn("bot_secret_accessor_binding_matches", verify)
        self.assertIn("admin_chat_secret_accessor_binding_matches", verify)
        self.assertIn("raw_resource_payload_persisted = $false", verify)
        self.assertNotIn("api.telegram.org", verify)
        self.assertIn("[switch]$ConfirmPrivateAdminAlertSmoke", smoke)
        self.assertIn(
            '$DigestInput = "admin-alert:${IncidentId}:$IncidentState"',
            smoke,
        )
        self.assertNotIn(
            '$DigestInput = "admin-alert:$IncidentId:$IncidentState"',
            smoke,
        )
        self.assertEqual(
            smoke.count("gcloud pubsub topics publish"),
            2,
        )
        self.assertIn("admin_alert_delivery", smoke)
        self.assertIn("notification_key_digest", smoke)
        self.assertIn("telegram_api_call_count", smoke)
        self.assertIn("duplicate_alert_blocked", smoke)
        self.assertIn("phase17_admin_alert_smoke_report.json", smoke)
        self.assertNotIn("gcloud secrets versions access", smoke)
        self.assertNotIn("api.telegram.org", smoke)
        self.assertEqual(channel["type"], "pubsub")
        self.assertEqual(
            channel["labels"]["topic"],
            "projects/marketsignalnote-v2/topics/market-briefing-admin-alerts",
        )
        self.assertEqual(channel["userLabels"]["route"], "admin-telegram")
        self.assertIn(
            "[switch]$ConfirmIamSafetyRestore",
            restore,
        )
        self.assertIn(
            "gcloud monitoring policies update",
            restore,
        )
        self.assertIn("--no-enabled", restore)
        self.assertIn(
            "gcloud secrets remove-iam-policy-binding",
            restore,
        )
        self.assertIn(
            "gcloud storage buckets remove-iam-policy-binding",
            restore,
        )
        self.assertIn(
            "gcloud run services remove-iam-policy-binding",
            restore,
        )
        self.assertIn(
            "gcloud run services list",
            restore,
        )
        self.assertIn(
            "gcloud iam service-accounts remove-iam-policy-binding",
            restore,
        )
        self.assertIn(
            "gcloud pubsub topics remove-iam-policy-binding",
            restore,
        )
        self.assertIn(
            "gcloud pubsub topics list",
            restore,
        )
        self.assertNotIn("gcloud run services delete", restore)
        self.assertNotIn("gcloud pubsub topics delete", restore)
        self.assertNotIn("gcloud pubsub subscriptions delete", restore)
        self.assertNotIn("gcloud secrets versions access", restore)
        self.assertNotIn("api.telegram.org", restore)
    def test_plan_rejects_command_injection_values(self) -> None:
        with TemporaryDirectory() as temp_dir:
            request = _request(Path(temp_dir))
            unsafe = Phase17AdminAlertPlanRequest(
                project_id=request.project_id,
                region=request.region,
                artifact_repository=request.artifact_repository,
                image_tag="tag;Remove-Item",
                bucket_name=request.bucket_name,
                date_kst=request.date_kst,
                output_dir=request.output_dir,
            )

            with self.assertRaises(Phase17AdminAlertPlanError):
                generate_phase17_admin_alert_plan(unsafe)


if __name__ == "__main__":
    unittest.main()
