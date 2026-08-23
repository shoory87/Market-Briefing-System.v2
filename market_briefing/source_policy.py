from __future__ import annotations


NON_BLOCKING_SOURCE_STATUSES = {
    ("licensed_news_feeds", "licensed_required"),
}


def is_source_gap_status(source_id: str, status: str) -> bool:
    normalized_source = str(source_id).strip()
    normalized_status = str(status).strip()
    if not normalized_status or normalized_status == "collected":
        return False
    return (normalized_source, normalized_status) not in NON_BLOCKING_SOURCE_STATUSES
