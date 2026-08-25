from dataclasses import dataclass

from typing_extensions import override


@dataclass(frozen=True, slots=True)
class RecoveryStoreNotFoundError(Exception):
    resource: str

    @override
    def __str__(self) -> str:
        return self.resource


@dataclass(frozen=True, slots=True)
class RecoveryStoreConflictError(Exception):
    resource: str

    @override
    def __str__(self) -> str:
        return self.resource


@dataclass(frozen=True, slots=True)
class RecoveryStoreUnavailableError(Exception):
    resource: str

    @override
    def __str__(self) -> str:
        return self.resource
