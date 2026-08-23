from __future__ import annotations

import argparse
from .phase15e_scheduler_resume import PHASE15E_DEFAULT_OUTPUT_DIR
from .phase15g_first_window_monitoring import PHASE15G_DEFAULT_OUTPUT_DIR
from .phase15h_first_window_verification import PHASE15H_DEFAULT_OUTPUT_DIR
from .phase15i_pre_live_security_gate import PHASE15I_DEFAULT_OUTPUT_DIR
from .phase15l_provider_rerun_plan import PHASE15L_DEFAULT_OUTPUT_DIR
from .cli_handlers_phase15e_l import (
    phase15e_scheduler_resume_plan_command,
    phase15g_first_window_monitoring_plan_command,
    phase15h_first_window_verification_command,
    phase15i_pre_live_security_gate_command,
    phase15l_provider_rerun_plan_command,
)


def register_phase15e_l_commands(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    phase15e = subparsers.add_parser(
        "phase15e-scheduler-resume-plan",
        help="Create Phase 15E Scheduler resume status/resume/pause/monitoring scripts without executing GCP.",
    )
    phase15e.add_argument(
        "--date-kst",
        default=None,
        help="KST date for the resume plan. Defaults to current KST date.",
    )
    phase15e.add_argument(
        "--schedule",
        default="configs/automation_schedule.example.json",
        help="Project-relative automation schedule JSON path.",
    )
    phase15e.add_argument(
        "--calendar",
        default="configs/market_calendar.example.json",
        help="Project-relative market calendar JSON path.",
    )
    phase15e.add_argument(
        "--output-dir",
        default=str(PHASE15E_DEFAULT_OUTPUT_DIR),
        help="Output directory for Phase 15E artifacts.",
    )
    phase15e.add_argument(
        "--env-file",
        default=".env",
        help="Project-relative local env file used only for metadata resolution.",
    )
    phase15e.add_argument(
        "--briefing-type",
        default=None,
        help="Optional briefing type filter. Required by dry_run_single.",
    )
    phase15e.add_argument(
        "--resume-policy",
        choices=["dry_run_all", "dry_run_single", "operator_approved_live_later"],
        default="dry_run_all",
        help="Scheduler resume policy. This CLI only generates scripts and never resumes jobs.",
    )
    phase15e.set_defaults(func=phase15e_scheduler_resume_plan_command)

    phase15g = subparsers.add_parser(
        "phase15g-first-window-monitoring-plan",
        help="Create read-only monitoring scripts for the first scheduled dry-run window.",
    )
    phase15g.add_argument(
        "--date-kst",
        default=None,
        help="KST date to monitor. Defaults to current KST date.",
    )
    phase15g.add_argument(
        "--schedule",
        default="configs/automation_schedule.example.json",
        help="Project-relative automation schedule JSON path.",
    )
    phase15g.add_argument(
        "--calendar",
        default="configs/market_calendar.example.json",
        help="Project-relative market calendar JSON path.",
    )
    phase15g.add_argument(
        "--output-dir",
        default=str(PHASE15G_DEFAULT_OUTPUT_DIR),
        help="Output directory for Phase 15G artifacts.",
    )
    phase15g.add_argument(
        "--env-file",
        default=".env",
        help="Project-relative local env file used only for metadata resolution.",
    )
    phase15g.add_argument(
        "--durable-output-bucket",
        default=None,
        help="Optional non-secret GCS bucket override for scheduled output monitoring.",
    )
    phase15g.set_defaults(func=phase15g_first_window_monitoring_plan_command)

    phase15h = subparsers.add_parser(
        "phase15h-first-window-verification",
        help="Verify downloaded first-window scheduled dry-run manifests.",
    )
    phase15h.add_argument(
        "--phase15g-report",
        default=(
            "outputs/phase15g_first_window_monitoring/2026-06-14/"
            "phase15g_first_window_monitoring_plan.json"
        ),
        help="Path to the Phase 15G monitoring plan JSON.",
    )
    phase15h.add_argument(
        "--manifest-dir",
        default="outputs/phase15g_first_window_monitoring/2026-06-14/downloaded_manifests",
        help="Directory containing downloaded scheduled/durable manifest JSON files.",
    )
    phase15h.add_argument(
        "--output-dir",
        default=str(PHASE15H_DEFAULT_OUTPUT_DIR),
        help="Output directory for Phase 15H verification artifacts.",
    )
    phase15h.add_argument(
        "--strict-after-window",
        action="store_true",
        help="Treat missing manifests as FAIL after the expected scheduled window has passed.",
    )
    phase15h.set_defaults(func=phase15h_first_window_verification_command)

    phase15i = subparsers.add_parser(
        "phase15i-pre-live-security-gate",
        help="Run local pre-live security checks before broad scheduled Telegram live.",
    )
    phase15i.add_argument(
        "--phase15h-report",
        default=(
            "outputs/phase15h_first_window_verification/2026-06-14/"
            "phase15h_first_window_verification_report.json"
        ),
        help="Path to the Phase 15H first-window verification report JSON.",
    )
    phase15i.add_argument(
        "--output-dir",
        default=str(PHASE15I_DEFAULT_OUTPUT_DIR),
        help="Output directory for Phase 15I security gate artifacts.",
    )
    phase15i.add_argument(
        "--date-kst",
        default=None,
        help="Optional KST date override for the report directory.",
    )
    phase15i.set_defaults(func=phase15i_pre_live_security_gate_command)

    phase15l = subparsers.add_parser(
        "phase15l-provider-rerun-plan",
        help="Create a provider-limit aware Cloud Run rerun plan without executing jobs.",
    )
    phase15l.add_argument(
        "--phase15h-report",
        default=(
            "outputs/phase15k_provider_rerun_check/2026-06-17/"
            "phase15h_first_window_verification_report.json"
        ),
        help="Path to the Phase 15H verification report JSON.",
    )
    phase15l.add_argument(
        "--output-dir",
        default=str(PHASE15L_DEFAULT_OUTPUT_DIR),
        help="Output directory for Phase 15L rerun plan artifacts.",
    )
    phase15l.add_argument(
        "--env-file",
        default=".env",
        help="Project-relative env file used only for non-secret project/region metadata.",
    )
    phase15l.add_argument(
        "--project-id",
        default="",
        help="GCP project id override. Defaults to GCP_PROJECT_ID from env metadata.",
    )
    phase15l.add_argument(
        "--region",
        default="",
        help="Cloud Run region override. Defaults to GCP_REGION or asia-northeast3.",
    )
    phase15l.set_defaults(func=phase15l_provider_rerun_plan_command)

