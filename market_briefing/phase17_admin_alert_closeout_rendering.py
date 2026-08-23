from __future__ import annotations

from .phase17_admin_alert_closeout_models import (
    Phase17AdminAlertCloseoutReport,
)


def render_phase17_admin_alert_closeout(
    report: Phase17AdminAlertCloseoutReport,
) -> str:
    issues = ", ".join(report["issues"]) if report["issues"] else "none"
    return "\n".join(
        [
            "# Phase 17A Admin Telegram Alert Closeout",
            "",
            f"- status: `{report['status']}`",
            f"- public principals: `{report['public_principal_count']}`",
            f"- alert policies: `{report['alert_policy_count']}/5`",
            (
                "- enabled alert policies: "
                f"`{report['enabled_alert_policy_count']}/5`"
            ),
            (
                "- notification channels bound: "
                f"`{report['notification_channel_bound_count']}/5`"
            ),
            (
                "- private administrator alert sent: "
                f"`{str(report['private_admin_alert_sent']).lower()}`"
            ),
            (
                "- duplicate alert blocked: "
                f"`{str(report['duplicate_alert_blocked']).lower()}`"
            ),
            (
                "- Telegram API call count: "
                f"`{report['telegram_api_call_count']}`"
            ),
            f"- issues: `{issues}`",
            "- GCP mutation performed by closeout aggregator: `false`",
            "- Telegram API called by closeout aggregator: `false`",
            "",
        ]
    )
