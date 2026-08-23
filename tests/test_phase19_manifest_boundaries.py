from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from market_briefing.jsonio import write_json_file
from market_briefing.phase15ae_limited_live_rollout import (
    generate_phase15ae_limited_live_rollout_verification_report,
)


class Phase19ManifestBoundaryTests(unittest.TestCase):
    def test_strict_verification_rejects_durable_namespace_mismatch(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            plan = _write_plan(root)
            manifests = root / "manifests"
            _write_manifests(
                manifests,
                scheduled_namespace=_namespace("current"),
                durable_namespace=_namespace("stale"),
            )

            report = generate_phase15ae_limited_live_rollout_verification_report(
                phase15ae_report_path=plan,
                manifest_dir=manifests,
                output_dir=root / "reports",
                strict_after_rollout=True,
            )

        result = report["target_results"][0]
        self.assertEqual(report["summary"]["overall_status"], "FAIL")
        self.assertFalse(result["durable_manifest_found"])

    def test_strict_verification_rejects_previous_date_manifests(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            plan = _write_plan(root)
            manifests = root / "manifests"
            stale_namespace = (
                "2026-07-24/closing_briefing/"
                "market-briefing-closing-briefing-stale"
            )
            _write_manifests(
                manifests,
                date_kst="2026-07-24",
                scheduled_namespace=stale_namespace,
                durable_namespace=stale_namespace,
            )

            report = generate_phase15ae_limited_live_rollout_verification_report(
                phase15ae_report_path=plan,
                manifest_dir=manifests,
                output_dir=root / "reports",
                strict_after_rollout=True,
            )

        result = report["target_results"][0]
        self.assertEqual(report["summary"]["overall_status"], "FAIL")
        self.assertFalse(result["scheduled_manifest_found"])
        self.assertFalse(result["durable_manifest_found"])


def _write_plan(root: Path) -> Path:
    path = root / "phase19_verification_input.json"
    write_json_file(
        path,
        {
            "schema_version": "phase19_phase15ae_verification_input.v1",
            "date_kst": "2026-07-27",
            "target_briefing_types": ["closing_briefing"],
            "llm_call_budget_policy": {"target_llm_run_call_budget": 10},
        },
    )
    return path


def _namespace(suffix: str) -> str:
    return (
        "2026-07-27/closing_briefing/"
        f"market-briefing-closing-briefing-{suffix}"
    )


def _write_manifests(
    root: Path,
    *,
    scheduled_namespace: str,
    durable_namespace: str,
    date_kst: str = "2026-07-27",
) -> None:
    scheduled_dir = root / scheduled_namespace
    scheduled_dir.mkdir(parents=True, exist_ok=True)
    write_json_file(
        scheduled_dir / "scheduled_job_run_manifest.json",
        {
            "schema_version": "scheduled_briefing_job_run.v1",
            "briefing_type": "closing_briefing",
            "date_kst": date_kst,
            "completed_at_utc": f"{date_kst}T07:21:00Z",
            "telegram_mode": "live",
            "llm_run_call_budget": 10,
            "status": "completed",
            "durable_output_namespace": scheduled_namespace,
            "steps": [
                {
                    "name": "send_telegram",
                    "status": "sent",
                    "dispatch_decision": "ready_to_send",
                    "api_call_performed": True,
                }
            ],
        },
    )
    durable_dir = root / durable_namespace
    durable_dir.mkdir(parents=True, exist_ok=True)
    write_json_file(
        durable_dir / "durable_output_manifest.json",
        {
            "schema_version": "durable_output_manifest.v1",
            "briefing_type": "closing_briefing",
            "date_kst": date_kst,
            "namespace": durable_namespace,
            "status": "completed",
        },
    )
    write_json_file(
        scheduled_dir / "telegram_send_manifest.json",
        {
            "schema_version": "telegram_send_manifest.v1",
            "briefing_type": "closing_briefing",
            "as_of_kst": f"{date_kst} 16:10",
            "created_at_kst": f"{date_kst} 16:20",
            "send_mode": "live",
            "dispatch_status": "sent",
            "api_call_performed": True,
            "live_send_confirmed": True,
            "attempts": [{"status": "sent"}],
        },
    )


if __name__ == "__main__":
    unittest.main()
