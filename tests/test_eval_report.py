from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import unittest

from market_briefing.cli import main
from market_briefing.eval_report import generate_eval_report


class EvalReportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]

    def test_generates_all_quality_case_results(self) -> None:
        with TemporaryDirectory() as temp_dir:
            report = generate_eval_report(self.root, Path(temp_dir))
            report_path = Path(temp_dir) / "eval_report.json"
            md_path = Path(temp_dir) / "eval_report.md"

            saved = json.loads(report_path.read_text(encoding="utf-8"))
            md_exists = md_path.exists()

        self.assertEqual(report["case_count"], 70)
        self.assertEqual(report["failed"], 0)
        self.assertEqual(saved["passed"], 70)
        self.assertTrue(md_exists)

    def test_eval_report_cli(self) -> None:
        with TemporaryDirectory() as temp_dir:
            with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
                code = main(["eval-report", "--output-dir", temp_dir])

        self.assertEqual(code, 0)
        self.assertIn("passed: 70/70", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
