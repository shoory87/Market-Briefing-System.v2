from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .errors import MarketBriefingError
from .jsonio import JsonFileError, load_json_file, write_json_file
from .phase15i_ignore_checks import build_sensitive_ignore_checks
from .phase15i_rendering import render_phase15i_report


PHASE15I_REPORT_SCHEMA_VERSION = "phase15i_pre_live_security_gate.v1"
PHASE15I_DEFAULT_OUTPUT_DIR = Path("outputs") / "phase15i_pre_live_security_gate"
PHASE15I_STAGE = "phase15i_pre_live_security_gate"

SOURCE_SUFFIXES = {
    ".json",
    ".md",
    ".ps1",
    ".py",
    ".toml",
    ".txt",
    ".yaml",
    ".yml",
}
EXCLUDED_DIRS = {
    ".cache",
    ".git",
    ".pytest_cache",
    "__pycache__",
    "logs",
    "outputs",
}
EXCLUDED_FILES = {
    ".env",
}
SECRET_PATTERNS = {
    "telegram_bot_token": re.compile(r"\b\d{8,12}:[A-Za-z0-9_-]{30,}\b"),
    "github_token": re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9_]{30,}\b"),
    "github_fine_grained_token": re.compile(r"\bgithub_pat_[A-Za-z0-9_]{40,}\b"),
    "google_api_key": re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"),
    "aws_access_key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
}


class Phase15IPreLiveSecurityGateError(MarketBriefingError):
    """Raised when Phase 15I pre-live security gate cannot be prepared."""


def generate_phase15i_pre_live_security_gate_report(
    *,
    project_root: Path,
    phase15h_report_path: Path,
    output_dir: Path,
    date_kst: str | None = None,
) -> dict[str, Any]:
    resolved_date = date_kst or _date_from_phase15h(phase15h_report_path) or "unknown-date"
    checks = [
        *build_sensitive_ignore_checks(project_root),
        _secret_scan_check(project_root),
        _phase15h_strict_pass_check(phase15h_report_path),
    ]
    summary = _summary(checks)
    report_dir = output_dir / resolved_date
    report = {
        "schema_version": PHASE15I_REPORT_SCHEMA_VERSION,
        "phase": PHASE15I_STAGE,
        "date_kst": resolved_date,
        "phase15h_report": str(phase15h_report_path),
        "network_execution": False,
        "gcp_execution": False,
        "telegram_api_execution": False,
        "summary": summary,
        "checks": checks,
        "safety_policy": {
            "broad_scheduled_telegram_live": "closed_until_phase15h_strict_pass_and_operator_approval",
            "secret_values_in_report": "redacted",
            "scans_env_values": False,
        },
        "artifacts": {
            "report_json": str(report_dir / "phase15i_pre_live_security_gate_report.json"),
            "report_md": str(report_dir / "phase15i_pre_live_security_gate_report.md"),
        },
    }
    _write_artifacts(report_dir=report_dir, report=report)
    return report


def _date_from_phase15h(path: Path) -> str | None:
    if not path.exists():
        return None
    try:
        report = load_json_file(path)
    except JsonFileError:
        return None
    date_kst = report.get("date_kst")
    return str(date_kst) if date_kst else None


def _secret_scan_check(project_root: Path) -> dict[str, Any]:
    findings: list[dict[str, Any]] = []
    scanned_file_count = 0
    for path in _iter_scan_files(project_root):
        scanned_file_count += 1
        findings.extend(_scan_file(project_root=project_root, path=path))
    status = "PASS" if not findings else "FAIL"
    return {
        "name": "repository_secret_pattern_scan",
        "status": status,
        "scanned_file_count": scanned_file_count,
        "excluded_dirs": sorted(EXCLUDED_DIRS),
        "excluded_files": sorted(EXCLUDED_FILES),
        "finding_count": len(findings),
        "findings": findings,
        "issues": [
            {
                "category": "secret_pattern_detected",
                "message": f"{finding['category']} pattern detected in {finding['path']}:{finding['line']}",
            }
            for finding in findings
        ],
    }


