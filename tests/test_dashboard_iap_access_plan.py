from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from market_briefing.dashboard_deployment_plan import (
    DashboardDeploymentRequest,
    generate_dashboard_deployment_plan,
)


class DashboardIapAccessPlanTests(unittest.TestCase):
    def test_reads_admin_email_only_at_execution_time(self) -> None:
        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir)
            generate_dashboard_deployment_plan(_request(output_dir))
            script = (
                output_dir
                / "2026-07-21"
                / "gcloud_16_dashboard_iap_access.operator_run.ps1"
            ).read_text(encoding="utf-8")
            report = (
                output_dir / "2026-07-21" / "dashboard_deployment_plan.json"
            ).read_text(encoding="utf-8")

        self.assertIn("$env:DASHBOARD_ADMIN_EMAIL", script)
        self.assertIn("roles/iap.httpsResourceAccessor", script)
        self.assertNotIn("gmail.com", script)
        self.assertNotIn("gmail.com", report)

    def test_enables_policy_api_and_enforces_one_admin(self) -> None:
        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir)
            generate_dashboard_deployment_plan(_request(output_dir))
            script = (
                output_dir
                / "2026-07-21"
                / "gcloud_16_dashboard_iap_access.operator_run.ps1"
            ).read_text(encoding="utf-8")

        self.assertIn(
            "gcloud services enable cloudresourcemanager.googleapis.com",
            script,
        )
        self.assertIn("$ExistingAccessMembers", script)
        self.assertIn("$UnexpectedAccessMembers", script)
        self.assertIn("$PolicyReady = $false", script)
        self.assertIn(
            "for ($Attempt = 1; $Attempt -le 6; $Attempt++)",
            script,
        )
        self.assertIn("Start-Sleep -Seconds 5", script)
        self.assertIn("Unexpected existing Dashboard IAP access member", script)
        self.assertIn("$VerifiedAccessMembers.Count -ne 1", script)
        self.assertIn("$VerifiedAccessMembers[0] -ne $AdminMember", script)
        self.assertLess(
            script.index("cloudresourcemanager.googleapis.com"),
            script.index("gcloud iap web add-iam-policy-binding"),
        )

    def test_revoke_script_removes_only_runtime_admin_and_verifies_zero(self) -> None:
        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir)
            report = generate_dashboard_deployment_plan(_request(output_dir))
            script = (
                output_dir
                / "2026-07-21"
                / "gcloud_16_dashboard_iap_revoke.operator_run.ps1"
            ).read_text(encoding="utf-8")

        self.assertIn(
            "gcloud_16_dashboard_iap_revoke.operator_run.ps1",
            report["artifacts"],
        )
        self.assertIn("[switch]$ConfirmIapRevoke", script)
        self.assertIn("$env:DASHBOARD_ADMIN_EMAIL", script)
        self.assertIn("$UnexpectedAccessMembers", script)
        self.assertIn("remove-iam-policy-binding", script)
        self.assertIn("--member=$AdminMember", script)
        self.assertIn("$VerifiedAccessMembers.Count -ne 0", script)
        self.assertNotIn("gcloud run services update", script)
        self.assertNotIn("--no-iap", script)
        self.assertNotIn("gmail.com", script)


def _request(output_dir: Path) -> DashboardDeploymentRequest:
    return DashboardDeploymentRequest(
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


if __name__ == "__main__":
    unittest.main()
