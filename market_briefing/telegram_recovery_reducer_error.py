from __future__ import annotations

from typing_extensions import override
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RecoveryTransitionError(ValueError):
    code: str

    @override
    def __str__(self) -> str:
        return self.code
