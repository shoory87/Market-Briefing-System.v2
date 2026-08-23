from __future__ import annotations

from typing import Any


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Phase 15BC Nine-Briefing Campaign Report",
        "",
        f"- date_kst: `{report['date_kst']}`",
        f"- overall_status: **{report['summary']['overall_status']}**",
        f"- input_preflight: `{report['input_preflight']['status']}`",
        f"- completed_batch_ids: `{report['completed_batch_ids']}`",
        f"- telegram_api_call_performed_count: `{report['summary']['telegram_api_call_performed_count']}`",
        "",
        "| Briefing | Status | Quality | Professional | Analyst | Telegram | Decision |",
        "|---|---:|---:|---:|---:|---:|---|",
    ]
    for item in report["results"]:
        lines.append(
            f"| {item.get('briefing_type')} | {item.get('status')} | "
            f"{item.get('quality_score')} | {item.get('professional_quality_score')} | "
            f"{item.get('analyst_review_score')} | {item.get('telegram_status')} | "
            f"{item.get('dispatch_decision')} |"
        )
    return "\n".join(lines) + "\n"
