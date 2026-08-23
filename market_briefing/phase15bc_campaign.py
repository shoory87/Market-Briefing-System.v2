from __future__ import annotations

from pathlib import Path
import shutil
from typing import Any

from .config import RuntimeConfig
from .errors import MarketBriefingError
from .jsonio import write_json_file
from .phase11_live_llm_dry_run import generate_phase11_live_llm_dry_run_report
from .phase13_telegram_dry_run import generate_phase13_telegram_dry_run_report
from .phase15bc_contract import (
    PHASE15BC_BATCHES,
    PHASE15BC_REPORT_SCHEMA_VERSION,
    Phase15BCCampaignError,
    selected_batch_ids,
)
from .phase15bc_input_preflight import evaluate_phase15bc_input_preflight
from .phase15bc_report import (
    build_batch_report,
    build_campaign_report,
    failed_child_reports,
    load_saved_batch_reports,
    render_markdown,
)
from .phase15bc_retry import (
    failed_briefing_types,
    load_retry_reports,
    merge_child_reports,
    reset_failed_type_artifacts,
)
from .phase15bb_closeout import (
    Phase15BBCloseoutError,
    assert_phase15bb_closeout_pass,
)
from .routing import ModelRouting


PHASE15BC_DEFAULT_INPUT_DIR = Path("outputs") / "phase15bc_live_inputs" / "2026-07-20"
PHASE15BC_DEFAULT_OUTPUT_DIR = Path("outputs") / "phase15bc_nine_briefing_campaign"


def generate_phase15bc_campaign_report(
    *,
    project_root: Path,
    input_dir: Path,
    output_dir: Path,
    runtime: RuntimeConfig | None,
    routing: ModelRouting | None,
    phase10_report_path: Path | None,
    phase15bb_closeout_report_path: Path | None = None,
    batch: str = "all",
    inter_briefing_delay_seconds: int = 65,
    retry_failed_only: bool = False,
) -> dict[str, Any]:
    date_kst = _date_from_input_dir(input_dir)
    report_dir = output_dir / date_kst
    batch_map = dict(PHASE15BC_BATCHES)
    requested_batch_ids = selected_batch_ids(batch)
    batch_reports = load_saved_batch_reports(report_dir) if batch == "aggregate" else []
    closeout = _load_closeout_gate(
        required=bool(requested_batch_ids or batch_reports),
        report_path=phase15bb_closeout_report_path,
        minimum_date_kst=date_kst,
    )
    if requested_batch_ids and (runtime is None or routing is None):
        raise Phase15BCCampaignError(
            "Phase 15BC provider execution requires runtime and routing"
        )
    input_preflight = evaluate_phase15bc_input_preflight(input_dir=input_dir)
    shared_cooldowns: dict[str, dict[str, Any]] = {}
    executable_batch_ids = requested_batch_ids if input_preflight["status"] == "PASS" else ()
    for batch_id in executable_batch_ids:
        if runtime is None or routing is None:
            raise Phase15BCCampaignError(
                "Phase 15BC executable batch is missing runtime dependencies"
            )
        configured_briefing_types = batch_map[batch_id]
        batch_dir = report_dir / "batches" / batch_id
        previous_provider_report: dict[str, Any] | None = None
        previous_telegram_report: dict[str, Any] | None = None
        if retry_failed_only:
            previous_provider_report, previous_telegram_report = (
                load_retry_reports(batch_dir)
            )
            briefing_types = failed_briefing_types(
                previous_provider_report,
                configured_briefing_types,
            )
            reset_failed_type_artifacts(
                report_dir=report_dir,
                batch_dir=batch_dir,
                date_kst=date_kst,
                briefing_types=briefing_types,
            )
        else:
            briefing_types = configured_briefing_types
            _reset_batch_run_artifacts(report_dir=report_dir, batch_dir=batch_dir)
        provider_output_dir = batch_dir / "provider"
        try:
            provider_attempt_report = generate_phase11_live_llm_dry_run_report(
                project_root=project_root,
                input_dir=input_dir,
                output_dir=provider_output_dir,
                runtime=runtime,
                routing=routing,
                phase10_report_path=phase10_report_path,
                briefing_types=briefing_types,
                llm_cooldowns=shared_cooldowns,
                inter_briefing_delay_seconds=inter_briefing_delay_seconds,
            )
        except MarketBriefingError as exc:
            provider_attempt_report, telegram_attempt_report = failed_child_reports(
                briefing_types=briefing_types,
                error=exc,
            )
        else:
            telegram_briefing_types = _telegram_eligible_types(
                provider_attempt_report
            )
            if telegram_briefing_types:
                try:
                    telegram_attempt_report = (
                        generate_phase13_telegram_dry_run_report(
                        project_root=project_root,
                        input_dir=provider_output_dir / date_kst,
                        output_dir=batch_dir / "telegram",
                        runtime=runtime,
                        briefing_types=telegram_briefing_types,
                    )
                    )
                except MarketBriefingError as exc:
                    _, telegram_attempt_report = failed_child_reports(
                        briefing_types=telegram_briefing_types,
                        error=exc,
                    )
            else:
                telegram_attempt_report = {
                    "summary": {
                        "overall_status": "FAIL",
                        "api_call_performed_count": 0,
                    },
                    "results": [],
                }
        if retry_failed_only:
            if previous_provider_report is None or previous_telegram_report is None:
                raise Phase15BCCampaignError(
                    "Phase 15BC retry state disappeared during execution"
                )
            provider_report = merge_child_reports(
                previous_provider_report,
                provider_attempt_report,
                configured_briefing_types,
                telegram=False,
            )
            if telegram_attempt_report.get("results"):
                telegram_report = merge_child_reports(
                    previous_telegram_report,
                    telegram_attempt_report,
                    configured_briefing_types,
                    telegram=True,
                )
            else:
                telegram_report = previous_telegram_report
            write_json_file(
                provider_output_dir
                / date_kst
                / "phase11_live_llm_dry_run_report.json",
                provider_report,
            )
            write_json_file(
                batch_dir
                / "telegram"
                / date_kst
                / "phase13_telegram_dry_run_report.json",
                telegram_report,
            )
        else:
            provider_report = provider_attempt_report
            telegram_report = telegram_attempt_report
        write_json_file(batch_dir / "provider_report.json", provider_report)
        write_json_file(batch_dir / "telegram_report.json", telegram_report)
        batch_reports.append(
            build_batch_report(
                batch_id=batch_id,
                provider_report=provider_report,
                telegram_report=telegram_report,
            )
        )

    report = build_campaign_report(
        date_kst=date_kst,
        input_dir=input_dir,
        output_dir=output_dir,
        report_dir=report_dir,
        batch_reports=batch_reports,
    )
    report["input_preflight"] = input_preflight
    report["phase15bb_closeout"] = closeout
    if input_preflight["status"] != "PASS":
        report["summary"]["overall_status"] = input_preflight["status"]
    report_dir.mkdir(parents=True, exist_ok=True)
    write_json_file(report_dir / "phase15bc_nine_briefing_campaign_report.json", report)
    (report_dir / "phase15bc_nine_briefing_campaign_report.md").write_text(
        render_markdown(report),
        encoding="utf-8",
    )
    return report


