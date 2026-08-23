from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
import re
from typing import Final, Literal, TypeVar, TypedDict

from pydantic import BaseModel, ValidationError

from .errors import MarketBriefingError
from .jsonio import write_json_file
from .market_calendar import MarketCalendar
from .phase15bd_closeout_models import (
    DailyVerificationReport,
    RuntimeStateSnapshot,
)
from .phase15bd_closeout_scripts import (
    Phase15BDRuntimeSnapshotRequest,
    build_phase15bd_runtime_snapshot_script,
)
from .phase15bd_closeout_validation import (
    CloseoutValidationEvidence,
    CloseoutValidationScope,
    collect_closeout_issue_codes,
)


SCHEMA_VERSION: Final = "phase15bd_controlled_production_rollout_closeout.v1"
DEFAULT_OUTPUT_DIR: Final = Path("outputs") / "phase15bd_controlled_production_rollout"
IDENTIFIER_PATTERN: Final = re.compile(r"^[a-z0-9][a-z0-9._-]{2,127}$")
ModelT = TypeVar("ModelT", bound=BaseModel)


class Phase15BDCloseoutError(MarketBriefingError):
    """Raised when Phase 15BD closeout evidence cannot be parsed safely."""


@dataclass(frozen=True, slots=True)
class Phase15BDCloseoutPlanRequest:
    date_kst: str
    project_id: str
    region: str
    output_dir: Path = DEFAULT_OUTPUT_DIR


@dataclass(frozen=True, slots=True)
class Phase15BDCloseoutVerifyRequest:
    date_kst: str
    daily_report_paths: tuple[Path, ...]
    runtime_snapshot_path: Path
    market_calendar: MarketCalendar
    output_dir: Path = DEFAULT_OUTPUT_DIR
    project_id: str = "marketsignalnote-v2"
    region: str = "asia-northeast3"


class Phase15BDCloseoutPlanPayload(TypedDict):
    schema_version: str
    phase: str
    date_kst: str
    status: Literal["NOT_RUN"]
    gcp_mutation_performed: bool
    telegram_api_execution: bool
    runtime_snapshot: str
    runtime_snapshot_script: str


class Phase15BDCloseoutPayload(TypedDict):
    schema_version: str
    phase: str
    date_kst: str
    status: Literal["PASS", "FAIL"]
    business_day_count: int
    target_live_send_count: int
    issue_codes: list[str]
    daily_report_paths: list[str]
    runtime_snapshot_path: str
    gcp_mutation_performed: bool
    telegram_api_execution: bool


def generate_phase15bd_closeout_plan(
    request: Phase15BDCloseoutPlanRequest,
) -> Phase15BDCloseoutPlanPayload:
    _validate_common(request.date_kst, request.project_id, request.region)
    report_dir = (request.output_dir / request.date_kst).resolve()
    report_dir.mkdir(parents=True, exist_ok=True)
    snapshot_path = report_dir / "phase15bd_runtime_state_snapshot.json"
    script_path = report_dir / "gcloud_15bd_runtime_snapshot.dry_run.ps1"
    report: Phase15BDCloseoutPlanPayload = {
        "schema_version": SCHEMA_VERSION,
        "phase": "phase15bd_controlled_production_rollout_closeout",
        "date_kst": request.date_kst,
        "status": "NOT_RUN",
        "gcp_mutation_performed": False,
        "telegram_api_execution": False,
        "runtime_snapshot": str(snapshot_path),
        "runtime_snapshot_script": str(script_path),
    }
    write_json_file(report_dir / "phase15bd_rollout_report.json", report)
    script_path.write_text(
        build_phase15bd_runtime_snapshot_script(
            Phase15BDRuntimeSnapshotRequest(
                date_kst=request.date_kst,
                project_id=request.project_id,
                region=request.region,
                snapshot_path=snapshot_path,
            )
        ),
        encoding="utf-8",
    )
    return report


def verify_phase15bd_closeout(
    request: Phase15BDCloseoutVerifyRequest,
) -> Phase15BDCloseoutPayload:
    final_date = _validate_common(
        request.date_kst,
        request.project_id,
        request.region,
    )
    daily_reports = tuple(
        _read_evidence(path, DailyVerificationReport)
        for path in request.daily_report_paths
    )
    snapshot = _read_evidence(
        request.runtime_snapshot_path,
        RuntimeStateSnapshot,
    )
    issue_codes = collect_closeout_issue_codes(
        CloseoutValidationEvidence(
            reports=daily_reports,
            snapshot=snapshot,
        ),
        CloseoutValidationScope(
            final_date=final_date,
            calendar=request.market_calendar,
            project_id=request.project_id,
            region=request.region,
        ),
    )
    report: Phase15BDCloseoutPayload = {
        "schema_version": SCHEMA_VERSION,
        "phase": "phase15bd_controlled_production_rollout_closeout",
        "date_kst": request.date_kst,
        "status": "PASS" if not issue_codes else "FAIL",
        "business_day_count": len({item.date_kst for item in daily_reports}),
        "target_live_send_count": sum(
            int(target.live_send_confirmed)
            for daily in daily_reports
            for target in daily.target_results
        ),
        "issue_codes": issue_codes,
        "daily_report_paths": [str(path.resolve()) for path in request.daily_report_paths],
        "runtime_snapshot_path": str(request.runtime_snapshot_path.resolve()),
        "gcp_mutation_performed": False,
        "telegram_api_execution": False,
    }
    report_dir = (request.output_dir / request.date_kst).resolve()
    report_dir.mkdir(parents=True, exist_ok=True)
    write_json_file(report_dir / "phase15bd_rollout_report.json", report)
    (report_dir / "phase15bd_rollout_report.md").write_text(
        _render_markdown(report),
        encoding="utf-8",
    )
    return report


def _read_evidence(path: Path, model_type: type[ModelT]) -> ModelT:
    try:
        return model_type.model_validate_json(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise Phase15BDCloseoutError(f"Evidence is not readable: {path}") from exc
    except ValidationError as exc:
        raise Phase15BDCloseoutError(f"Evidence is malformed: {path}") from exc


def _validate_common(date_kst: str, project_id: str, region: str) -> date:
    parsed = _parse_date(date_kst)
    if IDENTIFIER_PATTERN.fullmatch(project_id) is None:
        raise Phase15BDCloseoutError("project_id is unsafe")
    if IDENTIFIER_PATTERN.fullmatch(region) is None:
        raise Phase15BDCloseoutError("region is unsafe")
    return parsed


def _parse_date(value: str) -> date:
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise Phase15BDCloseoutError("date must use YYYY-MM-DD") from exc
    if parsed.isoformat() != value:
        raise Phase15BDCloseoutError("date must use YYYY-MM-DD")
    return parsed


def _render_markdown(report: Phase15BDCloseoutPayload) -> str:
    issues = "\n".join(f"- `{code}`" for code in report["issue_codes"])
    return "\n".join(
        [
            "# Phase 15BD Rollout Closeout",
            "",
            f"- status: `{report['status']}`",
            f"- business days: `{report['business_day_count']}`",
            f"- confirmed target sends: `{report['target_live_send_count']}`",
            "- verifier GCP mutation: `false`",
            "- verifier Telegram API execution: `false`",
            "",
            "## Issues",
            "",
            issues or "- none",
            "",
        ]
    )
