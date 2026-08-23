from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import assert_never

from .errors import MarketBriefingError
from .final_completion_current_evidence import current_completion_evidence
from .final_completion_models import CompletionEvidencePaths
from .final_completion_report import (
    DEFAULT_OUTPUT_DIR,
    generate_final_completion_report,
)


class FinalCompletionCliError(MarketBriefingError):
    """Raised when explicit completion evidence arguments are incomplete."""


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        report = generate_final_completion_report(
            evidence=_evidence_paths(args),
            date_kst=args.date_kst,
            output_dir=args.output_dir,
        )
    except MarketBriefingError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"status: {report['status']}")
    print(f"completed_gate_count: {report['completed_gate_count']}")
    print(f"pending_gate_count: {report['pending_gate_count']}")
    print("external_mutation_performed: False")
    match report["status"]:
        case "PASS":
            return 0
        case "IN_PROGRESS":
            return 2
        case unreachable:
            assert_never(unreachable)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Generate the evidence-backed final completion report."
    )
    parser.add_argument("--date-kst", required=True)
    parser.add_argument("--project-root", type=Path)
    parser.add_argument("--phase15bb-closeout", type=Path)
    parser.add_argument("--phase15bc-campaign", type=Path)
    parser.add_argument("--phase15bd-plan", type=Path)
    parser.add_argument("--dashboard-build", type=Path)
    parser.add_argument("--dashboard-readiness", type=Path)
    parser.add_argument("--phase17-observability-plan", type=Path)
    parser.add_argument("--dashboard-deployment-report", type=Path)
    parser.add_argument("--phase17-closeout-report", type=Path)
    parser.add_argument("--phase17-admin-alert-closeout-report", type=Path)
    parser.add_argument("--dashboard-operations-closeout-report", type=Path)
    parser.add_argument("--final-regression-report", type=Path)
    parser.add_argument("--phase19-window-report", type=Path)
    parser.add_argument("--phase19-security-report", type=Path)
    parser.add_argument("--publication-smoke-report", type=Path)
    parser.add_argument("--instagram-smoke-report", type=Path)
    parser.add_argument("--youtube-smoke-report", type=Path)
    parser.add_argument("--subscriber-web-summary", type=Path)
    parser.add_argument("--subscriber-web-pilot-gate", type=Path)
    parser.add_argument("--subscriber-freshness-closeout", type=Path)
    parser.add_argument("--channel-release-deployment", type=Path)
    parser.add_argument("--channel-release-acceptance", type=Path)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    return parser


def _evidence_paths(args: argparse.Namespace) -> CompletionEvidencePaths:
    if args.project_root is not None:
        return current_completion_evidence(
            args.project_root,
            date_kst=args.date_kst,
        )
    return CompletionEvidencePaths(
        phase15bb_closeout=_required(args.phase15bb_closeout, "phase15bb-closeout"),
        phase15bc_campaign=_required(args.phase15bc_campaign, "phase15bc-campaign"),
        phase15bd_plan=_required(args.phase15bd_plan, "phase15bd-plan"),
        dashboard_build=_required(args.dashboard_build, "dashboard-build"),
        dashboard_readiness=_required(
            args.dashboard_readiness,
            "dashboard-readiness",
        ),
        phase17_observability_plan=_required(
            args.phase17_observability_plan,
            "phase17-observability-plan",
        ),
        dashboard_deployment_report=args.dashboard_deployment_report,
        phase17_closeout_report=args.phase17_closeout_report,
        phase17_admin_alert_closeout_report=(
            args.phase17_admin_alert_closeout_report
        ),
        dashboard_operations_closeout_report=(
            args.dashboard_operations_closeout_report
        ),
        final_regression_report=args.final_regression_report,
        phase19_window_report=args.phase19_window_report,
        phase19_security_report=args.phase19_security_report,
        publication_smoke_report=args.publication_smoke_report,
        instagram_smoke_report=args.instagram_smoke_report,
        youtube_smoke_report=args.youtube_smoke_report,
        subscriber_web_summary=args.subscriber_web_summary,
        subscriber_web_pilot_gate=args.subscriber_web_pilot_gate,
        subscriber_freshness_closeout=args.subscriber_freshness_closeout,
        channel_release_deployment=args.channel_release_deployment,
        channel_release_acceptance=args.channel_release_acceptance,
    )


def _required(value: Path | None, name: str) -> Path:
    if value is None:
        raise FinalCompletionCliError(
            f"--{name} is required when --project-root is omitted."
        )
    return value


if __name__ == "__main__":
    raise SystemExit(main())
