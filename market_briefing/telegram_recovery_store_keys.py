from typing import NewType

from .telegram_recovery_identities import CaseId, EventSequence

RecoveryEventObjectKey = NewType("RecoveryEventObjectKey", str)
StorageGeneration = NewType("StorageGeneration", str)


def recovery_event_object_key(
    case_id: CaseId,
    sequence: EventSequence,
) -> RecoveryEventObjectKey:
    return RecoveryEventObjectKey(f"{case_id}/events/{int(sequence):08d}.json")
