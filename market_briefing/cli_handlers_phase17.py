from __future__ import annotations

import argparse
from pathlib import Path

from .phase17_observability_closeout import (
    verify_phase17_observability_closeout,
)
from .phase17_observability_plan import (
    generate_phase17_observability_plan,
)
from .phase17_admin_alert_plan import (
    Phase17AdminAlertPlanRequest,
    generate_phase17_admin_alert_plan,
)
from .phase17_admin_alert_closeout import (
    generate_phase17_admin_alert_closeout,
)


def phase17_observability_plan_command(args: argparse.Namespace) -> int:
    report = generate_phase17_observability_plan(
        project_id=args.project_id,
        bucket_name=args.bucket_name,
        date_kst=args.date_kst,
        output_dir=Path(args.output_dir),
    )
    print(f"phase17_report_dir: {report['report_dir']}")
    print(f"status: {report['status']}")
    print("gcp_mutation_performed: False")
    return 0


def phase17_observability_closeout_command(args: argparse.Namespace) -> int:
    report = verify_phase17_observability_closeout(
        snapshot_path=Path(args.snapshot),
        project_id=args.project_id,
        bucket_name=args.bucket_name,
        date_kst=args.date_kst,
        output_dir=Path(args.output_dir),
    )
    print(f"status: {report['status']}")
    print(f"issues: {report['issues']}")
    print("gcp_mutation_performed: False")
    print("telegram_api_call_performed: False")
    return 0 if report["status"] == "PASS" else 2


def phase17_admin_alert_plan_command(args: argparse.Namespace) -> int:
    report = generate_phase17_admin_alert_plan(
        Phase17AdminAlertPlanRequest(
            project_id=args.project_id,
            region=args.region,
            artifact_repository=args.artifact_repository,
            image_tag=args.image_tag,
            bucket_name=args.bucket_name,
            date_kst=args.date_kst,
            output_dir=Path(args.output_dir),
        )
    )
    print(f"phase17_admin_alert_report_dir: {report['report_dir']}")
    print(f"status: {report['status']}")
    print("gcp_mutation_performed: False")
    print("telegram_api_call_performed: False")
    return 0


def phase17_admin_alert_closeout_command(args: argparse.Namespace) -> int:
    report = generate_phase17_admin_alert_closeout(
        verification_path=Path(args.verification),
        smoke_report_path=Path(args.smoke_report),
        date_kst=args.date_kst,
        output_dir=Path(args.output_dir),
    )
    print(f"status: {report['status']}")
    print("gcp_mutation_performed: False")
    print("telegram_api_call_performed: False")
    return 0 if report["status"] == "PASS" else 2
