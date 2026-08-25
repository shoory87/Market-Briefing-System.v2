from __future__ import annotations

from typing import ClassVar, Final, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .telegram_recovery_events import RecoveryEvent
from .telegram_recovery_identities import CaseId, EventSequence
from .telegram_recovery_origin import RecoveryOrigin, RecoveryPartFact


_MODEL_CONFIG: Final = ConfigDict(extra="forbid", frozen=True)
_ID_PATTERN: Final = r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$"


class TelegramRecoveryEnvelope(BaseModel):
    model_config: ClassVar[ConfigDict] = _MODEL_CONFIG

    schema_version: Literal["telegram_partial_recovery.v1"]
    case_id: CaseId = Field(pattern=_ID_PATTERN)
    origin: RecoveryOrigin
    parts: tuple[RecoveryPartFact, ...] = Field(min_length=2, max_length=4)
    events: tuple[RecoveryEvent, ...] = Field(min_length=1)
    logical_revision: EventSequence = Field(strict=True, ge=1)

    @model_validator(mode="after")
    def replay_event_contract(self) -> Self:
        from .telegram_recovery_reducer import replay_recovery

        _ = replay_recovery(self)
        return self
