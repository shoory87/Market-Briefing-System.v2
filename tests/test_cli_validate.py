from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from unittest.mock import patch
import json
import unittest

from market_briefing.cli import main


class CliValidateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]

    def test_validate_writes_run_metadata(self) -> None:
        with TemporaryDirectory() as temp_dir:
            with patch.dict("os.environ", {}, clear=True):
                with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                    code = main(
                        [
                            "validate",
                            "--input",
                            "fixtures/intraday_sample_input.json",
                            "--env-file",
                            ".env.missing",
                            "--output-dir",
                            temp_dir,
                        ]
                    )

            metadata_path = (
                Path(temp_dir)
                / "2026-06-03"
                / "morning_intraday_briefing"
                / "run_metadata.json"
            )
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))

        self.assertEqual(code, 0)
        self.assertEqual(metadata["fixture"]["briefing_type"], "morning_intraday_briefing")
        self.assertEqual(metadata["status"], "dry_run_ready")
        self.assertEqual(metadata["pr_scope"]["llm_call"], "not_in_pr_001")
        self.assertNotIn("TOKEN=", json.dumps(metadata))

    def test_validate_can_require_secrets(self) -> None:
        with TemporaryDirectory() as temp_dir:
            with patch.dict("os.environ", {}, clear=True):
                with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                    code = main(
                        [
                            "validate",
                            "--input",
                            "fixtures/intraday_sample_input.json",
                            "--env-file",
                            ".env.missing",
                            "--output-dir",
                            temp_dir,
                            "--require-secrets",
                            "--no-write-metadata",
                        ]
                    )

        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
