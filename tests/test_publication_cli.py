from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import tempfile
import unittest

from market_briefing.cli import main
from market_briefing.jsonio import write_json_file
from tests.test_publication_builder import NAMESPACE, _approved_payloads


class PublicationCliTests(unittest.TestCase):
    def test_local_build_generates_html_without_external_publish(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            output = root / "output"
            source.mkdir()
            for filename, payload in _approved_payloads().items():
                write_json_file(source / filename, payload)
            stdout = StringIO()

            with redirect_stdout(stdout):
                code = main(
                    [
                        "publication-build",
                        "--input-dir",
                        str(source),
                        "--namespace",
                        NAMESPACE,
                        "--output-dir",
                        str(output),
                    ]
                )

            generated = tuple(output.rglob("publication_manifest.json"))

        self.assertEqual(code, 0)
        self.assertEqual(len(generated), 1)
        self.assertIn("status: QA_PASS", stdout.getvalue())
        self.assertIn("report_html", stdout.getvalue())
        self.assertNotIn("Telegram용 최종 요약", stdout.getvalue())

    def test_missing_local_input_returns_fixed_error_without_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "private-source"
            stderr = StringIO()

            with redirect_stderr(stderr):
                code = main(
                    [
                        "publication-build",
                        "--input-dir",
                        str(missing),
                        "--namespace",
                        NAMESPACE,
                        "--output-dir",
                        str(Path(tmp) / "output"),
                    ]
                )

        self.assertEqual(code, 2)
        self.assertIn("missing_publication_artifact", stderr.getvalue())
        self.assertNotIn(str(missing), stderr.getvalue())

    def test_gcs_command_requires_only_build_inputs(self) -> None:
        stdout = StringIO()
        with self.assertRaises(SystemExit) as captured:
            with redirect_stdout(stdout):
                main(["publication-build-gcs", "--help"])

        self.assertEqual(captured.exception.code, 0)
        help_text = stdout.getvalue()
        self.assertIn("--bucket", help_text)
        self.assertIn("--source-prefix", help_text)
        self.assertIn("--publication-prefix", help_text)
        self.assertNotIn("--publish", help_text)
        self.assertNotIn("--post", help_text)
        self.assertNotIn("--telegram", help_text)


if __name__ == "__main__":
    unittest.main()
