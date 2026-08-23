from __future__ import annotations

import argparse

from .cli_handlers_phase17 import (
    phase17_admin_alert_closeout_command,
    phase17_admin_alert_plan_command,
    phase17_observability_closeout_command,
    phase17_observability_plan_command,
)
from .phase17_admin_alert_closeout import (
    DEFAULT_OUTPUT_DIR as PHASE17_ADMIN_ALERT_CLOSEOUT_OUTPUT_DIR,
)
from .phase17_admin_alert_plan import (
    DEFAULT_OUTPUT_DIR as PHASE17_ADMIN_ALERT_OUTPUT_DIR,
)
from .phase17_observability_closeout import (
    DEFAULT_OUTPUT_DIR as PHASE17_CLOSEOUT_OUTPUT_DIR,
)
from .phase17_observability_plan import (
    DEFAULT_OUTPUT_DIR as PHASE17_PLAN_OUTPUT_DIR,
)


def register_phase17_commands(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    plan = subparsers.add_parser(
        "phase17-observability-plan",
        help="Generate approval-gated observability and lifecycle artifacts.",
    )
    plan.add_argument("--project-id", required=True)
    plan.add_argument("--bucket-name", required=True)
    plan.add_argument("--date-kst", required=True)
    plan.add_argument("--output-dir", default=str(PHASE17_PLAN_OUTPUT_DIR))
    plan.set_defaults(func=phase17_observability_plan_command)

    closeout = subparsers.add_parser(
        "phase17-observability-closeout",
        help="Verify Phase 17 from a read-only GCP runtime snapshot.",
    )
    closeout.add_argument("--snapshot", required=True)
    closeout.add_argument("--project-id", required=True)
    closeout.add_argument("--bucket-name", required=True)
    closeout.add_argument("--date-kst", required=True)
    closeout.add_argument("--output-dir", default=str(PHASE17_CLOSEOUT_OUTPUT_DIR))
    closeout.set_defaults(func=phase17_observability_closeout_command)

    admin_alert = subparsers.add_parser(
        "phase17-admin-alert-plan",
        help="Generate approval-gated private admin Telegram alert artifacts.",
    )
    admin_alert.add_argument("--project-id", required=True)
    admin_alert.add_argument("--region", required=True)
    admin_alert.add_argument("--artifact-repository", required=True)
    admin_alert.add_argument("--image-tag", required=True)
    admin_alert.add_argument("--bucket-name", required=True)
    admin_alert.add_argument("--date-kst", required=True)
    admin_alert.add_argument(
        "--output-dir",
        default=str(PHASE17_ADMIN_ALERT_OUTPUT_DIR),
    )
    admin_alert.set_defaults(func=phase17_admin_alert_plan_command)

    admin_alert_closeout = subparsers.add_parser(
        "phase17-admin-alert-closeout",
        help="Aggregate strict Phase 17A verification and private smoke evidence.",
    )
    admin_alert_closeout.add_argument("--verification", required=True)
    admin_alert_closeout.add_argument("--smoke-report", required=True)
    admin_alert_closeout.add_argument("--date-kst", required=True)
    admin_alert_closeout.add_argument(
        "--output-dir",
        default=str(PHASE17_ADMIN_ALERT_CLOSEOUT_OUTPUT_DIR),
    )
    admin_alert_closeout.set_defaults(
        func=phase17_admin_alert_closeout_command
    )
