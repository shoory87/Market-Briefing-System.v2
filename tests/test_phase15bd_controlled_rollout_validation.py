from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from market_briefing.jsonio import load_json_file, write_json_file
from tests.test_phase15bd_controlled_rollout import (
    _issue_codes,
    _run_cli,
    _write_evidence,
)


class Phase15BDControlledRolloutValidationTests(unittest.TestCase):
    def test_campaign_without_embedded_closeout_cannot_inherit_pass_summary(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            closeout, campaign, security = _write_evidence(root)
            payload = load_json_file(campaign)
            payload.pop("phase15bb_closeout")
            write_json_file(campaign, payload)
            output_dir = root / "phase15bd"

            code, _ = _run_cli(
                date_kst="2026-07-23",
                closeout=closeout,
                campaign=campaign,
                security=security,
                output_dir=output_dir,
            )
            report = load_json_file(
                output_dir
                / "2026-07-23"
                / "phase15bd_controlled_production_rollout_plan.json"
            )

        self.assertEqual(code, 0)
        self.assertEqual(report["summary"]["overall_status"], "NEEDS_REVIEW")
        self.assertIn("phase15bc_closeout_provenance_missing", _issue_codes(report))

    def test_duplicate_campaign_child_cannot_inherit_pass_summary(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            closeout, campaign, security = _write_evidence(root)
            payload = load_json_file(campaign)
            payload["results"].append(dict(payload["results"][0]))
            write_json_file(campaign, payload)
            output_dir = root / "phase15bd"

            code, _ = _run_cli(
                date_kst="2026-07-23",
                closeout=closeout,
                campaign=campaign,
                security=security,
                output_dir=output_dir,
            )
            report = load_json_file(
                output_dir
                / "2026-07-23"
                / "phase15bd_controlled_production_rollout_plan.json"
            )

        self.assertEqual(code, 0)
        self.assertEqual(report["summary"]["overall_status"], "NEEDS_REVIEW")
        self.assertIn("phase15bc_campaign_not_pass", _issue_codes(report))

    def test_missing_completed_batch_cannot_inherit_pass_summary(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            closeout, campaign, security = _write_evidence(root)
            payload = load_json_file(campaign)
            payload["completed_batch_ids"] = ["batch-1", "batch-2"]
            write_json_file(campaign, payload)
            output_dir = root / "phase15bd"

            code, _ = _run_cli(
                date_kst="2026-07-23",
                closeout=closeout,
                campaign=campaign,
                security=security,
                output_dir=output_dir,
            )
            report = load_json_file(
                output_dir
                / "2026-07-23"
                / "phase15bd_controlled_production_rollout_plan.json"
            )

        self.assertEqual(code, 0)
        self.assertEqual(report["summary"]["overall_status"], "NEEDS_REVIEW")
        self.assertIn("phase15bc_campaign_not_pass", _issue_codes(report))


if __name__ == "__main__":
    unittest.main()
