from __future__ import annotations

from typing import Final

from .errors import MarketBriefingError


PHASE15BC_REPORT_SCHEMA_VERSION: Final = "phase15bc_nine_briefing_campaign.v1"
PHASE15BC_BATCHES: Final[tuple[tuple[str, tuple[str, ...]], ...]] = (
    (
        "batch-1",
        (
            "morning_briefing",
            "morning_intraday_briefing",
            "after_hours_briefing",
        ),
    ),
    (
        "batch-2",
        (
            "afternoon_briefing",
            "closing_briefing",
            "weekly_strategy_report",
        ),
    ),
    (
        "batch-3",
        (
            "afternoon_intraday_briefing",
            "weekend_news_briefing",
            "monthly_strategy_report",
        ),
    ),
)


class Phase15BCCampaignError(MarketBriefingError):
    """Raised when the Phase 15BC campaign request is invalid."""


def selected_batch_ids(batch: str) -> tuple[str, ...]:
    batch_ids = tuple(batch_id for batch_id, _ in PHASE15BC_BATCHES)
    if batch == "all":
        return batch_ids
    if batch == "aggregate":
        return ()
    if batch in batch_ids:
        return (batch,)
    raise Phase15BCCampaignError(f"Unsupported Phase 15BC batch: {batch}")
