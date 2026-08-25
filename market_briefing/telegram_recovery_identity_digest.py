from __future__ import annotations

import hashlib
import json
import re
from typing import Final

from pydantic import JsonValue, SecretStr

from .telegram_recovery_identities import PayloadDigest, RecoveryContractError
from .telegram_recovery_identity_inputs import ExecutionContext, WireTarget

_ID_PATTERN: Final = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_SEGMENT_PATTERN: Final = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,255}$")


def validate_execution(context: ExecutionContext) -> None:
    if _ID_PATTERN.fullmatch(context.execution_id) is None:
        raise RecoveryContractError("execution_id_invalid")
    if context.execution_id == "K_SERVICE" or context.execution_id == context.k_service:
        raise RecoveryContractError("service_identity_forbidden")
    if context.execution_id in context.used_execution_ids:
        raise RecoveryContractError("execution_id_reused")
    segments = context.production_namespace.split("/")
    if len(segments) != 3 or any(
        _SEGMENT_PATTERN.fullmatch(segment) is None for segment in segments
    ):
        raise RecoveryContractError("production_namespace_invalid")
    if not context.run_dir.strip():
        raise RecoveryContractError("run_dir_missing")


def target_digest(
    target: WireTarget,
    payload_digests: tuple[PayloadDigest, ...],
) -> str:
    bot_token = _secret_value(target.bot_token)
    chat_id = _secret_value(target.chat_id)
    if not bot_token or not chat_id:
        raise RecoveryContractError("wire_target_missing")
    raw_thread = (
        None
        if target.message_thread_id is None
        else _secret_value(target.message_thread_id)
    )
    thread_id = raw_thread.strip() if raw_thread and raw_thread.strip() else None
    options: list[JsonValue] = [
        {"name": option.name, "value": option.value}
        for option in sorted(target.request_options, key=lambda item: item.name)
    ]
    return canonical_digest(
        {
            "kind": "telegram_wire_target.v1",
            "bot_token": bot_token,
            "chat_id": chat_id,
            "message_thread_id": thread_id,
            "request_method": target.request_method,
            "request_options": options,
            "part_count": len(payload_digests),
            "payload_digests": list(payload_digests),
        }
    )


def canonical_digest(value: JsonValue) -> str:
    encoded = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _secret_value(value: SecretStr) -> str:
    return value.get_secret_value()
