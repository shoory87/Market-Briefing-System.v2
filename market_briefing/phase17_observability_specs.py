from __future__ import annotations

from typing import Any


def metric_specs() -> list[dict[str, str]]:
    base = (
        'resource.type="cloud_run_job" AND '
        'jsonPayload.event_type="scheduled_briefing_run"'
    )
    definitions = [
        (
            "market_briefing_scheduled_failures",
            "Scheduled briefing failures and durable persistence failures.",
            'severity="ERROR"',
        ),
        (
            "market_briefing_provider_limits",
            "Provider quota, rate, token, cooldown, or run-budget limits.",
            "jsonPayload.llm_limit_categories:*",
        ),
        (
            "market_briefing_source_gaps",
            "Required live source gaps detected for a scheduled briefing.",
            "jsonPayload.source_required_gap_count>0",
        ),
        (
            "market_briefing_quality_failures",
            "Quality or professional score below the delivery threshold.",
            "(jsonPayload.quality_score<85 OR "
            "jsonPayload.professional_quality_score<88)",
        ),
        (
            "market_briefing_telegram_failures",
            "Telegram failed or partial dispatch outcomes.",
            '(jsonPayload.telegram_dispatch_status="failed" OR '
            'jsonPayload.telegram_dispatch_status="partial_sent")',
        ),
    ]
    return [
        {"name": name, "description": description, "filter": f"{base} AND {suffix}"}
        for name, description, suffix in definitions
    ]


def alert_policy_specs() -> list[dict[str, Any]]:
    policies = [
        (
            "Market Briefing - Scheduled Failure",
            "market_briefing_scheduled_failures",
            "A scheduled briefing or durable persistence path failed.",
        ),
        (
            "Market Briefing - Provider Limit",
            "market_briefing_provider_limits",
            "An LLM provider quota, rate, token, cooldown, or budget limit occurred.",
        ),
        (
            "Market Briefing - Source Gap",
            "market_briefing_source_gaps",
            "A required live source gap was recorded.",
        ),
        (
            "Market Briefing - Quality Failure",
            "market_briefing_quality_failures",
            "A briefing failed a quality delivery threshold.",
        ),
        (
            "Market Briefing - Telegram Failure",
            "market_briefing_telegram_failures",
            "A Telegram dispatch failed or only partially completed.",
        ),
    ]
    return [
        _alert_policy(
            display_name=display_name,
            metric_name=metric_name,
            documentation=documentation,
        )
        for display_name, metric_name, documentation in policies
    ]


def _alert_policy(
    *,
    display_name: str,
    metric_name: str,
    documentation: str,
) -> dict[str, Any]:
    return {
        "displayName": display_name,
        "documentation": {
            "content": documentation,
            "mimeType": "text/markdown",
        },
        "userLabels": {
            "system": "market-briefing-v2",
            "phase": "phase17",
        },
        "conditions": [
            {
                "displayName": f"{display_name} count is greater than zero",
                "conditionThreshold": {
                    "filter": (
                        'metric.type="logging.googleapis.com/user/'
                        f'{metric_name}" AND resource.type="cloud_run_job"'
                    ),
                    "comparison": "COMPARISON_GT",
                    "thresholdValue": 0,
                    "duration": "0s",
                    "aggregations": [
                        {
                            "alignmentPeriod": "300s",
                            "perSeriesAligner": "ALIGN_SUM",
                        }
                    ],
                    "trigger": {"count": 1},
                },
            }
        ],
        "combiner": "OR",
        "enabled": True,
        "notificationChannels": [],
        "alertStrategy": {
            "autoClose": "86400s",
            "notificationPrompts": ["OPENED", "CLOSED"],
        },
        "severity": "ERROR",
    }


def recommended_lifecycle() -> dict[str, Any]:
    return {
        "rule": [
            {
                "action": {"type": "Delete"},
                "condition": {
                    "age": 400,
                    "matchesPrefix": [
                        "scheduled_outputs/",
                        "telegram_idempotency/",
                    ],
                },
            },
            {
                "action": {"type": "Delete"},
                "condition": {
                    "age": 30,
                    "matchesPrefix": ["smoke/", "test/", "tmp/"],
                },
            },
        ]
    }
