from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

from market_briefing.config import ConfigError, RuntimeConfig, parse_env_text


class ConfigTests(unittest.TestCase):
    def test_parse_env_text_skips_comments_and_unquotes_values(self) -> None:
        parsed = parse_env_text(
            """
            # comment
            APP_ENV=local
            QUOTED="hello"
            EMPTY=
            """
        )

        self.assertEqual(parsed["APP_ENV"], "local")
        self.assertEqual(parsed["QUOTED"], "hello")
        self.assertEqual(parsed["EMPTY"], "")

    def test_runtime_config_uses_example_defaults_without_secrets(self) -> None:
        root = Path(__file__).resolve().parents[1]
        with patch.dict("os.environ", {}, clear=True):
            config = RuntimeConfig.load(root, env_file=root / ".env.missing")

        self.assertEqual(config.timezone, "Asia/Seoul")
        self.assertTrue(str(config.output_dir).endswith("outputs"))
        self.assertEqual(config.secret_status()["GITHUB_MODELS_TOKEN"], "missing")
        self.assertEqual(config.secret_status()["GEMINI_API_KEY"], "missing")

    def test_runtime_config_loads_local_env_without_printing_secret_values(self) -> None:
        root = Path(__file__).resolve().parents[1]
        with TemporaryDirectory() as temp_dir:
            env_path = Path(temp_dir) / ".env"
            env_path.write_text(
                "GITHUB_MODELS_TOKEN=github-secret\n"
                "GEMINI_API_KEY=gemini-secret\n"
                "LLM_RUN_CALL_BUDGET=2\n",
                encoding="utf-8",
            )

            with patch.dict("os.environ", {}, clear=True):
                config = RuntimeConfig.load(root, env_file=env_path)

        public = config.public_dict()
        self.assertEqual(public["secret_status"]["GITHUB_MODELS_TOKEN"], "present")
        self.assertEqual(public["llm_run_call_budget"], 2)
        self.assertNotIn("github-secret", str(public))

    def test_runtime_config_rejects_negative_llm_budget_values(self) -> None:
        root = Path(__file__).resolve().parents[1]
        with TemporaryDirectory() as temp_dir:
            env_path = Path(temp_dir) / ".env"
            env_path.write_text("LLM_RUN_CALL_BUDGET=-1\n", encoding="utf-8")

            with patch.dict("os.environ", {}, clear=True):
                with self.assertRaises(ConfigError) as raised:
                    RuntimeConfig.load(root, env_file=env_path)

        self.assertIn("LLM_RUN_CALL_BUDGET must be a non-negative integer", str(raised.exception))

    def test_runtime_config_rejects_negative_daily_budget_values(self) -> None:
        root = Path(__file__).resolve().parents[1]
        with TemporaryDirectory() as temp_dir:
            env_path = Path(temp_dir) / ".env"
            env_path.write_text("LLM_DAILY_BUDGET_LIMIT=-1\n", encoding="utf-8")

            with patch.dict("os.environ", {}, clear=True):
                with self.assertRaises(ConfigError) as raised:
                    RuntimeConfig.load(root, env_file=env_path)

        self.assertIn("LLM_DAILY_BUDGET_LIMIT must be a non-negative integer", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
