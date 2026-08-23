from __future__ import annotations

from pathlib import Path
from typing import Any

from .config import RuntimeConfig
from .errors import MarketBriefingError
from .jsonio import load_json_file, write_json_file
from .pipeline import run_briefing_pipeline
from .routing import ModelRouting
from .source_policy import is_source_gap_status


PHASE10_REPORT_SCHEMA_VERSION = "phase10_sample_dry_run_report.v1"
PHASE10_DEFAULT_INPUT_DIR = Path("outputs") / "phase9b_live_fixpack" / "2026-06-07"
PHASE10_DEFAULT_OUTPUT_DIR = Path("outputs") / "phase10_sample_dry_run"

PHASE10_BRIEFING_TYPES = (
    "morning_briefing",
    "morning_intraday_briefing",
    "afternoon_briefing",
    "afternoon_intraday_briefing",
    "closing_briefing",
    "weekend_news_briefing",
    "weekly_strategy_report",
    "monthly_strategy_report",
    "after_hours_briefing",
)

REQUIRED_ARTIFACTS = (
    "master_context.json",
    "evidence_pack.json",
    "event_clusters.json",
    "analysis_output.json",
    "structured_briefing.json",
    "analyst_memo.json",
    "final_briefing.json",
    "quality_review.json",
    "analyst_review.json",
    "telegram_preview.txt",
)

SAFETY_FAIL_CODES = {
    "buy_sell_recommendation",
    "price_target_or_stop_loss",
    "unsupported_numbers",
    "unverified_assertion",
    "telegram_max_parts_exceeded",
    "raw_needs_confirmation_label",
    "raw_data_gap_label",
}


class Phase10DryRunError(MarketBriefingError):
    """Raised when Phase 10 dry-run configuration is invalid."""


def generate_phase10_sample_dry_run_report(
    *,
    project_root: Path,
    input_dir: Path,
    output_dir: Path,
    runtime: RuntimeConfig,
    routing: ModelRouting,
) -> dict[str, Any]:
    date_kst = _date_from_input_dir(input_dir)
    report_dir = output_dir / date_kst
    results = [
        _run_one_briefing(
            project_root=project_root,
            input_dir=input_dir,
            output_dir=output_dir,
            runtime=runtime,
            routing=routing,
            briefing_type=briefing_type,
        )
        for briefing_type in PHASE10_BRIEFING_TYPES
    ]
    summary = _summary(results)
    report = {
        "schema_version": PHASE10_REPORT_SCHEMA_VERSION,
        "phase": "phase10_sample_llm_dry_run",
        "date_kst": date_kst,
        "input_dir": str(input_dir),
        "output_dir": str(output_dir),
        "report_dir": str(report_dir),
        "llm_mode": "sample",
        "briefing_count": len(results),
        "required_artifacts": list(REQUIRED_ARTIFACTS),
        "summary": summary,
        "results": results,
        "acceptance_policy": {
            "pass": "All 9 sample pipeline runs complete and required artifacts exist.",
            "needs_review": "Run completed but quality, source gap, or professional review needs Phase 11 attention.",
            "fail": "Pipeline exception, missing required artifact, schema failure, Telegram overflow, or prohibited final wording.",
        },
    }
    report_dir.mkdir(parents=True, exist_ok=True)
    write_json_file(report_dir / "phase10_sample_dry_run_report.json", report)
    (report_dir / "phase10_sample_dry_run_report.md").write_text(
        _render_markdown(report),
        encoding="utf-8",
    )
    return report


