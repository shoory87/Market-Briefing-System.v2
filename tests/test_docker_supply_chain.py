from __future__ import annotations

import re
from pathlib import Path
import unittest


ROOT = Path(__file__).parents[1]
DOCKERFILES = (ROOT / "Dockerfile", ROOT / "Dockerfile.publisher")
PINNED_FROM = re.compile(
    r"^FROM [^\s@]+:[^\s@]+@sha256:[0-9a-f]{64}(?: AS [A-Za-z0-9_.-]+)?$",
)
PYTHON_FROM = (
    "FROM python:3.11.16-slim@"
    "sha256:ff05d1a05204fb9f7444c435db8e8ec104e587a413280dc9ffc27a4797554182"
)
UV_FROM = (
    "FROM ghcr.io/astral-sh/uv:0.12.5@"
    "sha256:db2d5999728c5837e1bf9ba278ee6b05cef1e95e82a20e27b0c915cb4478b9d7 AS uv"
)
PLAYWRIGHT_FROM = (
    "FROM mcr.microsoft.com/playwright/python:v1.62.0-noble@"
    "sha256:51d31fdfacb0cff99a1a724152e34ae408d2bd4e7da310ff157450f49261cc59"
)


class DockerSupplyChainTests(unittest.TestCase):
    def test_from_images_use_readable_tags_and_digests(self) -> None:
        for dockerfile in DOCKERFILES:
            with self.subTest(dockerfile=dockerfile.name):
                from_lines = [
                    line for line in dockerfile.read_text(encoding="utf-8").splitlines()
                    if line.startswith("FROM ")
                ]
                runtime_from = (
                    PLAYWRIGHT_FROM
                    if dockerfile.name == "Dockerfile.publisher"
                    else PYTHON_FROM
                )
                self.assertEqual(from_lines, [UV_FROM, runtime_from])
                for from_line in from_lines:
                    self.assertRegex(from_line, PINNED_FROM)

    def test_lockfile_is_copied_before_frozen_non_editable_sync(self) -> None:
        for dockerfile in DOCKERFILES:
            with self.subTest(dockerfile=dockerfile.name):
                content = dockerfile.read_text(encoding="utf-8")
                copy_position = content.find("COPY pyproject.toml uv.lock ")
                sync_position = content.find("uv sync --frozen --no-editable --no-dev")
                self.assertGreaterEqual(copy_position, 0)
                self.assertGreaterEqual(sync_position, 0)
                self.assertLess(copy_position, sync_position)
                self.assertIn("UV_PROJECT_ENVIRONMENT=/opt/venv", content)
                self.assertIn('PATH="/opt/venv/bin:$PATH"', content)

    def test_uv_toolchain_is_pinned_to_0_12_5(self) -> None:
        for dockerfile in DOCKERFILES:
            with self.subTest(dockerfile=dockerfile.name):
                content = dockerfile.read_text(encoding="utf-8")
                self.assertIn(UV_FROM, content)
                self.assertNotIn("pip install --upgrade pip", content)

    def test_publisher_uses_pinned_browser_image_without_mutable_install(self) -> None:
        content = (ROOT / "Dockerfile.publisher").read_text(encoding="utf-8")

        self.assertIn(PLAYWRIGHT_FROM, content)
        self.assertIn(
            "uv sync --frozen --no-editable --no-dev --extra publication-pdf",
            content,
        )
        self.assertNotIn("playwright install", content)


if __name__ == "__main__":
    unittest.main()
