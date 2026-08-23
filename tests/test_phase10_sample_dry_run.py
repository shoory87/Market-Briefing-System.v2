from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from market_briefing.cli import main
from market_briefing.config import RuntimeConfig
from market_briefing.phase10_sample_dry_run import (
    PHASE10_BRIEFING_TYPES,
    REQUIRED_ARTIFACTS,
    generate_phase10_sample_dry_run_report,
)
from market_briefing.routing import load_model_routing


class Phase10SampleDryRunTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]
        self.routing = load_model_routing(
            self.root / "configs" / "model_routing.example.json"
        )
        self.runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.example")

    def test_generates_phase10_json_and_markdown_report(self) -> None:
        with TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            input_dir = temp / "phase9b" / "2026-06-07"
            output_dir = temp / "phase10"
            _write_inputs(input_dir)

            with patch(
                "market_briefing.phase10_sample_dry_run.run_briefing_pipeline",
                side_effect=_fake_pipeline_success,
            ) as runner:
                report = generate_phase10_sample_dry_run_report(
                    project_root=self.root,
                    input_dir=input_dir,
                    output_dir=output_dir,
                    runtime=self.runtime,
                    routing=self.routing,
                )

            report_dir = output_dir / "2026-06-07"
            saved = json.loads(
                (report_dir / "phase10_sample_dry_run_report.json").read_text(
                    encoding="utf-8"
                )
            )
            markdown = (report_dir / "phase10_sample_dry_run_report.md").read_text(
                encoding="utf-8"
            )

        self.assertEqual(report["briefing_count"], 9)
        self.assertTrue(
            all(call.kwargs["llm_mode"] == "sample" for call in runner.call_args_list)
        )
        self.assertEqual(report["summary"]["overall_status"], "PASS")
        self.assertEqual(saved["summary"]["status_counts"]["PASS"], 9)
        self.assertIn("| Briefing | Status | Quality | Professional |", markdown)
        self.assertTrue(all(item["status"] == "PASS" for item in report["results"]))

    def test_missing_input_is_reported_without_stopping_other_runs(self) -> None:
        with TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            input_dir = temp / "phase9b" / "2026-06-07"
            output_dir = temp / "phase10"
            _write_inputs(input_dir, skip={"after_hours_briefing"})

            with patch(
                "market_briefing.phase10_sample_dry_run.run_briefing_pipeline",
                side_effect=_fake_pipeline_success,
            ) as runner:
                report = generate_phase10_sample_dry_run_report(
                    project_root=self.root,
                    input_dir=input_dir,
                    output_dir=output_dir,
                    runtime=self.runtime,
                    routing=self.routing,
                )

        self.assertEqual(runner.call_count, 8)
        self.assertEqual(report["summary"]["overall_status"], "FAIL")
        self.assertEqual(report["summary"]["status_counts"]["FAIL"], 1)
        missing = [
            item for item in report["results"] if item["briefing_type"] == "after_hours_briefing"
        ][0]
        self.assertEqual(missing["error_type"], "missing_input")

    def test_source_gap_classifies_successful_run_as_needs_review(self) -> None:
        with TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            input_dir = temp / "phase9b" / "2026-06-07"
            output_dir = temp / "phase10"
            _write_inputs(input_dir, source_gap=True)

            with patch(
                "market_briefing.phase10_sample_dry_run.run_briefing_pipeline",
                side_effect=_fake_pipeline_success,
            ):
                report = generate_phase10_sample_dry_run_report(
                    project_root=self.root,
                    input_dir=input_dir,
                    output_dir=output_dir,
                    runtime=self.runtime,
                    routing=self.routing,
                )

        self.assertEqual(report["summary"]["overall_status"], "NEEDS_REVIEW")
        self.assertEqual(report["summary"]["status_counts"]["NEEDS_REVIEW"], 9)
        self.assertTrue(report["results"][0]["phase11_required"])

    def test_licensed_required_does_not_make_phase10_need_review(self) -> None:
        with TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            input_dir = temp / "phase9b" / "2026-06-07"
            output_dir = temp / "phase10"
            _write_inputs(input_dir, licensed_required=True)

            with patch(
                "market_briefing.phase10_sample_dry_run.run_briefing_pipeline",
                side_effect=_fake_pipeline_success,
            ):
                report = generate_phase10_sample_dry_run_report(
                    project_root=self.root,
                    input_dir=input_dir,
                    output_dir=output_dir,
                    runtime=self.runtime,
                    routing=self.routing,
                )

        self.assertEqual(report["summary"]["overall_status"], "PASS")
        self.assertEqual(report["summary"]["phase11_required_count"], 0)
        self.assertEqual(report["results"][0]["source_gap_codes"], [])
        self.assertEqual(
            report["results"][0]["source_status_counts"]["licensed_required"],
            1,
        )

    def test_phase10_cli_reports_paths_and_uses_nonzero_only_for_fail(self) -> None:
        fake_report = {
            "briefing_count": 9,
            "report_dir": "outputs/phase10_sample_dry_run/2026-06-07",
            "summary": {
                "overall_status": "NEEDS_REVIEW",
                "status_counts": {"PASS": 7, "NEEDS_REVIEW": 2, "FAIL": 0},
                "success_count": 9,
                "phase11_required_count": 2,
            },
        }

        with patch(
            "market_briefing.cli_handlers_reports.generate_phase10_sample_dry_run_report",
            return_value=fake_report,
        ):
            with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
                code = main(["phase10-sample-dry-run"])

        self.assertEqual(code, 0)
        self.assertIn("overall_status: NEEDS_REVIEW", stdout.getvalue())
        self.assertIn("phase10_sample_dry_run_report.json", stdout.getvalue())


