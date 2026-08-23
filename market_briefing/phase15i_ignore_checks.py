from __future__ import annotations

from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any


@dataclass(frozen=True, slots=True)
class _IgnoreContract:
    filename: str
    check_name: str
    required_patterns: tuple[str, ...]
    missing_file_code: str


_CONTRACTS = (
    _IgnoreContract(
        filename=".gitignore",
        check_name="gitignore_sensitive_paths",
        required_patterns=(
            ".env",
            ".env.*",
            "outputs/",
            "*.key",
            "*.secret",
            "*service-account*.json",
            "*oauth_credentials*.json",
            "필수 키.txt",
        ),
        missing_file_code="missing_gitignore",
    ),
    _IgnoreContract(
        filename=".dockerignore",
        check_name="dockerignore_sensitive_paths",
        required_patterns=(
            ".env",
            ".env.*",
            "outputs",
            "*.key",
            "*.secret",
            "*service-account*.json",
            "*oauth_credentials*.json",
            "필수 키.txt",
        ),
        missing_file_code="missing_dockerignore",
    ),
    _IgnoreContract(
        filename=".gcloudignore",
        check_name="gcloudignore_sensitive_paths",
        required_patterns=(
            ".env",
            ".env.*",
            "outputs/",
            "*.key",
            "*.secret",
            "*service-account*.json",
            "*oauth_credentials*.json",
            "필수 키.txt",
        ),
        missing_file_code="missing_gcloudignore",
    ),
)

_SENSITIVE_PATH_SAMPLES = (
    ".env",
    ".env.local",
    "outputs/run.json",
    "secret.key",
    "nested/secret.key",
    "secret.secret",
    "nested/secret.secret",
    "runtime-service-account-prod.json",
    "nested/runtime-service-account-prod.json",
    "market-briefing-dashboard_oauth_credentials.json",
    "nested/market-briefing-dashboard_oauth_credentials.json",
    "필수 키.txt",
)
_ALLOWED_NEGATIONS = {".env.example"}


def build_sensitive_ignore_checks(project_root: Path) -> list[dict[str, Any]]:
    return [_ignore_check(project_root, contract) for contract in _CONTRACTS]


def _ignore_check(
    project_root: Path,
    contract: _IgnoreContract,
) -> dict[str, Any]:
    path = project_root / contract.filename
    if not path.exists():
        return {
            "name": contract.check_name,
            "status": "FAIL",
            "issues": [
                {
                    "category": contract.missing_file_code,
                    "message": f"{contract.filename} is missing.",
                }
            ],
        }
    lines = [
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    missing = [
        pattern
        for pattern in contract.required_patterns
        if not _pattern_present(pattern, lines)
    ]
    unsafe_negations = [line for line in lines if _negation_is_unsafe(line)]
    return {
        "name": contract.check_name,
        "status": "PASS" if not missing and not unsafe_negations else "FAIL",
        "required_patterns": list(contract.required_patterns),
        "missing_patterns": missing,
        "unsafe_negations": unsafe_negations,
        "issues": [
            {
                "category": f"missing_{contract.filename.removeprefix('.')}_pattern",
                "message": f"{contract.filename} is missing required pattern: {pattern}",
            }
            for pattern in missing
        ]
        + [
            {
                "category": f"unsafe_{contract.filename.removeprefix('.')}_negation",
                "message": (
                    f"{contract.filename} re-includes a protected path with: {negation}"
                ),
            }
            for negation in unsafe_negations
        ],
    }


def _pattern_present(pattern: str, lines: list[str]) -> bool:
    return pattern in lines or (pattern == "outputs" and "outputs/" in lines)


def _negation_is_unsafe(line: str) -> bool:
    if not line.startswith("!"):
        return False
    pattern = line[1:].strip().lstrip("/")
    if not pattern or pattern in _ALLOWED_NEGATIONS:
        return False
    if pattern.endswith("/"):
        pattern += "**"
    return any(
        fnmatchcase(sample, pattern)
        or ("/" not in pattern and fnmatchcase(Path(sample).name, pattern))
        for sample in _SENSITIVE_PATH_SAMPLES
    )
