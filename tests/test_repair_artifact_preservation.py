from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NoReturn
import unittest
from unittest.mock import patch

from market_briefing.config import RuntimeConfig
from market_briefing.json_types import JsonObject
from market_briefing.pipeline import run_briefing_pipeline
from market_briefing.pipeline_artifacts import ReviewedBriefingArtifacts
from market_briefing.routing import load_model_routing


class RepairArtifactPreservationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]
        self.runtime = RuntimeConfig.load(
            self.root,
            env_file=self.root / ".env.missing",
        )
        self.routing = load_model_routing(
            self.root / "configs" / "model_routing.example.json"
        )

    def test_initial_artifacts_survive_repair_generation_failure(self) -> None:
        with TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            sample = run_briefing_pipeline(
                project_root=self.root,
                fixture_path=self.root / "fixtures" / "afternoon_sample_input.json",
                runtime=self.runtime,
                routing=self.routing,
                output_dir=temp_root / "sample",
                llm_mode="sample",
            )
            sample_dir = Path(sample["run_dir"])
            analysis_output = _load_json(sample_dir / "analysis_output.json")
            original_analysis = deepcopy(analysis_output)
            artifacts = ReviewedBriefingArtifacts(
                structured_briefing=_load_json(
                    sample_dir / "structured_briefing.json"
                ),
                analyst_memo=_load_json(sample_dir / "analyst_memo.json"),
                final_briefing=_load_json(sample_dir / "final_briefing.json"),
                quality_review=_load_json(sample_dir / "quality_review.json"),
                analyst_review={
                    **_load_json(sample_dir / "analyst_review.json"),
                    "professional_quality_score": 75,
                    "passed": False,
                    "issue_codes": ["weak_core_conclusion"],
                },
                telegram_preview=(sample_dir / "telegram_preview.txt").read_text(
                    encoding="utf-8"
                ),
            )
            output_dir = temp_root / "live"

            with (
                patch(
                    "market_briefing.pipeline.generate_analysis_output",
                    return_value=analysis_output,
                ),
                patch(
                    "market_briefing.pipeline.generate_reviewed_artifacts",
                    return_value=artifacts,
                ),
                patch(
                    "market_briefing.pipeline.generate_regular_analysis_repair",
                    side_effect=_mutate_then_fail,
                ),
            ):
                with self.assertRaisesRegex(RuntimeError, "repair generation failed"):
                    run_briefing_pipeline(
                        project_root=self.root,
                        fixture_path=(
                            self.root / "fixtures" / "afternoon_sample_input.json"
                        ),
                        runtime=self.runtime,
                        routing=self.routing,
                        output_dir=output_dir,
                        llm_mode="live",
                    )

            manifests = list(output_dir.rglob("regular_repair_manifest.json"))
            self.assertEqual(len(manifests), 1)
            run_dir = manifests[0].parent
            manifest = _load_json(manifests[0])

            self.assertEqual(manifest["status"], "failed")
            self.assertEqual(manifest["error_type"], "SimulatedRepairFailure")
            self.assertEqual(
                _load_json(run_dir / "analysis_output.initial.json"),
                original_analysis,
            )
            self.assertEqual(
                _load_json(run_dir / "structured_briefing.initial.json"),
                artifacts.structured_briefing,
            )
            self.assertTrue((run_dir / "telegram_preview.initial.txt").is_file())


def _load_json(path: Path) -> JsonObject:
    return json.loads(path.read_text(encoding="utf-8"))


class SimulatedRepairFailure(RuntimeError):
    pass


def _mutate_then_fail(**kwargs: JsonObject) -> NoReturn:
    analysis_output = kwargs["analysis_output"]
    assert isinstance(analysis_output, dict)
    analyst_take = analysis_output["analyst_take"]
    assert isinstance(analyst_take, dict)
    analyst_take["core_judgment"] = "mutated after initial capture"
    raise SimulatedRepairFailure("repair generation failed")


if __name__ == "__main__":
    unittest.main()