def _write_inputs(
    input_dir: Path,
    *,
    skip: set[str] | None = None,
    source_gap: bool = False,
    licensed_required: bool = False,
) -> None:
    skip = skip or set()
    for briefing_type in PHASE10_BRIEFING_TYPES:
        if briefing_type in skip:
            continue
        path = input_dir / briefing_type / "briefing_input.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        if licensed_required:
            source_health = {
                "licensed_news_feeds": {
                    "status": "licensed_required",
                    "source_tier": "A",
                }
            }
            status_counts = {"licensed_required": 1}
        else:
            source_health = {
                "mock_source": {
                    "status": "planned" if source_gap else "collected",
                    "source_tier": "S",
                }
            }
            status_counts = {"planned" if source_gap else "collected": 1}
        payload = {
            "fixture_id": f"phase10_test_{briefing_type}",
            "as_of_kst": "2026-06-07 07:50",
            "briefing_type": briefing_type,
            "timezone": "Asia/Seoul",
            "delivery_schedule": {
                "data_cutoff_kst": "2026-06-07 07:50",
                "cutoff_rule": "send_at_kst - 10m",
            },
            "raw_data": {
                "events": [],
                "market_snapshot": {"records": []},
                "liquidity_snapshot": {"records": []},
                "macro_snapshot": {"records": []},
                "after_hours_snapshot": {"records": []},
            },
            "analysis_input": {},
            "expected_evidence_pack": {},
            "source_health": source_health,
            "collection_summary": {"status_counts": status_counts},
        }
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def _fake_pipeline_success(**kwargs: object) -> dict[str, object]:
    fixture_path = Path(str(kwargs["fixture_path"]))
    output_dir = Path(str(kwargs["output_dir"]))
    briefing_type = fixture_path.parent.name
    run_dir = output_dir / "2026-06-07" / briefing_type
    run_dir.mkdir(parents=True, exist_ok=True)
    for artifact in REQUIRED_ARTIFACTS:
        path = run_dir / artifact
        if artifact == "quality_review.json":
            path.write_text(
                json.dumps(
                    {
                        "quality_score": 95,
                        "status": "auto_send_possible",
                        "delivery_decision": "send",
                        "block_issues": [],
                        "warn_issues": [],
                        "professional_quality": {
                            "score": 92,
                            "passed": True,
                            "issue_codes": [],
                        },
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
        elif artifact == "final_briefing.json":
            path.write_text(
                json.dumps({"parts": ["sample final briefing"]}, ensure_ascii=False),
                encoding="utf-8",
            )
        elif artifact == "event_clusters.json":
            path.write_text(
                json.dumps({"clusters": []}, ensure_ascii=False),
                encoding="utf-8",
            )
        elif artifact.endswith(".json"):
            path.write_text("{}", encoding="utf-8")
        else:
            path.write_text("sample final briefing", encoding="utf-8")
    return {
        "run_dir": str(run_dir),
        "briefing_type": briefing_type,
        "quality_score": 95,
        "professional_quality_score": 92,
        "quality_status": "auto_send_possible",
        "delivery_decision": "send",
        "telegram_parts": 1,
    }


if __name__ == "__main__":
    unittest.main()
