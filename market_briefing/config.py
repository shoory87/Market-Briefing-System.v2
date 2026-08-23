from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from .errors import MarketBriefingError


REQUIRED_SECRET_KEYS = ("GITHUB_MODELS_TOKEN", "GEMINI_API_KEY")


class ConfigError(MarketBriefingError):
    """Raised when runtime configuration is invalid."""


def parse_env_text(text: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        values[key] = value
    return values


def load_env_file(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    try:
        return parse_env_text(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ConfigError(f"Cannot read env file: {path}") from exc


def build_env(project_root: Path, env_file: Path | None = None) -> dict[str, str]:
    values: dict[str, str] = {}
    values.update(load_env_file(project_root / ".env.example"))
    values.update(load_env_file(env_file or project_root / ".env"))

    for key, value in os.environ.items():
        if value:
            values[key] = value

    return values


def _int_value(env: dict[str, str], key: str, default: int) -> int:
    value = env.get(key, "")
    if value == "":
        return default
    try:
        return int(value)
    except ValueError as exc:
        raise ConfigError(f"{key} must be an integer") from exc


def _non_negative_int_value(env: dict[str, str], key: str, default: int) -> int:
    value = _int_value(env, key, default)
    if value < 0:
        raise ConfigError(f"{key} must be a non-negative integer")
    return value


@dataclass(frozen=True)
class RuntimeConfig:
    app_env: str
    timezone: str
    output_dir: Path
    log_level: str
    llm_max_retries: int
    llm_timeout_seconds: int
    llm_daily_budget_limit: int
    env: dict[str, str] = field(repr=False)
    llm_run_call_budget: int = 0

    @classmethod
    def load(cls, project_root: Path, env_file: Path | None = None) -> "RuntimeConfig":
        env = build_env(project_root, env_file)
        output_dir = Path(env.get("OUTPUT_DIR", "outputs"))
        if not output_dir.is_absolute():
            output_dir = project_root / output_dir

        return cls(
            app_env=env.get("APP_ENV", "local") or "local",
            timezone=env.get("TIMEZONE", "Asia/Seoul") or "Asia/Seoul",
            output_dir=output_dir.resolve(),
            log_level=env.get("LOG_LEVEL", "INFO") or "INFO",
            llm_max_retries=_int_value(env, "LLM_MAX_RETRIES", 1),
            llm_timeout_seconds=_int_value(env, "LLM_TIMEOUT_SECONDS", 60),
            llm_daily_budget_limit=_non_negative_int_value(env, "LLM_DAILY_BUDGET_LIMIT", 0),
            llm_run_call_budget=_non_negative_int_value(env, "LLM_RUN_CALL_BUDGET", 0),
            env=env,
        )

    def value(self, key: str, default: str = "") -> str:
        return self.env.get(key, default)

    def secret_status(self) -> dict[str, str]:
        return {
            key: "present" if self.env.get(key) else "missing"
            for key in REQUIRED_SECRET_KEYS
        }

    def missing_required_secrets(self) -> list[str]:
        return [key for key in REQUIRED_SECRET_KEYS if not self.env.get(key)]

    def public_dict(self) -> dict[str, object]:
        return {
            "app_env": self.app_env,
            "timezone": self.timezone,
            "output_dir": str(self.output_dir),
            "log_level": self.log_level,
            "llm_max_retries": self.llm_max_retries,
            "llm_timeout_seconds": self.llm_timeout_seconds,
            "llm_daily_budget_limit": self.llm_daily_budget_limit,
            "llm_run_call_budget": self.llm_run_call_budget,
            "secret_status": self.secret_status(),
        }
