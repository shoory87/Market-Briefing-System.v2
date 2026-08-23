from __future__ import annotations

from typing import Any


def render_phase15bd_plan(report: dict[str, Any]) -> str:
    summary = report["summary"]
    lines = [
        "# Phase 15BD Controlled Production Rollout Plan",
        "",
        f"- date_kst: `{report['date_kst']}`",
        f"- overall_status: `{summary['overall_status']}`",
        f"- evidence_ready: `{str(summary['evidence_ready']).lower()}`",
        "- operator approval required: `true`",
        "- GCP execution: `false`",
        "- Telegram API execution: `false`",
        "",
        "## Checks",
        "",
    ]
    lines.extend(
        f"- {check['name']}: `{check['status']}`"
        for check in report["checks"]
    )
    lines.extend(
        [
            "",
            "This plan does not authorize or execute a live Telegram send.",
            "Each of the three business-day windows requires separate operator approval.",
            "",
        ]
    )
    return "\n".join(lines)
