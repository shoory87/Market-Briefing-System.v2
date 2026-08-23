from __future__ import annotations

from .errors import MarketBriefingError


class DashboardOperationAuditError(MarketBriefingError):
    """Raised when the immutable operation audit trail cannot be written."""


class DashboardOperationConflict(MarketBriefingError):
    """Raised when a confirmed operation no longer matches current state."""


class DashboardOperationExecutionError(MarketBriefingError):
    """Raised when an approved GCP operation cannot be accepted."""
