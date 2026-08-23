from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from market_briefing.dashboard_deployment_plan import (
    DashboardDeploymentPlanError,
    DashboardDeploymentRequest,
    generate_dashboard_deployment_plan,
)


class DashboardDeploymentDigestTests(unittest.TestCase):
    def test_build_uses_tag_while_deploy_and_verify_use_digest(self) -> None:
        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir)
            generate_dashboard_deployment_plan(_request(output_dir))
            report_dir = output_dir / "2026-07-21"
            build = (
                report_dir / "gcloud_16_dashboard_build.operator_run.ps1"
            ).read_text(encoding="utf-8")
            deploy = (
                report_dir / "gcloud_16_dashboard_deploy_read_only.operator_run.ps1"
            ).read_text(encoding="utf-8")
            verify = (
                report_dir / "gcloud_16_dashboard_verify.dry_run.ps1"
            ).read_text(encoding="utf-8")

        self.assertIn("$BuildImage", build)
        self.assertIn(":dashboard-v1-20260721-r1", build)
        self.assertIn("@sha256:", deploy)
        self.assertIn("@sha256:", verify)
        self.assertNotIn("gcloud run deploy $Service", build)

    def test_plan_rejects_malformed_image_digest(self) -> None:
        with TemporaryDirectory() as temp_dir:
            request = replace(
                _request(Path(temp_dir)),
                image_digest="sha256:not-a-digest",
            )
            with self.assertRaises(DashboardDeploymentPlanError):
                generate_dashboard_deployment_plan(request)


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
