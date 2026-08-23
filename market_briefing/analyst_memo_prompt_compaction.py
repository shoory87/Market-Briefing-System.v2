from __future__ import annotations

from .json_types import JsonObject, JsonValue


def memo_compaction_limits(briefing_type: str) -> dict[str, int]:
    match briefing_type:
        case "closing_briefing":
            return {
                "master_list_items": 3,
                "evidence_list_items": 4,
                "cluster_list_items": 3,
                "structured_list_items": 3,
                "string_length": 220,
                "structured_string_length": 260,
                "depth": 4,
            }
        case "weekly_strategy_report" | "monthly_strategy_report":
            return {
                "master_list_items": 3,
                "evidence_list_items": 4,
                "cluster_list_items": 4,
                "structured_list_items": 4,
                "string_length": 260,
                "structured_string_length": 320,
                "depth": 4,
            }
        case _:
            return {
                "master_list_items": 4,
                "evidence_list_items": 6,
                "cluster_list_items": 5,
                "structured_list_items": 5,
                "string_length": 350,
                "structured_string_length": 450,
                "depth": 5,
            }


def master_context_subset(master_context: JsonObject) -> JsonObject:
    source_policy = _object_value(master_context.get("source_policy"))
    return {
        "briefing_profile": master_context.get("briefing_profile", {}),
        "analyst_style": master_context.get("analyst_style", {}),
        "quality_priorities": master_context.get("quality_priorities", []),
        "source_policy": _selected_fields(
            source_policy,
            ("official_first", "preferred_sources", "unconfirmed_handling"),
        ),
    }


def evidence_pack_subset(evidence_pack: JsonObject) -> JsonObject:
    return {
        "as_of_kst": evidence_pack.get("as_of_kst"),
        "briefing_type": evidence_pack.get("briefing_type"),
        "verified_facts": [
            _selected_fields(
                item,
                (
                    "fact_id",
                    "text",
                    "source_tier",
                    "verification_status",
                    "numeric_values",
                    "data_refs",
                ),
            )
            for item in _object_items(evidence_pack.get("verified_facts"))
        ],
        "event_context": {
            "confirmed_count": len(
                _object_items(evidence_pack.get("confirmed_events"))
            ),
            "needs_confirmation_count": len(
                _object_items(evidence_pack.get("needs_confirmation"))
            ),
            "policy": "Use event_clusters for event interpretation.",
        },
        "source_health_summary": _source_health_summary(
            evidence_pack.get("source_health")
        ),
    }


def event_cluster_subset(event_clusters: JsonObject) -> JsonObject:
    return {
        "as_of_kst": event_clusters.get("as_of_kst"),
        "briefing_type": event_clusters.get("briefing_type"),
        "clusters": [
            _selected_fields(
                item,
                (
                    "cluster_id",
                    "cluster_title",
                    "dominant_theme",
                    "verification_status",
                    "investment_impact_score",
                    "impact_rationale",
                    "fact_ids",
                    "data_refs",
                ),
            )
            for item in _object_items(event_clusters.get("clusters"))
        ],
        "dedupe_summary": event_clusters.get("dedupe_summary", {}),
    }


def structured_subset(structured_briefing: JsonObject) -> JsonObject:
    analyst_take = _object_value(structured_briefing.get("analyst_take"))
    return {
        "briefing_type": structured_briefing.get("briefing_type"),
        "analyst_take": _selected_fields(
            analyst_take,
            (
                "market_character",
                "core_judgment",
                "liquidity_quality",
                "turnover_expansion_view",
                "program_trade_view",
                "sector_rotation_view",
                "what_matters_tomorrow",
                "base_case",
                "risk_case",
                "confidence",
                "tomorrow_checkpoints",
                "opening_view",
                "morning_flow_persistence",
                "afternoon_flow_persistence",
                "next_1h_checkpoints",
                "next_day_strategy_change",
                "next_week_priority",
                "next_month_priority",
            ),
        ),
        "risk_notes": structured_briefing.get("risk_notes", []),
        "judgment_refs": [
            _selected_fields(
                item,
                (
                    "judgment_id",
                    "path",
                    "statement",
                    "data_refs",
                    "source_ref_ids",
                ),
            )
            for item in _object_items(structured_briefing.get("judgment_refs"))
        ],
    }


def _source_health_summary(value: JsonValue) -> JsonObject:
    if not isinstance(value, dict):
        return {"status_counts": {}, "gaps": []}
    status_counts: dict[str, JsonValue] = {}
    gaps: list[JsonValue] = []
    for source_id, raw_health in value.items():
        health = raw_health if isinstance(raw_health, dict) else {}
        status = str(health.get("status", "unknown"))
        count = status_counts.get(status, 0)
        status_counts[status] = int(count) + 1 if isinstance(count, int) else 1
        if status != "collected":
            gaps.append({"source_id": source_id, "status": status})
    return {"status_counts": status_counts, "gaps": gaps}


def _object_items(value: JsonValue) -> list[JsonObject]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _object_value(value: JsonValue) -> JsonObject:
    return value if isinstance(value, dict) else {}


def _selected_fields(item: JsonObject, fields: tuple[str, ...]) -> JsonObject:
    return {field: item[field] for field in fields if field in item}