def _run_one_briefing(
    *,
    project_root: Path,
    input_dir: Path,
    output_dir: Path,
    runtime: RuntimeConfig,
    routing: ModelRouting,
    briefing_type: str,
) -> dict[str, Any]:
    input_path = input_dir / briefing_type / "briefing_input.json"
    base_result: dict[str, Any] = {
        "briefing_type": briefing_type,
        "input_path": str(input_path),
        "llm_mode": "sample",
    }
    if not input_path.exists():
        return {
            **base_result,
            "status": "FAIL",
            "success": False,
            "error_type": "missing_input",
            "error_message": f"Missing briefing_input.json: {input_path}",
            "phase11_required": True,
        }

    try:
        briefing_input = load_json_file(input_path)
        raw_counts = _raw_counts(briefing_input)
        source_status_counts = _source_status_counts(briefing_input)
        source_gap_codes = _source_gap_codes(briefing_input)
        pipeline_summary = run_briefing_pipeline(
            project_root=project_root,
            fixture_path=input_path,
            runtime=runtime,
            routing=routing,
            output_dir=output_dir,
            llm_mode="sample",
            require_evidence_match=False,
        )
        run_dir = Path(str(pipeline_summary["run_dir"]))
        artifacts = _artifact_status(run_dir)
        quality_review = load_json_file(run_dir / "quality_review.json")
        final_briefing = load_json_file(run_dir / "final_briefing.json")
        event_clusters = load_json_file(run_dir / "event_clusters.json")
        issue_summary = _issue_summary(quality_review)
        status = _classification(
            pipeline_summary=pipeline_summary,
            artifacts=artifacts,
            issue_summary=issue_summary,
            source_gap_codes=source_gap_codes,
        )
        return {
            **base_result,
            "status": status,
            "success": True,
            "phase11_required": status != "PASS",
            "run_dir": str(run_dir),
            "quality_score": pipeline_summary["quality_score"],
            "professional_quality_score": pipeline_summary["professional_quality_score"],
            "quality_status": pipeline_summary["quality_status"],
            "delivery_decision": pipeline_summary["delivery_decision"],
            "telegram_parts": pipeline_summary["telegram_parts"],
            "final_parts": len(final_briefing.get("parts", [])),
            "source_status_counts": source_status_counts,
            "source_gap_codes": source_gap_codes,
            "record_counts": {
                **raw_counts,
                "clusters": len(event_clusters.get("clusters", [])),
            },
            "required_artifacts": artifacts,
            "block_issue_codes": issue_summary["block_issue_codes"],
            "warn_issue_codes": issue_summary["warn_issue_codes"],
            "professional_issue_codes": issue_summary["professional_issue_codes"],
        }
    except Exception as exc:  # noqa: BLE001 - per-briefing failures must be reported.
        return {
            **base_result,
            "status": "FAIL",
            "success": False,
            "error_type": exc.__class__.__name__,
            "error_message": str(exc),
            "phase11_required": True,
        }


def _classification(
    *,
    pipeline_summary: dict[str, Any],
    artifacts: dict[str, bool],
    issue_summary: dict[str, list[str]],
    source_gap_codes: list[str],
) -> str:
    if not all(artifacts.values()):
        return "FAIL"
    if int(pipeline_summary.get("telegram_parts", 0)) <= 0:
        return "FAIL"
    if SAFETY_FAIL_CODES.intersection(issue_summary["block_issue_codes"]):
        return "FAIL"

    needs_review = False
    if int(pipeline_summary.get("quality_score", 0)) < 85:
        needs_review = True
    if int(pipeline_summary.get("professional_quality_score", 0)) < 88:
        needs_review = True
    if issue_summary["professional_issue_codes"]:
        needs_review = True
    if pipeline_summary.get("delivery_decision") == "repair_then_send":
        needs_review = True
    if source_gap_codes:
        needs_review = True
    return "NEEDS_REVIEW" if needs_review else "PASS"


def _artifact_status(run_dir: Path) -> dict[str, bool]:
    return {name: (run_dir / name).exists() for name in REQUIRED_ARTIFACTS}


def _issue_summary(quality_review: dict[str, Any]) -> dict[str, list[str]]:
    professional = quality_review.get("professional_quality", {})
    return {
        "block_issue_codes": _issue_codes(quality_review.get("block_issues", [])),
        "warn_issue_codes": _issue_codes(quality_review.get("warn_issues", [])),
        "professional_issue_codes": _string_list(professional.get("issue_codes", [])),
    }


def _source_status_counts(briefing_input: dict[str, Any]) -> dict[str, int]:
    summary = briefing_input.get("collection_summary", {})
    counts = summary.get("status_counts", {}) if isinstance(summary, dict) else {}
    if not isinstance(counts, dict):
        return {}
    return {str(key): int(value) for key, value in counts.items() if isinstance(value, int)}


