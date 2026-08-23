from __future__ import annotations

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

from market_briefing.cli import main
from tests.test_youtube_worker import _base_objects


class YouTubeCliTests(unittest.TestCase):
    def test_local_command_builds_review_package(self) -> None:
        objects, prefix = _base_objects()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for key, payload in objects.items():
                path = root.joinpath(*key.split("/"))
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(payload)
            stdout = StringIO()
            with redirect_stdout(stdout):
                code = main(
                    [
                        "youtube-build",
                        "--store-dir",
                        str(root),
                        "--publication-prefix",
                        prefix,
                    ]
                )
            manifests = tuple(root.rglob("youtube_manifest.json"))

        self.assertEqual(code, 0)
        self.assertEqual(len(manifests), 1)
        self.assertIn("status: QA_PASS", stdout.getvalue())
        self.assertIn("youtube_prefix: ", stdout.getvalue())
        self.assertIn("assets: 5", stdout.getvalue())

    def test_gcs_command_uses_ambient_credentials(self) -> None:
        manifest = SimpleNamespace(
            status="QA_PASS",
            immutable_prefix="publications/run/youtube/package",
            assets=(),
        )
        reader = object()
        writer = object()
        with (
            patch(
                "market_briefing.cli_handlers_youtube."
                "GcsPublicationArtifactReader.from_default_credentials",
                return_value=reader,
            ) as reader_factory,
            patch(
                "market_briefing.cli_handlers_youtube."
                "GcsPublicationArtifactWriter.from_default_credentials",
                return_value=writer,
            ) as writer_factory,
            patch(
                "market_briefing.cli_handlers_youtube."
                "build_youtube_publication",
                return_value=manifest,
            ) as build,
            redirect_stdout(StringIO()),
        ):
            code = main(
                [
                    "youtube-build-gcs",
                    "--bucket",
                    "publication-bucket",
                    "--publication-prefix",
                    "publications/run",
                ]
            )

        self.assertEqual(code, 0)
        reader_factory.assert_called_once_with("publication-bucket")
        writer_factory.assert_called_once_with("publication-bucket")
        request, services = build.call_args.args
        self.assertEqual(request.publication_prefix, "publications/run")
        self.assertIs(services.reader, reader)
        self.assertIs(services.writer, writer)
        self.assertIs(services.existing_reader, reader)

    def test_help_has_no_external_action_or_credential_options(self) -> None:
        for command in ("youtube-build", "youtube-build-gcs"):
            stdout = StringIO()
            with self.subTest(command=command):
                with self.assertRaises(SystemExit) as captured:
                    with redirect_stdout(stdout):
                        main([command, "--help"])

                self.assertEqual(captured.exception.code, 0)
                help_text = stdout.getvalue().lower()
                self.assertIn("--publication-prefix", help_text)
                for forbidden in (
                    "--upload",
                    "--publish",
                    "--post",
                    "--schedule",
                    "--oauth",
                    "--token",
                    "--api-key",
                    "--telegram",
                    "--project-id",
                ):
                    self.assertNotIn(forbidden, help_text)


if __name__ == "__main__":
    unittest.main()
