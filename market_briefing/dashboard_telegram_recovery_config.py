from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from pydantic import JsonValue

from .telegram_recovery_gcs_boundary import (
    RecoveryGcsConfigurationError,
    validate_bucket_name,
)
from .telegram_recovery_transport import Seconds

_RECOVERY_PREFIX: Final = "telegram_recovery/"
_SOURCE_PATTERN: Final = re.compile(r"[A-Z][A-Z0-9_]{0,127}", re.ASCII)
_PROJECT_PATTERN: Final = re.compile(r"[a-z][a-z0-9-]{4,28}[a-z0-9]", re.ASCII)
_IAP_AUDIENCE_PATTERN: Final = re.compile(
    r"/projects/[1-9][0-9]{0,19}/global/backendServices/[1-9][0-9]{0,19}",
    re.ASCII,
)
_TIMEOUT_PATTERN: Final = re.compile(r"[1-9][0-9]?", re.ASCII)
_MAX_IAP_AUDIENCE_LENGTH: Final = 128
_MAX_TIMEOUT_LENGTH: Final = 2
_CONFIG_KEYS: Final = frozenset(
    {
        "APP_ENV",
        "DASHBOARD_IAP_AUDIENCE",
        "GCP_PROJECT_ID",
        "TELEGRAM_PARTIAL_RECOVERY_ENABLED",
        "TELEGRAM_PARTIAL_RECOVERY_GCS_BUCKET",
        "TELEGRAM_PARTIAL_RECOVERY_GCS_PREFIX",
        "TELEGRAM_PARTIAL_RECOVERY_BOT_TOKEN_SOURCE",
        "TELEGRAM_PARTIAL_RECOVERY_CHAT_ID_SOURCE",
        "TELEGRAM_PARTIAL_RECOVERY_THREAD_ID_SOURCE",
        "TELEGRAM_PARTIAL_RECOVERY_TIMEOUT_SOURCE",
    }
)


@dataclass(frozen=True, slots=True)
class RecoveryRuntimeConfig:
    project_id: str
    bucket_name: str
    prefix: str
    iap_audience: str
    bot_token_source: str
    chat_id_source: str
    thread_id_source: str | None
    timeout_source: str
    timeout: Seconds


def parse_recovery_runtime_config(
    environment: Mapping[str, JsonValue],
) -> RecoveryRuntimeConfig | None:
    """Parse a complete cloud recovery bundle without resolving credentials."""
    if _has_ambiguous_keys(environment):
        return None
    if environment.get("APP_ENV") != "cloud":
        return None
    if environment.get("TELEGRAM_PARTIAL_RECOVERY_ENABLED") != "true":
        return None
    bucket = environment.get("TELEGRAM_PARTIAL_RECOVERY_GCS_BUCKET")
    prefix = environment.get("TELEGRAM_PARTIAL_RECOVERY_GCS_PREFIX")
    audience = environment.get("DASHBOARD_IAP_AUDIENCE")
    project = environment.get("GCP_PROJECT_ID")
    bot_source = environment.get("TELEGRAM_PARTIAL_RECOVERY_BOT_TOKEN_SOURCE")
    chat_source = environment.get("TELEGRAM_PARTIAL_RECOVERY_CHAT_ID_SOURCE")
    timeout_source = environment.get("TELEGRAM_PARTIAL_RECOVERY_TIMEOUT_SOURCE")
    thread_present = "TELEGRAM_PARTIAL_RECOVERY_THREAD_ID_SOURCE" in environment
    thread_source = environment.get("TELEGRAM_PARTIAL_RECOVERY_THREAD_ID_SOURCE")
    if (
        not isinstance(bucket, str)
        or not isinstance(prefix, str)
        or not isinstance(audience, str)
        or not isinstance(project, str)
        or not isinstance(bot_source, str)
        or not isinstance(chat_source, str)
        or not isinstance(timeout_source, str)
    ):
        return None
    if not _durable_config_is_valid(bucket, prefix, audience, project):
        return None
    sources = (bot_source, chat_source, timeout_source)
    if not all(_source_is_valid(source) for source in sources):
        return None
    if len({source.casefold() for source in sources}) != len(sources):
        return None
    if thread_present:
        if not isinstance(thread_source, str) or not _source_is_valid(thread_source):
            return None
        if thread_source.casefold() in {source.casefold() for source in sources}:
            return None
    elif thread_source is not None:
        return None
    credential_sources = (bot_source, chat_source) + (
        () if thread_source is None else (thread_source,)
    )
    if any(source not in environment for source in credential_sources):
        return None
    timeout = _parse_timeout(environment, timeout_source)
    if timeout is None:
        return None
    return RecoveryRuntimeConfig(
        project_id=project,
        bucket_name=bucket,
        prefix=prefix,
        iap_audience=audience,
        bot_token_source=bot_source,
        chat_id_source=chat_source,
        thread_id_source=thread_source,
        timeout_source=timeout_source,
        timeout=timeout,
    )


def _has_ambiguous_keys(environment: Mapping[str, JsonValue]) -> bool:
    relevant = tuple(key for key in environment if key.upper() in _CONFIG_KEYS)
    return len({key.upper() for key in relevant}) != len(relevant) or any(
        key not in _CONFIG_KEYS for key in relevant
    )


def _durable_config_is_valid(
    bucket: str,
    prefix: str,
    audience: str,
    project: str,
) -> bool:
    if prefix != _RECOVERY_PREFIX:
        return False
    if len(audience) > _MAX_IAP_AUDIENCE_LENGTH:
        return False
    if _IAP_AUDIENCE_PATTERN.fullmatch(audience) is None:
        return False
    if _PROJECT_PATTERN.fullmatch(project) is None:
        return False
    try:
        validate_bucket_name(bucket)
    except RecoveryGcsConfigurationError:
        return False
    return True


def _source_is_valid(source: str) -> bool:
    return _SOURCE_PATTERN.fullmatch(source) is not None


def _parse_timeout(
    environment: Mapping[str, JsonValue],
    source: str,
) -> Seconds | None:
    if source not in environment:
        return None
    raw = environment[source]
    if not isinstance(raw, str) or len(raw) > _MAX_TIMEOUT_LENGTH:
        return None
    if _TIMEOUT_PATTERN.fullmatch(raw) is None:
        return None
    value = int(raw)
    return Seconds(value) if 1 <= value <= 30 else None