def _phase15h_strict_pass_check(phase15h_report_path: Path) -> dict[str, Any]:
    if not phase15h_report_path.exists():
        return {
            "name": "phase15h_strict_pass_required",
            "status": "NEEDS_REVIEW",
            "issues": [
                {
                    "category": "missing_phase15h_report",
                    "message": "Phase 15H report is missing; live transition remains closed.",
                }
            ],
        }
    report = load_json_file(phase15h_report_path)
    summary = report.get("summary", {})
    overall = str(summary.get("overall_status", ""))
    strict = bool(report.get("strict_after_window"))
    telegram_calls = int(summary.get("telegram_api_call_performed_count", 0) or 0)
    issues: list[dict[str, str]] = []
    if overall != "PASS":
        issues.append(
            {
                "category": "phase15h_not_pass",
                "message": f"Phase 15H overall_status is {overall or '<empty>'}.",
            }
        )
    if not strict:
        issues.append(
            {
                "category": "phase15h_not_strict",
                "message": "Phase 15H must be rerun with --strict-after-window before live transition.",
            }
        )
    if telegram_calls:
        issues.append(
            {
                "category": "telegram_api_call_observed",
                "message": "Phase 15H observed Telegram API calls during dry-run.",
            }
        )
    if telegram_calls:
        status = "FAIL"
    elif issues:
        status = "NEEDS_REVIEW"
    else:
        status = "PASS"
    return {
        "name": "phase15h_strict_pass_required",
        "status": status,
        "phase15h_overall_status": overall,
        "phase15h_strict_after_window": strict,
        "telegram_api_call_performed_count": telegram_calls,
        "issues": issues,
    }


def _iter_scan_files(project_root: Path) -> list[Path]:
    files: list[Path] = []
    for path in project_root.rglob("*"):
        if not path.is_file():
            continue
        relative_parts = path.relative_to(project_root).parts
        if any(part in EXCLUDED_DIRS for part in relative_parts):
            continue
        if path.name in EXCLUDED_FILES or path.name.startswith(".env."):
            continue
        if path.suffix.lower() not in SOURCE_SUFFIXES and path.name not in {
            ".gitignore",
            "Dockerfile",
        }:
            continue
        files.append(path)
    return sorted(files, key=lambda item: item.relative_to(project_root).as_posix())


def _scan_file(*, project_root: Path, path: Path) -> list[dict[str, Any]]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except UnicodeDecodeError:
        return []
    findings: list[dict[str, Any]] = []
    for line_no, line in enumerate(lines, start=1):
        for category, pattern in SECRET_PATTERNS.items():
            match = pattern.search(line)
            if match:
                findings.append(
                    {
                        "category": category,
                        "path": path.relative_to(project_root).as_posix(),
                        "line": line_no,
                        "redacted": _redacted(match.group(0)),
                    }
                )
    return findings


def _redacted(value: str) -> str:
    if len(value) <= 8:
        return "***"
    return value[:3] + "***" + value[-3:]


def _summary(checks: list[dict[str, Any]]) -> dict[str, Any]:
    counts = {"PASS": 0, "NEEDS_REVIEW": 0, "FAIL": 0}
    for check in checks:
        counts[str(check["status"])] += 1
    if counts["FAIL"]:
        overall = "FAIL"
    elif counts["NEEDS_REVIEW"]:
        overall = "NEEDS_REVIEW"
    else:
        overall = "PASS"
    return {
        "overall_status": overall,
        "check_count": len(checks),
        "status_counts": counts,
        "secret_finding_count": sum(
            int(check.get("finding_count", 0) or 0) for check in checks
        ),
        "broad_live_ready": overall == "PASS",
    }


def _write_artifacts(*, report_dir: Path, report: dict[str, Any]) -> None:
    write_json_file(report_dir / "phase15i_pre_live_security_gate_report.json", report)
    (report_dir / "phase15i_pre_live_security_gate_report.md").write_text(
        render_phase15i_report(report),
        encoding="utf-8",
    )
