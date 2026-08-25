from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from market_briefing.dashboard_operations_deployment_plan import (
    DashboardOperationsDeploymentRequest,
    generate_dashboard_operations_deployment_plan,
)


class DashboardOperationsDeploymentPlanTests(unittest.TestCase):
    def test_plan_separates_build_image_and_iam_enablement(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            report = generate_dashboard_operations_deployment_plan(
                DashboardOperationsDeploymentRequest(
                    date_kst="2026-07-25",
                    output_dir=output_dir,
                    project_id="marketsignalnote-v2",
                    region="asia-northeast3",
                    repository="market-briefing",
                    image_name="market-briefing-system-v2",
                    image_tag="dashboard-operations-20260725",
                    service_name="market-briefing-dashboard",
                    runtime_service_account="market-briefing-dashboard",
                    artifact_bucket="marketsignalnote-v2-briefing-artifacts",
                )
            )
            root = output_dir / "2026-07-25"
            build = _read(root, "gcloud_18_operations_build.operator_run.ps1")
            image = _read(
                root,
                "gcloud_18_operations_image_update.operator_run.ps1",
            )
            iam = _read(
                root,
                "gcloud_18_operations_iam_enable.operator_run.ps1",
            )
            verify = _read(
                root,
                "gcloud_18_operations_verify.dry_run.ps1",
            )
            restore = _read(
                root,
                "gcloud_18_operations_safety_restore.operator_run.ps1",
            )
            recovery_plan = _read(
                root,
                "dashboard_telegram_recovery_deployment_plan.json",
            )

        self.assertFalse(report["gcp_mutation_performed"])
        self.assertFalse(report["telegram_api_execution"])
        self.assertEqual(report["status"], "WAITING_FOR_IAM_APPROVAL")
        self.assertIn("[switch]$ConfirmBuild", build)
        self.assertNotIn("add-iam-policy-binding", build)
        self.assertIn("[switch]$ConfirmImageDeploy", image)
        self.assertIn(
            "$ImageWithoutTag = $BuildImage -replace ':[^/:]+$', ''",
            image,
        )
        self.assertNotIn("DASHBOARD_OPERATIONS_ENABLED=true", image)
        self.assertNotIn("add-iam-policy-binding", image)
        self.assertIn("[switch]$ConfirmIam", iam)
        self.assertIn("DASHBOARD_OPERATIONS_ENABLED=true", iam)
        self.assertIn("--max 1", iam)
        self.assertIn("function Invoke-SilentGcloud", iam)
        self.assertIn(
            "$RoleProbe = Invoke-SilentGcloud { "
            + "gcloud iam roles describe $OperatorRole "
            + "--project $Project --quiet }",
            iam,
        )
        self.assertIn("if ($RoleProbe.ExitCode -eq 0)", iam)
        self.assertNotIn(
            "gcloud iam roles describe $OperatorRole "
            + "--project $Project --quiet 2>$null | Out-Null",
            iam,
        )
        self.assertIn("run.jobs.run", iam)
        self.assertIn("run.jobs.runWithOverrides", iam)
        self.assertIn("cloudscheduler.jobs.pause", iam)
        self.assertIn("cloudscheduler.jobs.enable", iam)
        self.assertNotIn("cloudscheduler.jobs.update", iam)
        self.assertNotIn("cloudscheduler.jobs.resume", iam)
        self.assertIn("$ProjectBindingAdded = $false", iam)
        self.assertIn("$AuditBindingAdded = $false", iam)
        self.assertIn("$ProjectBindingPreexisting =", iam)
        self.assertIn("if (-not $ProjectBindingPreexisting)", iam)
        self.assertIn("$AuditBindingPreexisting =", iam)
        self.assertIn("if (-not $AuditBindingPreexisting)", iam)
        self.assertIn("catch {", iam)
        self.assertIn("IAM enablement failed and rollback was incomplete", iam)
        self.assertIn("finally {", iam)
        self.assertIn("Remove-Item -LiteralPath $RoleSpecPath", iam)
        self.assertIn(
            "gcloud storage buckets remove-iam-policy-binding",
            iam,
        )
        self.assertIn(
            "$ConditionTitle -eq 'dashboard-audit-create-only'",
            verify,
        )
        self.assertIn(
            "$ConditionExpression -eq $AuditExpression",
            verify,
        )
        self.assertNotIn("secrets versions access", verify)
        self.assertIn("gcp_mutation_performed = $false", verify)
        self.assertIn("telegram_api_execution = $false", verify)
        self.assertIn("run services get-iam-policy", verify)
        self.assertIn("allUsers", verify)
        self.assertIn("allAuthenticatedUsers", verify)
        self.assertIn("roles/run.invoker", verify)
        self.assertIn("gcp-sa-iap.iam.gserviceaccount.com", verify)
        self.assertIn("public_principal_count", verify)
        self.assertIn("iap_only_invoker", verify)
        self.assertIn(
            "$OutputPath = Join-Path $PSScriptRoot "
            + "'dashboard_operations_verification.json'",
            verify,
        )
        self.assertIn(
            "[System.IO.File]::WriteAllText($OutputPath, $Json,",
            verify,
        )
        self.assertIn("raw_resource_payload_persisted = $false", verify)
        self.assertIn("secret_value_access_performed = $false", verify)
        self.assertIn(
            "$ValueProperty = $Item.PSObject.Properties['value']",
            verify,
        )
        self.assertIn(
            "$Env[[string]$Item.name] = [string]$ValueProperty.Value",
            verify,
        )
        self.assertNotIn("$null -ne $Item.value", verify)
        self.assertIn(
            "$OperationValue = $_.PSObject.Properties['value']",
            verify,
        )
        self.assertNotIn("$_.value -eq 'true'", verify)
        self.assertIn(
            "$ServiceMaxScale = [string]$ServiceJson.metadata."
            + "annotations.'run.googleapis.com/maxScale'",
            verify,
        )
        self.assertIn(
            "$MaxScale = if ($ServiceMaxScale)",
            verify,
        )
        self.assertIn(
            "gcloud storage buckets remove-iam-policy-binding",
            restore,
        )
        self.assertIn(
            "--remove-env-vars=DASHBOARD_AUDIT_GCS_BUCKET",
            restore,
        )
        self.assertIn("Audit binding removal failed", restore)
        self.assertIn("Operator role removal failed", restore)
        self.assertIn("READY_FOR_REVIEW_NOT_EXECUTION", recovery_plan)
        self.assertIn("ConfirmRecoverySecretBindings", recovery_plan)
        self.assertIn(
            "gcloud_18_telegram_recovery_verify.dry_run.ps1",
            report["artifacts"],
        )

    def test_precheck_and_plan_do_not_enable_or_call_external_services(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            _ = generate_dashboard_operations_deployment_plan(
                DashboardOperationsDeploymentRequest(
                    date_kst="2026-07-25",
                    output_dir=output_dir,
                    project_id="marketsignalnote-v2",
                    region="asia-northeast3",
                    repository="market-briefing",
                    image_name="market-briefing-system-v2",
                    image_tag="dashboard-operations-20260725",
                    service_name="market-briefing-dashboard",
                    runtime_service_account="market-briefing-dashboard",
                    artifact_bucket="marketsignalnote-v2-briefing-artifacts",
                )
            )
            precheck = _read(
                output_dir / "2026-07-25",
                "gcloud_18_operations_precheck.dry_run.ps1",
            )

        self.assertNotIn(" services enable ", precheck)
        self.assertNotIn(" run services update ", precheck)
        self.assertNotIn(" add-iam-policy-binding ", precheck)
        self.assertNotIn("api.telegram.org", precheck)
        self.assertNotIn("secrets versions access", precheck)


def _read(root: Path, filename: str) -> str:
    return (root / filename).read_text(encoding="utf-8")


if __name__ == "__main__":
    _ = unittest.main()
