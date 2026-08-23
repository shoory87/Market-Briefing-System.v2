from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from market_briefing.dashboard_deployment_plan import (
    DashboardDeploymentRequest,
    generate_dashboard_deployment_plan,
)


class DashboardDeploymentExternalIapGuardTests(unittest.TestCase):
    def test_verify_script_requires_custom_oauth_for_external_admin(self) -> None:
        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir)
            generate_dashboard_deployment_plan(
                DashboardDeploymentRequest(
                    date_kst="2026-07-25",
                    output_dir=output_dir,
                    project_id="marketsignalnote-v2",
                    region="asia-northeast3",
                    repository="market-briefing",
                    image_name="market-briefing-system-v2",
                    image_tag="dashboard-v1-20260724-r1",
                    image_digest=(
                        "sha256:"
                        "e52cf8062f2588e787ea3311edfcbcd0e5178719e451218cfec6005b1214f30d"
                    ),
                    service_name="market-briefing-dashboard",
                    runtime_service_account="market-briefing-dashboard",
                    artifact_bucket="marketsignalnote-v2-briefing-artifacts",
                )
            )
            script = (
                output_dir
                / "2026-07-25"
                / "gcloud_16_dashboard_verify.dry_run.ps1"
            ).read_text(encoding="utf-8")

        self.assertIn("$AdminIsExternal", script)
        self.assertIn("active administrator organization check failed", script)
        self.assertIn("gcloud iap settings get", script)
        self.assertIn("--resource-type=iap_web", script)
        self.assertIn("--resource-type=cloud-run", script)
        self.assertIn("$CustomOauthClientConfigured", script)
        self.assertIn("External IAP administrator requires custom OAuth", script)
        self.assertIn("custom_oauth_required = $AdminIsExternal", script)
        self.assertIn(
            "custom_oauth_configured = $CustomOauthClientConfigured",
            script,
        )
        self.assertIn("status = 'NEEDS_REVIEW'", script)
        self.assertIn(
            "blocker = 'external_admin_custom_oauth_required'",
            script,
        )
        self.assertIn("oauth_client_secret_stored = $false", script)
        self.assertNotIn("clientSecret", script)


if __name__ == "__main__":
    unittest.main()
