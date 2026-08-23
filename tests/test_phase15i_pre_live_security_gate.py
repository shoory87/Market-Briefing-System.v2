from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
import unittest
from unittest.mock import patch

from market_briefing.cli import main
from market_briefing.jsonio import load_json_file, write_json_file
from market_briefing.phase15i_pre_live_security_gate import (
    generate_phase15i_pre_live_security_gate_report,
)


class Phase15IPreLiveSecurityGateTests(unittest.TestCase):
    def test_passes_when_gitignore_secret_scan_and_phase15h_are_clean(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_gitignore(root)
            (root / "docs").mkdir()
            (root / "docs" / "note.md").write_text("safe documentation\n", encoding="utf-8")
            phase15h_report = _write_phase15h_report(root, overall_status="PASS", strict=True)

            report = generate_phase15i_pre_live_security_gate_report(
                project_root=root,
                phase15h_report_path=phase15h_report,
                output_dir=root / "phase15i",
            )
            saved = load_json_file(
                root / "phase15i" / "2026-06-14" / "phase15i_pre_live_security_gate_report.json"
            )

        self.assertEqual(report["summary"]["overall_status"], "PASS")
        self.assertTrue(report["summary"]["broad_live_ready"])
        self.assertEqual(report["summary"]["secret_finding_count"], 0)
        self.assertEqual(saved["schema_version"], "phase15i_pre_live_security_gate.v1")

    def test_phase15h_pre_window_report_keeps_live_transition_in_review(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_gitignore(root)
            phase15h_report = _write_phase15h_report(
                root,
                overall_status="NEEDS_REVIEW",
                strict=False,
            )

            report = generate_phase15i_pre_live_security_gate_report(
                project_root=root,
                phase15h_report_path=phase15h_report,
                output_dir=root / "phase15i",
            )

        self.assertEqual(report["summary"]["overall_status"], "NEEDS_REVIEW")
        self.assertFalse(report["summary"]["broad_live_ready"])
        phase15h_check = _check(report, "phase15h_strict_pass_required")
        self.assertEqual(phase15h_check["status"], "NEEDS_REVIEW")
        self.assertIn("phase15h_not_strict", _issue_codes(phase15h_check))

    def test_secret_pattern_detection_fails_without_exposing_secret_value(self) -> None:
        fake_token = _fake_telegram_token()
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_gitignore(root)
            (root / "docs").mkdir()
            (root / "docs" / "leak.md").write_text(
                f"Do not commit TELEGRAM_BOT_TOKEN={fake_token}\n",
                encoding="utf-8",
            )
            phase15h_report = _write_phase15h_report(root, overall_status="PASS", strict=True)

            report = generate_phase15i_pre_live_security_gate_report(
                project_root=root,
                phase15h_report_path=phase15h_report,
                output_dir=root / "phase15i",
            )

        self.assertEqual(report["summary"]["overall_status"], "FAIL")
        self.assertEqual(report["summary"]["secret_finding_count"], 1)
        scan_check = _check(report, "repository_secret_pattern_scan")
        finding = scan_check["findings"][0]
        self.assertEqual(finding["category"], "telegram_bot_token")
        self.assertNotIn(fake_token, str(report))
        self.assertIn("***", finding["redacted"])

    def test_env_files_are_excluded_from_secret_scan(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_gitignore(root)
            (root / ".env").write_text(
                f"TELEGRAM_BOT_TOKEN={_fake_telegram_token()}\n",
                encoding="utf-8",
            )
            phase15h_report = _write_phase15h_report(root, overall_status="PASS", strict=True)

            report = generate_phase15i_pre_live_security_gate_report(
                project_root=root,
                phase15h_report_path=phase15h_report,
                output_dir=root / "phase15i",
            )

        self.assertEqual(report["summary"]["overall_status"], "PASS")
        self.assertEqual(report["summary"]["secret_finding_count"], 0)

    def test_missing_dockerignore_sensitive_patterns_fail_gate(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_gitignore(root)
            (root / ".dockerignore").unlink()
            phase15h_report = _write_phase15h_report(root, overall_status="PASS", strict=True)

            report = generate_phase15i_pre_live_security_gate_report(
                project_root=root,
                phase15h_report_path=phase15h_report,
                output_dir=root / "phase15i",
            )

        self.assertEqual(report["summary"]["overall_status"], "FAIL")
        dockerignore_check = _check(report, "dockerignore_sensitive_paths")
        self.assertEqual(dockerignore_check["status"], "FAIL")
        self.assertIn("missing_dockerignore", _issue_codes(dockerignore_check))

    def test_missing_gcloudignore_sensitive_patterns_fail_gate(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_gitignore(root)
            (root / ".gcloudignore").unlink()
            phase15h_report = _write_phase15h_report(root, overall_status="PASS", strict=True)

            report = generate_phase15i_pre_live_security_gate_report(
                project_root=root,
                phase15h_report_path=phase15h_report,
                output_dir=root / "phase15i",
            )

        self.assertEqual(report["summary"]["overall_status"], "FAIL")
        gcloudignore_check = _check(report, "gcloudignore_sensitive_paths")
        self.assertEqual(gcloudignore_check["status"], "FAIL")
        self.assertIn("missing_gcloudignore", _issue_codes(gcloudignore_check))

    def test_operator_key_note_must_be_excluded_from_all_build_boundaries(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_gitignore(root)
            gitignore = root / ".gitignore"
            gitignore.write_text(
                gitignore.read_text(encoding="utf-8").replace("필수 키.txt\n", ""),
                encoding="utf-8",
            )
            phase15h_report = _write_phase15h_report(root, overall_status="PASS", strict=True)

            report = generate_phase15i_pre_live_security_gate_report(
                project_root=root,
                phase15h_report_path=phase15h_report,
                output_dir=root / "phase15i",
            )

        gitignore_check = _check(report, "gitignore_sensitive_paths")
        self.assertEqual(gitignore_check["status"], "FAIL")
        self.assertIn("필수 키.txt", gitignore_check["missing_patterns"])

    def test_oauth_credentials_must_be_excluded_from_all_build_boundaries(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_gitignore(root)
            for filename in (".gitignore", ".dockerignore", ".gcloudignore"):
                path = root / filename
                path.write_text(
                    path.read_text(encoding="utf-8").replace(
                        "*oauth_credentials*.json\n",
                        "",
                    ),
                    encoding="utf-8",
                )
            phase15h_report = _write_phase15h_report(
                root,
                overall_status="PASS",
                strict=True,
            )

            report = generate_phase15i_pre_live_security_gate_report(
                project_root=root,
                phase15h_report_path=phase15h_report,
                output_dir=root / "phase15i",
            )

        for check_name in (
            "gitignore_sensitive_paths",
            "dockerignore_sensitive_paths",
            "gcloudignore_sensitive_paths",
        ):
            ignore_check = _check(report, check_name)
            self.assertEqual(ignore_check["status"], "FAIL")
            self.assertIn(
                "*oauth_credentials*.json",
                ignore_check["missing_patterns"],
            )

    def test_sensitive_negation_after_exclusion_fails_gate(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_gitignore(root)
            with (root / ".gcloudignore").open("a", encoding="utf-8") as stream:
                stream.write("!.env\n")
            phase15h_report = _write_phase15h_report(root, overall_status="PASS", strict=True)

            report = generate_phase15i_pre_live_security_gate_report(
                project_root=root,
                phase15h_report_path=phase15h_report,
                output_dir=root / "phase15i",
            )

        gcloudignore_check = _check(report, "gcloudignore_sensitive_paths")
        self.assertEqual(gcloudignore_check["status"], "FAIL")
        self.assertEqual(gcloudignore_check["unsafe_negations"], ["!.env"])
        self.assertIn("unsafe_gcloudignore_negation", _issue_codes(gcloudignore_check))

    def test_phase15i_cli_reports_security_gate_summary(self) -> None:
        fake_report = {
            "artifacts": {
                "report_json": (
                    "outputs/phase15i_pre_live_security_gate/2026-06-14/"
                    "phase15i_pre_live_security_gate_report.json"
                ),
            },
            "summary": {
                "overall_status": "NEEDS_REVIEW",
                "status_counts": {"PASS": 2, "NEEDS_REVIEW": 1, "FAIL": 0},
                "secret_finding_count": 0,
                "broad_live_ready": False,
            },
            "gcp_execution": False,
            "telegram_api_execution": False,
        }

        with patch(
            "market_briefing.cli_handlers_phase15e_l.generate_phase15i_pre_live_security_gate_report",
            return_value=fake_report,
        ):
            with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
                code = main(["phase15i-pre-live-security-gate"])

        self.assertEqual(code, 0)
        self.assertIn("phase15i_pre_live_security_gate_report.json", stdout.getvalue())
        self.assertIn("overall_status: NEEDS_REVIEW", stdout.getvalue())
        self.assertIn("secret_finding_count: 0", stdout.getvalue())
        self.assertIn("broad_live_ready: False", stdout.getvalue())


def _write_gitignore(root: Path) -> None:
    patterns = [
        ".env",
        ".env.*",
        "outputs/",
        "*.key",
        "*.secret",
        "*service-account*.json",
        "*oauth_credentials*.json",
        "필수 키.txt",
    ]
    (root / ".gitignore").write_text(
        "\n".join(patterns) + "\n",
        encoding="utf-8",
    )
    (root / ".dockerignore").write_text(
        "\n".join(pattern if pattern != "outputs/" else "outputs" for pattern in patterns)
        + "\n",
        encoding="utf-8",
    )
    (root / ".gcloudignore").write_text(
        "\n".join([*patterns, "필수 키.txt"]) + "\n",
        encoding="utf-8",
    )


def _write_phase15h_report(
    root: Path,
    *,
    overall_status: str,
    strict: bool,
    telegram_calls: int = 0,
) -> Path:
    path = root / "phase15h_report.json"
    write_json_file(
        path,
        {
            "schema_version": "phase15h_first_window_verification.v1",
            "date_kst": "2026-06-14",
            "strict_after_window": strict,
            "summary": {
                "overall_status": overall_status,
                "telegram_api_call_performed_count": telegram_calls,
            },
        },
    )
    return path


def _fake_telegram_token() -> str:
    return "1234567890:" + "ABCDEFGHIJKLMNOPQRSTUVWXYZ" + "abcdefghi0123456789"


def _check(report: dict[str, Any], name: str) -> dict[str, Any]:
    return next(check for check in report["checks"] if check["name"] == name)


def _issue_codes(check: dict[str, Any]) -> set[str]:
    return {issue["category"] for issue in check["issues"]}
