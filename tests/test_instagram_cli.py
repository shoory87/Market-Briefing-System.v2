from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from market_briefing.cli import main
from tests.test_instagram_worker import (
    DeterministicImageEngine,
    _base_objects,
)
from market_briefing.renderer.instagram import InstagramImageError


class FailingImageEngine:
    def render(self, html: str, width: int, height: int):
        del html, width, height
        raise InstagramImageError("instagram_engine_unavailable")


class InstagramCliTests(unittest.TestCase):
    def test_local_command_builds_review_package_without_posting(self) -> None:
        objects, prefix = _base_objects()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for key, payload in objects.items():
                path = root.joinpath(*key.split("/"))
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(payload)
            stdout = StringIO()
            with (
                patch(
                    "market_briefing.cli_handlers_instagram."
                    "PlaywrightInstagramImageEngine",
                    return_value=DeterministicImageEngine(),
                ),
                redirect_stdout(stdout),
            ):
                code = main(
                    [
                        "instagram-build",
                        "--store-dir",
                        str(root),
                        "--publication-prefix",
                        prefix,
                    ]
                )
            manifests = tuple(root.rglob("instagram_manifest.json"))

        self.assertEqual(code, 0)
        self.assertEqual(len(manifests), 1)
        self.assertIn("status: QA_PASS", stdout.getvalue())
        self.assertIn("card_png: 12", stdout.getvalue())
        self.assertNotIn("post", stdout.getvalue().lower())

    def test_missing_local_base_returns_fixed_error_without_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            stderr = StringIO()
            with redirect_stderr(stderr):
                code = main(
                    [
                        "instagram-build",
                        "--store-dir",
                        str(root),
                        "--publication-prefix",
                        "publications/2026-08-03/weekly_strategy_report/run/hash",
                    ]
                )

        self.assertEqual(code, 2)
        self.assertIn("missing_publication_artifact", stderr.getvalue())
        self.assertNotIn(str(root), stderr.getvalue())

    def test_gcs_help_has_no_post_publish_or_credentials(self) -> None:
        stdout = StringIO()
        with self.assertRaises(SystemExit) as captured:
            with redirect_stdout(stdout):
                main(["instagram-build-gcs", "--help"])

        self.assertEqual(captured.exception.code, 0)
        help_text = stdout.getvalue().lower()
        self.assertIn("--bucket", help_text)
        self.assertIn("--publication-prefix", help_text)
        self.assertNotIn("--post", help_text)
        self.assertNotIn("--publish", help_text)
        self.assertNotIn("--token", help_text)
        self.assertNotIn("--telegram", help_text)

    def test_renderer_failure_returns_fixed_cli_error(self) -> None:
        objects, prefix = _base_objects()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for key, payload in objects.items():
                path = root.joinpath(*key.split("/"))
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(payload)
            stderr = StringIO()
            with (
                patch(
                    "market_briefing.cli_handlers_instagram."
                    "PlaywrightInstagramImageEngine",
                    return_value=FailingImageEngine(),
                ),
                redirect_stderr(stderr),
            ):
                code = main(
                    [
                        "instagram-build",
                        "--store-dir",
                        str(root),
                        "--publication-prefix",
                        prefix,
                    ]
                )

        self.assertEqual(code, 2)
        self.assertEqual(
            stderr.getvalue().strip(),
            "error: instagram_engine_unavailable",
        )


if __name__ == "__main__":
    unittest.main()