def _load_closeout_gate(
    *,
    required: bool,
    report_path: Path | None,
    minimum_date_kst: str,
) -> dict[str, Any] | None:
    if not required:
        return None
    if report_path is None:
        raise Phase15BBCloseoutError(
            "Phase 15BC execution or saved-batch aggregate requires a Phase 15BB closeout report"
        )
    return assert_phase15bb_closeout_pass(
        report_path,
        minimum_date_kst=minimum_date_kst,
    )


def _date_from_input_dir(input_dir: Path) -> str:
    name = input_dir.name
    if len(name) == 10 and name[4] == "-" and name[7] == "-":
        return name
    return "unknown-date"


def _reset_batch_run_artifacts(*, report_dir: Path, batch_dir: Path) -> None:
    expected_batch_dir = (report_dir / "batches" / batch_dir.name).resolve()
    if (
        batch_dir.name not in dict(PHASE15BC_BATCHES)
        or batch_dir.resolve() != expected_batch_dir
    ):
        raise Phase15BCCampaignError(
            "Phase 15BC refused to reset artifacts outside its batch directory"
        )
    for child_name in ("provider", "telegram"):
        child = batch_dir / child_name
        if child.exists():
            shutil.rmtree(child)
    for report_name in ("provider_report.json", "telegram_report.json"):
        (batch_dir / report_name).unlink(missing_ok=True)


def _telegram_eligible_types(provider_report: dict[str, Any]) -> tuple[str, ...]:
    return tuple(
        str(result.get("briefing_type", ""))
        for result in provider_report.get("results", [])
        if isinstance(result, dict)
        and result.get("status") != "FAIL"
        and str(result.get("briefing_type", "")).strip()
    )
