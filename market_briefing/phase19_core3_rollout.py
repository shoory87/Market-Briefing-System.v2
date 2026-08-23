from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
import re

from pydantic import BaseModel, ConfigDict

from .errors import MarketBriefingError
from .json_types import JsonObject
from .jsonio import load_json_file, write_json_file
from .market_calendar import load_market_calendar, parse_date
from .phase15bd_controlled_rollout import PHASE15BD_TARGET_BRIEFINGS
from .phase19_core3_scripts import (
    Phase19ScriptContext,
    Phase19Scripts,
    build_phase19_scripts,
)


_IDENTIFIER = re.compile(r"^[a-z0-9][a-z0-9._-]{2,127}$")


class Phase19Core3RolloutError(MarketBriefingError):
    """Raised when a Phase 19 day cannot be armed safely."""


class _Phase15BDSummary(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    overall_status: str
    evidence_ready: bool


class _Phase15BDPlan(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    schema_version: str
    date_kst: str
    summary: _Phase15BDSummary
    target_briefing_types: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Phase19DayRequest:
    date_kst: str
    phase15bd_plan_path: Path
    calendar_path: Path
    output_dir: Path
    project_id: str
    region: str
    artifact_bucket: str


@dataclass(frozen=True, slots=True)
class _GeneratedArtifacts:
    report: JsonObject
    verification_input: JsonObject
    scripts: Phase19Scripts


def generate_phase19_day_plan(request: Phase19DayRequest) -> JsonObject:
    target_date = parse_date(request.date_kst)
    _validate_identifiers(request)
    calendar = load_market_calendar(request.calendar_path)
    if not calendar.is_business_day(target_date):
        raise Phase19Core3RolloutError("target_date_not_business_day")
    phase15bd = _Phase15BDPlan.model_validate(
        load_json_file(request.phase15bd_plan_path)
    )
    _validate_phase15bd(phase15bd, target_date)
    report_dir = request.output_dir / request.date_kst
    context = Phase19ScriptContext(
        date_kst=target_date,
        project_id=request.project_id,
        region=request.region,
        artifact_bucket=request.artifact_bucket,
    )
    scripts = build_phase19_scripts(context)
    report: JsonObject = {
        "schema_version": "phase19_core3_rollout_day_plan.v1",
        "phase": "phase19_core3_three_business_day_rollout",
        "date_kst": request.date_kst,
        "status": "READY_TO_ARM",
        "approval_source": "active_goal_core3_three_business_day",
        "gcp_mutation_performed": False,
        "telegram_api_execution": False,
        "base_runtime_policy": {
            "non_target_telegram_mode": "dry_run",
            "safe_llm_mode": "sample",
            "safe_llm_run_call_budget": 2,
            "safe_llm_max_retries": 0,
        },
        "target_briefing_types": list(PHASE15BD_TARGET_BRIEFINGS),
        "live_runtime_policy": {
            "llm_mode": "live",
            "llm_run_call_budget": 10,
            "llm_max_retries": 0,
            "telegram_mode": "live",
            "exact_date_scheduler": True,
        },
        "safety_policy": {
            "one_business_day_only": True,
            "strict_verification_after_window": True,
            "guaranteed_safe_restore": True,
            "iam_change": False,
            "secret_access": False,
            "cloud_tasks": False,
        },
        "artifacts": _artifact_paths(report_dir),
    }
    verification_input: JsonObject = {
        "schema_version": "phase19_phase15ae_verification_input.v1",
        "date_kst": request.date_kst,
        "target_briefing_types": list(PHASE15BD_TARGET_BRIEFINGS),
        "llm_call_budget_policy": {
            "target_llm_run_call_budget": 10,
        },
    }
    _write_artifacts(
        report_dir,
        _GeneratedArtifacts(
            report=report,
            verification_input=verification_input,
            scripts=scripts,
        ),
    )
    return report


def _validate_identifiers(request: Phase19DayRequest) -> None:
    for value in (
        request.project_id,
        request.region,
        request.artifact_bucket,
    ):
        if _IDENTIFIER.fullmatch(value) is None:
            raise Phase19Core3RolloutError("deployment_identifier_invalid")


def _validate_phase15bd(plan: _Phase15BDPlan, target_date: date) -> None:
    if (
        plan.schema_version
        != "phase15bd_controlled_production_rollout_plan.v1"
    ):
        raise Phase19Core3RolloutError("phase15bd_schema_invalid")
    if parse_date(plan.date_kst) != target_date:
        raise Phase19Core3RolloutError("phase15bd_date_mismatch")
    if (
        plan.summary.overall_status != "READY_FOR_OPERATOR_APPROVAL"
        or not plan.summary.evidence_ready
    ):
        raise Phase19Core3RolloutError("phase15bd_not_ready")
    if plan.target_briefing_types != PHASE15BD_TARGET_BRIEFINGS:
        raise Phase19Core3RolloutError("phase15bd_target_scope_invalid")


def _artifact_paths(report_dir: Path) -> JsonObject:
    return {
        "report_json": str(report_dir / "phase19_core3_day_plan.json"),
        "report_md": str(report_dir / "phase19_core3_day_plan.md"),
        "precheck_script": str(
            report_dir / "gcloud_19_precheck.dry_run.ps1"
        ),
        "arm_script": str(
            report_dir / "gcloud_19_arm_day.operator_run.ps1"
        ),
        "monitor_script": str(
            report_dir / "gcloud_19_monitoring.dry_run.ps1"
        ),
        "fetch_script": str(
            report_dir / "gcloud_19_fetch_manifests.dry_run.ps1"
        ),
        "restore_script": str(
            report_dir / "gcloud_19_restore_safe.operator_run.ps1"
        ),
        "closeout_script": str(
            report_dir / "gcloud_19_closeout.operator_run.ps1"
        ),
    }


def _write_artifacts(
    report_dir: Path,
    artifacts: _GeneratedArtifacts,
) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    write_json_file(
        report_dir / "phase19_core3_day_plan.json",
        artifacts.report,
    )
    write_json_file(
        report_dir / "phase19_verification_input.json",
        artifacts.verification_input,
    )
    files = {
        "gcloud_19_precheck.dry_run.ps1": artifacts.scripts.precheck,
        "gcloud_19_arm_day.operator_run.ps1": artifacts.scripts.arm,
        "gcloud_19_monitoring.dry_run.ps1": artifacts.scripts.monitor,
        "gcloud_19_fetch_manifests.dry_run.ps1": artifacts.scripts.fetch,
        "gcloud_19_restore_safe.operator_run.ps1": artifacts.scripts.restore,
        "gcloud_19_closeout.operator_run.ps1": artifacts.scripts.closeout,
    }
    for filename, content in files.items():
        (report_dir / filename).write_text(content, encoding="utf-8")
    (report_dir / "phase19_core3_day_plan.md").write_text(
        _render(artifacts.report),
        encoding="utf-8",
    )


def _render(report: JsonObject) -> str:
    return "\n".join(
        [
            "# Phase 19 Core-3 Rollout Day",
            "",
            f"- date_kst: `{report['date_kst']}`",
            f"- status: `{report['status']}`",
            "- scope: core 3 only",
            "- non-target Telegram: dry_run",
            "- base Jobs are restored after strict verification",
            "- IAM and Secret changes: none",
            "",
        ]
    )