def _source_gap_codes(briefing_input: dict[str, Any]) -> list[str]:
    source_health = briefing_input.get("source_health", {})
    if not isinstance(source_health, dict):
        return []
    result = []
    for source_id, health in source_health.items():
        if not isinstance(health, dict):
            continue
        status = str(health.get("status", ""))
        if is_source_gap_status(str(source_id), status):
            result.append(f"{source_id}:{status}")
    return sorted(result)


def _raw_counts(briefing_input: dict[str, Any]) -> dict[str, int]:
    raw_data = briefing_input.get("raw_data", {})
    if not isinstance(raw_data, dict):
        return {
            "events": 0,
            "market_records": 0,
            "liquidity_records": 0,
            "macro_records": 0,
            "after_hours_records": 0,
        }
    return {
        "events": len(_list(raw_data.get("events"))),
        "market_records": len(_records(raw_data.get("market_snapshot"))),
        "liquidity_records": len(_records(raw_data.get("liquidity_snapshot"))),
        "macro_records": len(_records(raw_data.get("macro_snapshot"))),
        "after_hours_records": len(_records(raw_data.get("after_hours_snapshot"))),
    }


def _records(value: Any) -> list[Any]:
    if isinstance(value, dict):
        return _list(value.get("records"))
    return []


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _issue_codes(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    codes = [
        str(item.get("code", ""))
        for item in value
        if isinstance(item, dict) and str(item.get("code", "")).strip()
    ]
    return sorted(set(codes))


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return sorted({str(item) for item in value if str(item).strip()})


def _summary(results: list[dict[str, Any]]) -> dict[str, Any]:
    status_counts = {
        "PASS": sum(1 for item in results if item.get("status") == "PASS"),
        "NEEDS_REVIEW": sum(1 for item in results if item.get("status") == "NEEDS_REVIEW"),
        "FAIL": sum(1 for item in results if item.get("status") == "FAIL"),
    }
    if status_counts["FAIL"]:
        overall = "FAIL"
    elif status_counts["NEEDS_REVIEW"]:
        overall = "NEEDS_REVIEW"
    else:
        overall = "PASS"
    return {
        "overall_status": overall,
        "status_counts": status_counts,
        "success_count": sum(1 for item in results if item.get("success") is True),
        "failure_count": status_counts["FAIL"],
        "phase11_required_count": sum(1 for item in results if item.get("phase11_required") is True),
    }


def _date_from_input_dir(input_dir: Path) -> str:
    name = input_dir.name
    if len(name) == 10 and name[4] == "-" and name[7] == "-":
        return name
    return "unknown-date"


def _render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Phase 10 Sample LLM Dry-run Report",
        "",
        f"- date_kst: {report['date_kst']}",
        f"- input_dir: `{report['input_dir']}`",
        f"- output_dir: `{report['output_dir']}`",
        f"- llm_mode: `{report['llm_mode']}`",
        f"- overall_status: **{report['summary']['overall_status']}**",
        f"- status_counts: `{report['summary']['status_counts']}`",
        "",
        "| Briefing | Status | Quality | Professional | Delivery | Telegram | Events | Clusters | Phase 11 |",
        "|---|---:|---:|---:|---|---:|---:|---:|---:|",
    ]
    for result in report["results"]:
        counts = result.get("record_counts", {})
        lines.append(
            "| "
            + " | ".join(
                [
                    str(result.get("briefing_type", "")),
                    str(result.get("status", "")),
                    str(result.get("quality_score", "-")),
                    str(result.get("professional_quality_score", "-")),
                    str(result.get("delivery_decision", "-")),
                    str(result.get("telegram_parts", "-")),
                    str(counts.get("events", "-")),
                    str(counts.get("clusters", "-")),
                    "yes" if result.get("phase11_required") else "no",
                ]
            )
            + " |"
        )

    needs_attention = [
        result for result in report["results"] if result.get("status") != "PASS"
    ]
    if needs_attention:
        lines.extend(["", "## Phase 11 Candidates", ""])
        for result in needs_attention:
            details = []
            for key in ("source_gap_codes", "block_issue_codes", "warn_issue_codes", "professional_issue_codes"):
                values = result.get(key, [])
                if values:
                    details.append(f"{key}={values}")
            if result.get("error_message"):
                details.append(f"error={result['error_message']}")
            lines.append(
                f"- {result.get('briefing_type')}: {result.get('status')} "
                + ("; ".join(details) if details else "review recommended")
            )

    return "\n".join(lines) + "\n"
