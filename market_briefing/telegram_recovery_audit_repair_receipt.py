from __future__ import annotations

from .telegram_recovery_audit_repair_models import AuditRepairReceipt


def serialize_audit_repair_receipt(receipt: AuditRepairReceipt) -> bytes:
    """Return the sole canonical durable encoding for an audit repair receipt."""
    return receipt.model_dump_json().encode("utf-8")
