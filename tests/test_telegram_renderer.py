from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import unittest

from market_briefing.cli import main
from market_briefing.jsonio import load_json_file
from market_briefing.quality_gate import clone_structured_briefing
from market_briefing.renderer.telegram import TelegramRenderError, render_telegram_preview


class TelegramRendererTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]
        self.structured = load_json_file(
            self.root / "samples" / "expected" / "structured_briefing.sample.json"
        )

    def test_renders_expected_telegram_preview(self) -> None:
        expected = (
            self.root / "samples" / "expected" / "telegram_preview.sample.txt"
        ).read_text(encoding="utf-8")

        rendered = render_telegram_preview(self.structured)

        self.assertEqual(rendered.strip(), expected.strip())

    def test_blocks_max_parts_exceeded(self) -> None:
        structured = clone_structured_briefing(self.structured)
        structured["telegram"]["parts"].append("extra")
        structured["telegram"]["parts"].append("extra 2")

        with self.assertRaises(TelegramRenderError):
            render_telegram_preview(structured)

    def test_blocks_internal_labels(self) -> None:
        structured = clone_structured_briefing(self.structured)
        structured["telegram"]["parts"][0] += "\n확인 필요"

        with self.assertRaises(TelegramRenderError):
            render_telegram_preview(structured)

    def test_render_cli_writes_preview(self) -> None:
        with TemporaryDirectory() as temp_dir:
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                code = main(
                    [
                        "render-telegram",
                        "--structured",
                        "samples/expected/structured_briefing.sample.json",
                        "--output-dir",
                        temp_dir,
                    ]
                )
            preview_path = (
                Path(temp_dir)
                / "2026-06-03"
                / "morning_intraday_briefing"
                / "telegram_preview.txt"
            )
            text = preview_path.read_text(encoding="utf-8")

        self.assertEqual(code, 0)
        self.assertIn("[오전장중]", text)


if __name__ == "__main__":
    unittest.main()
