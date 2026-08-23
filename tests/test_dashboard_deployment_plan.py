from __future__ import annotations

from importlib import import_module, util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest


MODULE_NAME = "market_briefing.dashboard_deployment_plan"


class DashboardDeploymentPlanTests(unittest.TestCase):
    def _module(self):
        spec = util.find_spec(MODULE_NAME)
        self.assertIsNotNone(spec, "Dashboard deployment planner is required")
        return import_module(MODULE_NAME)

    def _request(self, module, output_dir: Path):
        return module.DashboardDeploymentRequest(
            date_kst="2026-07-21",
            output_dir=output_dir,
            project_id="marketsignalnote-v2",
            region="asia-northeast3",
            repository="market-briefing",
            image_name="market-briefing-system-v2",
            image_tag="dashboard-v1-20260721-r1",
            image_digest=(
                "sha256:"
                "e52cf8062f2588e787ea3311edfcbcd0e5178719e451218cfec6005b1214f30d"
            ),
            service_name="market-briefing-dashboard",
            runtime_service_account="market-briefing-dashboard",
            artifact_bucket="marketsignalnote-v2-briefing-artifacts",
        )

    def test_plan_is_approval_gated_and_read_only_by_default(self) -> None:
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            report = module.generate_dashboard_deployment_plan(
                self._request(module, Path(temp_dir))
            )

        self.assertEqual(report["status"], "WAITING_FOR_OPERATOR_APPROVAL")
        self.assertFalse(report["gcp_mutation_performed"])
        self.assertTrue(report["operator_approval_required"])
        self.assertFalse(report["runtime"]["actions_enabled"])
        self.assertEqual(report["runtime"]["gcs_access"], "read_only")
        self.assertFalse(report["telegram_api_execution"])
        self.assertIn("@sha256:", report["image"])
        self.assertIn(":dashboard-v1-20260721-r1", report["build_image"])

    def test_deploy_script_requires_direct_iap_and_blocks_public_access(self) -> None:
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir)
            module.generate_dashboard_deployment_plan(
                self._request(module, output_dir)
            )
            script = (
                output_dir
                / "2026-07-21"
                / "gcloud_16_dashboard_deploy_read_only.operator_run.ps1"
            ).read_text(encoding="utf-8")

        self.assertIn("[switch]$ConfirmDeploy", script)
        self.assertIn("--iap", script)
        self.assertIn("--no-allow-unauthenticated", script)
        self.assertIn("DASHBOARD_ACTIONS_ENABLED=false", script)
        self.assertIn("DASHBOARD_IAP_AUDIENCE=/projects/$ProjectNumber", script)
        self.assertIn("APP_ENV=cloud", script)
        self.assertIn("--command=python", script)
        self.assertIn(
            '--args="-m,uvicorn,market_briefing.dashboard_app:'
            'create_default_dashboard_app',
            script,
        )
        self.assertIn(
            '--set-env-vars="APP_ENV=cloud,DASHBOARD_ACTIONS_ENABLED=false,',
            script,
        )
        self.assertIn("@sha256:", script)
        self.assertIn("market_briefing.dashboard_app:create_default_dashboard_app", script)
        self.assertIn("--no-server-header", script)
        self.assertNotIn("TELEGRAM_MODE=live", script)
        self.assertNotIn("gcloud run jobs update", script)

    def test_deploy_script_probes_missing_runtime_identity_without_native_error(
        self,
    ) -> None:
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir)
            module.generate_dashboard_deployment_plan(
                self._request(module, output_dir)
            )
            script = (
                output_dir
                / "2026-07-21"
                / "gcloud_16_dashboard_deploy_read_only.operator_run.ps1"
            ).read_text(encoding="utf-8")

        self.assertIn("$RuntimeServiceAccounts = @(", script)
        self.assertIn("gcloud iam service-accounts list", script)
        self.assertIn(
            "$RuntimeServiceAccounts -notcontains $RuntimeServiceAccountEmail",
            script,
        )
        self.assertNotIn(
            "gcloud iam service-accounts describe $RuntimeServiceAccountEmail",
            script,
        )

    def test_precheck_and_verify_scripts_are_read_only(self) -> None:
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir)
            module.generate_dashboard_deployment_plan(
                self._request(module, output_dir)
            )
            report_dir = output_dir / "2026-07-21"
            scripts = (
                (report_dir / "gcloud_16_dashboard_precheck.dry_run.ps1").read_text(
                    encoding="utf-8"
                ),
                (report_dir / "gcloud_16_dashboard_verify.dry_run.ps1").read_text(
                    encoding="utf-8"
                ),
            )

        for script in scripts:
            self.assertNotIn("gcloud run deploy", script)
            self.assertNotIn("add-iam-policy-binding", script)
            self.assertNotIn("gcloud services enable", script)
            self.assertNotIn("gcloud builds submit", script)
        self.assertIn("iap.googleapis.com", scripts[0])
        self.assertIn("Project parent type", scripts[0])

    def test_mutating_scripts_require_separate_approval_switches(self) -> None:
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir)
            module.generate_dashboard_deployment_plan(
                self._request(module, output_dir)
            )
            report_dir = output_dir / "2026-07-21"
            build = (report_dir / "gcloud_16_dashboard_build.operator_run.ps1").read_text(
                encoding="utf-8"
            )
            deploy = (
                report_dir / "gcloud_16_dashboard_deploy_read_only.operator_run.ps1"
            ).read_text(encoding="utf-8")
            access = (
                report_dir / "gcloud_16_dashboard_iap_access.operator_run.ps1"
            ).read_text(encoding="utf-8")

        self.assertIn("[switch]$ConfirmBuild", build)
        self.assertIn("[switch]$ConfirmDeploy", deploy)
        self.assertIn("[switch]$ConfirmIapAccess", access)

    def test_deploy_and_verify_enforce_create_only_read_only_boundary(self) -> None:
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir)
            module.generate_dashboard_deployment_plan(
                self._request(module, output_dir)
            )
            report_dir = output_dir / "2026-07-21"
            deploy = (
                report_dir
                / "gcloud_16_dashboard_deploy_read_only.operator_run.ps1"
            ).read_text(encoding="utf-8")
            verify = (
                report_dir / "gcloud_16_dashboard_verify.dry_run.ps1"
            ).read_text(encoding="utf-8")
            restore = (
                report_dir
                / "gcloud_16_dashboard_safety_restore.operator_run.ps1"
            ).read_text(encoding="utf-8")

        self.assertIn("Dashboard service already exists", deploy)
        self.assertIn("$ExistingServices = @(", deploy)
        self.assertIn("$ExistingServices -contains $Service", deploy)
        self.assertNotIn("$ExistingService.Trim()", deploy)
        self.assertIn("Unexpected project role on Dashboard runtime identity", deploy)
        self.assertIn("allUsers", verify)
        self.assertIn("allAuthenticatedUsers", verify)
        self.assertIn("$RuntimeServiceAccountEmail", verify)
        self.assertIn("roles/storage.objectViewer", verify)
        self.assertIn("Unexpected write-capable artifact bucket role", verify)
        self.assertIn("DASHBOARD_GCS_BUCKET", verify)
        self.assertIn("DASHBOARD_GCS_PREFIX", verify)
        self.assertIn("DASHBOARD_ACTIONS_ENABLED", verify)
        self.assertIn("--managed-by=user", verify)
        self.assertIn("$env:DASHBOARD_ADMIN_EMAIL", verify)
        self.assertIn("roles/iap.httpsResourceAccessor", verify)
        self.assertIn("IAP access must be limited to the approved admin", verify)
        self.assertIn(
            "Cloud Run invoker access must be limited to IAP service agent",
            verify,
        )
        self.assertIn("Unexpected project role on Dashboard runtime identity", verify)
        self.assertIn("--iap", restore)
        self.assertIn("run.googleapis.com/iap-enabled", verify)
        self.assertIn("$IapEnabledAnnotation", verify)
        self.assertNotIn("$Raw = gcloud run services describe", verify)
        self.assertIn("$ValueFromProperty", verify)
        self.assertIn("$ValueSourceProperty", verify)
        self.assertIn("$ValueProperty", verify)
        self.assertNotIn("$Item.valueFrom", verify)
        self.assertNotIn("$Item.valueSource", verify)
        self.assertNotIn("$Item.value)", verify)

    def test_verify_writes_machine_readable_pass_evidence_after_all_guards(self) -> None:
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir)
            report = module.generate_dashboard_deployment_plan(
                self._request(module, output_dir)
            )
            verify = (
                output_dir
                / "2026-07-21"
                / "gcloud_16_dashboard_verify.dry_run.ps1"
            ).read_text(encoding="utf-8")
            placeholder = json.loads(
                (
                    output_dir
                    / "2026-07-21"
                    / "dashboard_deployment_report.json"
                ).read_text(encoding="utf-8")
            )

        self.assertIn("dashboard_deployment_report.json", report["artifacts"])
        self.assertEqual(placeholder["status"], "NOT_RUN")
        self.assertFalse(placeholder["gcp_mutation_performed"])
        self.assertFalse(placeholder["telegram_api_execution"])
        self.assertIn("dashboard_deployment_report.v1", verify)
        self.assertIn("status = 'PASS'", verify)
        self.assertIn("gcp_mutation_performed = $false", verify)
        self.assertIn("telegram_api_execution = $false", verify)
        self.assertIn("actions_enabled = $false", verify)
        self.assertIn("iap_enabled = $true", verify)
        self.assertIn("public_access = $false", verify)
        self.assertIn("single_admin_iap_access = $true", verify)
        self.assertIn("iap_authorized_user_count = 1", verify)
        self.assertIn("run_invoker_member_count = 1", verify)
        self.assertIn("[System.IO.File]::WriteAllText", verify)
        self.assertIn("[System.Text.UTF8Encoding]::new($false)", verify)
        self.assertIn("$Report | ConvertTo-Json", verify)
        self.assertGreater(
            verify.index("$Report | ConvertTo-Json"),
            verify.index("Dashboard service account has a user-managed key"),
        )


if __name__ == "__main__":
    unittest.main()
