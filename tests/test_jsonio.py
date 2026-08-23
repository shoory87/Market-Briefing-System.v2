from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from market_briefing.jsonio import load_json_file


class JsonIoTests(unittest.TestCase):
    def test_loads_json_object_written_with_utf8_bom(self) -> None:
        with TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "powershell-evidence.json"
            path.write_text('{"status":"PASS"}', encoding="utf-8-sig")

            payload = load_json_file(path)

        self.assertEqual(payload, {"status": "PASS"})


if __name__ == "__main__":
    unittest.main()
