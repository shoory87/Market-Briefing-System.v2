from __future__ import annotations

from dataclasses import dataclass
from typing import TypeAlias

from pydantic import SecretStr

from market_briefing.telegram_recovery_identity_inputs import (
    ExecutionContext,
    OriginIdentityInput,
    OriginIdentityMetadata,
    PinnedObject,
    RequestOption,
    WireTarget,
)

DIGEST_A = "a" * 64
DIGEST_B = "b" * 64
TargetFixtureValue: TypeAlias = str | None | tuple[RequestOption, ...]
PayloadFixture: TypeAlias = (
    bytes
    | bytearray
    | memoryview
    | str
    | int
    | None
    | tuple["PayloadFixture", ...]
    | list["PayloadFixture"]
)
PayloadCollectionFixture: TypeAlias = tuple[PayloadFixture, ...] | list[PayloadFixture]


@dataclass(frozen=True, slots=True)
class OriginFixtureChanges:
    execution: ExecutionContext | None = None
    pinned_objects: tuple[PinnedObject, ...] | None = None
    original_idempotency_key: str | None = None
    payloads: PayloadCollectionFixture | None = None
    target: WireTarget | None = None


def target_input(**changes: TargetFixtureValue) -> WireTarget:
    values: dict[str, TargetFixtureValue] = {
        "bot_token": "123456:wire-token_A-B",
        "chat_id": "-1001234567890",
        "message_thread_id": " 42 ",
        "request_method": "POST",
        "request_options": (
            RequestOption(name="disable_web_page_preview", value=True),
            RequestOption(name="parse_mode", value="none"),
        ),
    }
    values.update(changes)
    return WireTarget.model_validate(values)


def origin_input(changes: OriginFixtureChanges | None = None) -> OriginIdentityInput:
    selected = changes or OriginFixtureChanges()
    metadata = OriginIdentityMetadata(
        execution=selected.execution
        if selected.execution is not None
        else ExecutionContext(
            execution_id="execution-20260823-abc123",
            k_service="market-briefing-scheduler",
            production_namespace=(
                "2026-08-23/closing_briefing/execution-20260823-abc123"
            ),
            run_dir="output/2026-08-23/closing",
        ),
        pinned_objects=selected.pinned_objects
        if selected.pinned_objects is not None
        else (
            PinnedObject(
                object_name="scheduled_outputs/run/final_briefing.json",
                generation="174921",
                byte_sha256=DIGEST_A,
            ),
            PinnedObject(
                object_name="telegram_idempotency/key.json",
                generation="opaque-etag-7",
                byte_sha256=DIGEST_B,
            ),
        ),
        original_idempotency_key=SecretStr(
            selected.original_idempotency_key
            if selected.original_idempotency_key is not None
            else "closing:2026-08-23T15:30:00+09:00:exact-key"
        ),
        target=selected.target if selected.target is not None else target_input(),
    )
    payloads = (
        selected.payloads
        if selected.payloads is not None
        else (b"part one\n", b"part two\x00")
    )
    return OriginIdentityInput(metadata=metadata, payloads=payloads)
