from __future__ import annotations

import argparse
from pathlib import Path

from .market_calendar import load_market_calendar
from .phase15bd_closeout import (
    Phase15BDCloseoutPlanRequest,
    Phase15BDCloseoutVerifyRequest,
    generate_phase15bd_closeout_plan,
    verify_phase15bd_closeout,
)
from .phase15bd_controlled_rollout import (
    Phase15BDPlanRequest,
    generate_phase15bd_controlled_rollout_plan,
)


def phase15bd_closeout_plan_command(args: argparse.Namespace) -> int:
    report = generate_phase15bd_closeout_plan(
        Phase15BDCloseoutPlanRequest(
            date_kst=args.date_kst,
            project_id=args.project_id,
            region=args.region,
            output_dir=Path(args.output_dir),
        )
    )
    print(f"status: {report['status']}")
    print(f"runtime_snapshot: {report['runtime_snapshot']}")
    print(f"runtime_snapshot_script: {report['runtime_snapshot_script']}")
    print("gcp_mutation_performed: False")
    print("telegram_api_execution: False")
    return 0


def phase15bd_closeout_verify_command(args: argparse.Namespace) -> int:
    report = verify_phase15bd_closeout(
        Phase15BDCloseoutVerifyRequest(
            date_kst=args.date_kst,
            daily_report_paths=tuple(Path(path) for path in args.daily_report),
            runtime_snapshot_path=Path(args.runtime_snapshot),
            market_calendar=load_market_calendar(Path(args.calendar)),
            output_dir=Path(args.output_dir),
            project_id=args.project_id,
            region=args.region,
        )
    )
    print(f"status: {report['status']}")
    print(f"business_day_count: {report['business_day_count']}")
    print(f"target_live_send_count: {report['target_live_send_count']}")
    print(f"issue_codes: {report['issue_codes']}")
    print("gcp_mutation_performed: False")
    print("telegram_api_execution: False")
    return 0 if report["status"] == "PASS" else 1


def phase15bd_controlled_production_rollout_plan_command(
    args: argparse.Namespace,
) -> int:
    report = generate_phase15bd_controlled_rollout_plan(
        Phase15BDPlanRequest(
            date_kst=args.date_kst,
            phase15bb_closeout_report_path=Path(args.phase15bb_closeout_report),
            phase15bc_report_path=Path(args.phase15bc_report),
            phase15i_report_path=Path(args.phase15i_report),
            output_dir=Path(args.output_dir),
        )
    )
    print(f"phase15bd_report_json: {report['artifacts']['report_json']}")
    print(f"phase15bd_report_md: {report['artifacts']['report_md']}")
    print(f"overall_status: {report['summary']['overall_status']}")
    print(f"evidence_ready: {report['summary']['evidence_ready']}")
    print("target_briefing_count: 3")
    print("monitoring_business_days: 3")
    print("gcp_execution: False")
    print("telegram_api_execution: False")
    return 1 if report["summary"]["overall_status"] == "FAIL" else 0
