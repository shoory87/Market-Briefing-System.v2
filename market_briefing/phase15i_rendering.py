from __future__ import annotations

from typing import Any


def render_phase15i_report(report: dict[str, Any]) -> str:
    summary = report["summary"]
    lines = [
        "# Phase 15I Pre-live Security Gate",
        "",
        f"- date_kst: `{report['date_kst']}`",
        f"- overall_status: **{summary['overall_status']}**",
        f"- broad_live_ready: `{summary['broad_live_ready']}`",
        f"- secret_finding_count: `{summary['secret_finding_count']}`",
        f"- gcp_execution_by_cli: `{report['gcp_execution']}`",
        f"- telegram_api_execution_by_cli: `{report['telegram_api_execution']}`",
        "",
        "## Checks",
        "",
        "| Check | Status | Issues |",
        "|---|---|---:|",
    ]
    for check in report["checks"]:
        lines.append(
            f"| {check['name']} | {check['status']} | {len(check.get('issues', []))} |"
        )
    lines.extend(["", "## Artifacts", ""])
    for key, value in report["artifacts"].items():
        lines.append(f"- {key}: `{value}`")
    return "\n".join(lines) + "\n"
