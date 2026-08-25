from __future__ import annotations

import json
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from market_briefing.cli import main
from market_briefing.config import RuntimeConfig
from market_briefing.jsonio import load_json_file
from market_briefing.telegram_sender import (
    TelegramApiResult,
    send_telegram_from_run_dir,
)
from tests.telegram_sender_test_support import (
    TelegramSendCall,
    TelegramSenderTestCase,
    fixed_sender,
    write_env,
    write_run_dir,
)


class TelegramSenderPolicyTests(TelegramSenderTestCase):
    def test_repair_then_send_is_not_live_ready(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            run_dir = Path(temp_dir) / "run"
            write_run_dir(run_dir, delivery_decision="repair_then_send")
            runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.example")

            # When
            result = send_telegram_from_run_dir(run_dir=run_dir, runtime=runtime)

        # Then
        self.assertEqual(result.manifest["dispatch_decision"], "repair_required")
        self.assertEqual(result.manifest["dispatch_status"], "blocked")

    def test_blocked_live_send_is_not_confirmed_even_with_operator_flag(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            run_dir = Path(temp_dir) / "run"
            write_run_dir(run_dir, delivery_decision="repair_then_send")
            runtime = RuntimeConfig.load(
                self.root, env_file=write_env(Path(temp_dir), telegram=True)
            )
            calls: list[TelegramSendCall] = []

            # When
            result = send_telegram_from_run_dir(
                run_dir=run_dir,
                runtime=runtime,
                mode="live",
                confirm_live_send=True,
                send_message=fixed_sender(TelegramApiResult(status="sent"), calls),
            )

        # Then
        self.assertEqual(calls, [])
        self.assertEqual(result.manifest["dispatch_status"], "blocked")
        self.assertFalse(result.manifest["api_call_performed"])
        self.assertFalse(result.manifest["live_send_confirmed"])

    def test_max_parts_exceeded_is_repair_required(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            run_dir = Path(temp_dir) / "run"
            write_run_dir(
                run_dir, parts=["1부입니다.", "2부입니다.", "3부입니다.", "4부입니다."]
            )
            runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.example")

            # When
            result = send_telegram_from_run_dir(run_dir=run_dir, runtime=runtime)

        # Then
        self.assertEqual(result.manifest["dispatch_decision"], "repair_required")

    def test_after_hours_without_trigger_is_do_not_send(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            run_dir = Path(temp_dir) / "run"
            write_run_dir(
                run_dir, briefing_type="after_hours_briefing", after_hours_trigger=""
            )
            runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.example")

            # When
            result = send_telegram_from_run_dir(run_dir=run_dir, runtime=runtime)

        # Then
        self.assertEqual(result.manifest["dispatch_decision"], "do_not_send")
        self.assertFalse(result.manifest["api_call_performed"])

    def test_after_hours_quality_gate_do_not_send_is_skipped(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            run_dir = Path(temp_dir) / "run"
            write_run_dir(
                run_dir,
                briefing_type="after_hours_briefing",
                delivery_decision="do_not_send",
            )
            runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.example")

            # When
            result = send_telegram_from_run_dir(run_dir=run_dir, runtime=runtime)

        # Then
        self.assertEqual(result.manifest["dispatch_decision"], "do_not_send")
        self.assertEqual(result.manifest["dispatch_status"], "skipped")
        self.assertEqual(result.manifest["error_summary"], [])

    def test_existing_sent_manifest_blocks_duplicate_live_send(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            run_dir = Path(temp_dir) / "run"
            runtime = RuntimeConfig.load(
                self.root,
                env_file=write_env(Path(temp_dir), telegram=True),
            )
            write_run_dir(run_dir)
            first = send_telegram_from_run_dir(run_dir=run_dir, runtime=runtime)
            first.manifest["dispatch_status"] = "sent"
            manifest_path = run_dir / "telegram_send_manifest.json"
            _ = manifest_path.write_text(
                json.dumps(first.manifest, ensure_ascii=False),
                encoding="utf-8",
            )
            terminal_bytes = manifest_path.read_bytes()
            calls: list[TelegramSendCall] = []

            # When
            result = send_telegram_from_run_dir(
                run_dir=run_dir,
                runtime=runtime,
                mode="live",
                confirm_live_send=True,
                send_message=fixed_sender(TelegramApiResult(status="sent"), calls),
            )
            manifest_after = manifest_path.read_bytes()

        # Then
        self.assertEqual(result.manifest["dispatch_status"], "sent")
        self.assertEqual(calls, [])
        self.assertEqual(manifest_after, terminal_bytes)

    def test_send_telegram_cli_writes_manifest(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            run_dir = Path(temp_dir) / "run"
            write_run_dir(run_dir)

            # When
            with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
                code = main(
                    [
                        "send-telegram",
                        "--run-dir",
                        str(run_dir),
                        "--mode",
                        "dry_run",
                        "--env-file",
                        ".env.example",
                    ]
                )
            manifest = load_json_file(run_dir / "telegram_send_manifest.json")

        # Then
        self.assertEqual(code, 0)
        self.assertIn("dispatch_decision: ready_to_send", stdout.getvalue())
        self.assertEqual(manifest["dispatch_status"], "ready")
