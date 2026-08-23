from __future__ import annotations

import argparse
from pathlib import Path

from .dashboard_operations_closeout import (
    DEFAULT_OUTPUT_DIR,
    DashboardOperationsCloseoutRequest,
    generate_dashboard_operations_closeout,
)
from .dashboard_operations_evidence import (
    AuthenticatedQaReportRequest,
    ProductionSmokeReportRequest,
    QaCaptureInput,
    QaSurface,
    create_authenticated_qa_report,
    create_production_smoke_report,
)
from .dashboard_confirmation_reuse_probe import (
    create_confirmation_reuse_contract_report,
)


def dashboard_authenticated_qa_report_command(
    args: argparse.Namespace,
) -> int:
    output_path = Path(args.output)
    create_authenticated_qa_report(
        AuthenticatedQaReportRequest(
            date_kst=args.date_kst,
            dashboard_revision=args.dashboard_revision,
            captures=(
                _capture_input(args, "desktop", "operations"),
                _capture_input(args, "mobile", "operations"),
                _capture_input(args, "confirmation", "confirmation"),
            ),
            console_error_count=args.console_error_count,
            secret_exposure_count=args.secret_exposure_count,
            telegram_api_call_count=args.telegram_api_call_count,
            output_path=output_path,
        )
    )
    print(f"authenticated_qa_report: {output_path.resolve()}")
    return 0


def dashboard_production_smoke_report_command(
    args: argparse.Namespace,
) -> int:
    output_path = Path(args.output)
    create_production_smoke_report(
        ProductionSmokeReportRequest(
            date_kst=args.date_kst,
            briefing_type=args.briefing_type,
            sample_report_path=Path(args.sample_report),
            pause_audit_event_paths=tuple(
                Path(path) for path in args.pause_audit_event
            ),
            resume_audit_event_paths=tuple(
                Path(path) for path in args.resume_audit_event
            ),
            duplicate_confirmation_capture=Path(
                args.duplicate_confirmation_capture
            ),
            duplicate_confirmation_status_code=(
                args.duplicate_confirmation_status_code
            ),
            duplicate_confirmation_contract_path=Path(
                args.duplicate_confirmation_contract
            ),
            duplicate_send_manifest_path=Path(
                args.duplicate_send_manifest
            ),
            runtime_before_path=Path(args.runtime_before),
            runtime_after_path=Path(args.runtime_after),
            telegram_api_call_count=args.telegram_api_call_count,
            secret_exposure_count=args.secret_exposure_count,
            raw_payload_persisted=False,
            output_path=output_path,
        )
    )
    print(f"production_smoke_report: {output_path.resolve()}")
    return 0


def dashboard_confirmation_reuse_contract_command(
    args: argparse.Namespace,
) -> int:
    report = create_confirmation_reuse_contract_report(Path(args.output))
    print(f"confirmation_reuse_contract: {Path(args.output).resolve()}")
    print(f"status: {report['status']}")
    print("cloud_api_call_performed: False")
    print("telegram_api_call_performed: False")
    return 0 if report["status"] == "PASS" else 2


def dashboard_operations_closeout_command(args: argparse.Namespace) -> int:
    report = generate_dashboard_operations_closeout(
        DashboardOperationsCloseoutRequest(
            runtime_verification_path=Path(args.runtime_verification),
            authenticated_qa_path=Path(args.authenticated_qa),
            production_smoke_path=Path(args.production_smoke),
            date_kst=args.date_kst,
            output_dir=Path(args.output_dir),
        )
    )
    print(f"status: {report['status']}")
    print("gcp_mutation_performed: False")
    print("telegram_api_call_performed: False")
    return 0 if report["status"] == "PASS" else 2


def register_phase18_commands(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    qa = subparsers.add_parser(
        "phase18-dashboard-authenticated-qa-report",
        help="Create file-bound Phase 18 authenticated browser QA evidence.",
    )
    qa.add_argument("--date-kst", required=True)
    qa.add_argument("--dashboard-revision", required=True)
    _add_capture_arguments(qa, "desktop")
    _add_capture_arguments(qa, "mobile")
    _add_capture_arguments(qa, "confirmation")
    qa.add_argument("--console-error-count", type=int, required=True)
    qa.add_argument("--secret-exposure-count", type=int, required=True)
    qa.add_argument("--telegram-api-call-count", type=int, required=True)
    qa.add_argument("--output", required=True)
    qa.set_defaults(func=dashboard_authenticated_qa_report_command)

    reuse_contract = subparsers.add_parser(
        "phase18-dashboard-confirmation-reuse-contract",
        help="Create no-network Phase 18 confirmation reuse evidence.",
    )
    reuse_contract.add_argument("--output", required=True)
    reuse_contract.set_defaults(
        func=dashboard_confirmation_reuse_contract_command
    )

    smoke = subparsers.add_parser(
        "phase18-dashboard-production-smoke-report",
        help="Create audit- and manifest-bound Phase 18 smoke evidence.",
    )
    smoke.add_argument("--date-kst", required=True)
    smoke.add_argument("--briefing-type", required=True)
    smoke.add_argument("--sample-report", required=True)
    smoke.add_argument(
        "--pause-audit-event",
        action="append",
        required=True,
    )
    smoke.add_argument(
        "--resume-audit-event",
        action="append",
        required=True,
    )
    smoke.add_argument("--duplicate-confirmation-capture", required=True)
    smoke.add_argument(
        "--duplicate-confirmation-status-code",
        type=int,
        required=True,
    )
    smoke.add_argument("--duplicate-confirmation-contract", required=True)
    smoke.add_argument("--duplicate-send-manifest", required=True)
    smoke.add_argument("--runtime-before", required=True)
    smoke.add_argument("--runtime-after", required=True)
    smoke.add_argument("--telegram-api-call-count", type=int, required=True)
    smoke.add_argument("--secret-exposure-count", type=int, required=True)
    smoke.add_argument("--output", required=True)
    smoke.set_defaults(func=dashboard_production_smoke_report_command)

    closeout = subparsers.add_parser(
        "phase18-dashboard-operations-closeout",
        help="Aggregate strict Phase 18 runtime, QA, and operation smoke evidence.",
    )
    closeout.add_argument("--runtime-verification", required=True)
    closeout.add_argument("--authenticated-qa", required=True)
    closeout.add_argument("--production-smoke", required=True)
    closeout.add_argument("--date-kst", required=True)
    closeout.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    closeout.set_defaults(func=dashboard_operations_closeout_command)


def _add_capture_arguments(
    parser: argparse.ArgumentParser,
    prefix: str,
) -> None:
    parser.add_argument(f"--{prefix}-capture", required=True)
    parser.add_argument(f"--{prefix}-width", type=int, required=True)
    parser.add_argument(f"--{prefix}-height", type=int, required=True)
    parser.add_argument(
        f"--{prefix}-horizontal-overflow",
        type=int,
        required=True,
    )
    parser.add_argument(
        f"--{prefix}-small-control-count",
        type=int,
        required=True,
    )


def _capture_input(
    args: argparse.Namespace,
    prefix: str,
    surface: QaSurface,
) -> QaCaptureInput:
    return QaCaptureInput(
        path=Path(getattr(args, f"{prefix}_capture")),
        surface=surface,
        viewport_width=getattr(args, f"{prefix}_width"),
        viewport_height=getattr(args, f"{prefix}_height"),
        horizontal_overflow=getattr(
            args,
            f"{prefix}_horizontal_overflow",
        ),
        visible_controls_below_44px=getattr(
            args,
            f"{prefix}_small_control_count",
        ),
    )
