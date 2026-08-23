from __future__ import annotations

from typing import Any


def render_phase15bb_closeout_plan(report: dict[str, Any]) -> str:
    return "\n".join(
        [
            "# Phase 15BB Closeout Plan",
            "",
            f"- status: `{report['status']}`",
            "- read-only GCP snapshot only",
            "- no Telegram API execution",
            "- strict verification and restored runtime are both required",
            "",
        ]
    )


def render_phase15bb_closeout_report(report: dict[str, Any]) -> str:
    return "\n".join(
        [
            "# Phase 15BB Closeout Report",
            "",
            f"- status: `{report['status']}`",
            f"- safe jobs: `{report['safe_job_count']}/9`",
            f"- issues: `{', '.join(report['issue_codes']) or 'none'}`",
            "",
        ]
    )
