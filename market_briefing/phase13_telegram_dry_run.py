from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from .config import RuntimeConfig
from .errors import MarketBriefingError
from .jsonio import write_json_file
from .phase10_sample_dry_run import PHASE10_BRIEFING_TYPES
from .schema_validation import JsonSchemaValidator, SchemaRegistry
from .telegram_sender import (
    AFTER_HOURS_BRIEFING,
    REGULAR_BRIEFING_TYPES,
    send_telegram_from_run_dir,
)


PHASE13_REPORT_SCHEMA_VERSION = "phase13_telegram_dry_run_report.v1"
PHASE13_DEFAULT_INPUT_DIR = Path("outputs") / "phase10_sample_dry_run" / "2026-06-07"
PHASE13_DEFAULT_OUTPUT_DIR = Path("outputs") / "phase13_telegram_dry_run"

REQUIRED_TELEGRAM_ARTIFACTS = (
    "final_briefing.json",
    "structured_briefing.json",
    "quality_review.json",
    "analyst_review.json",
    "telegram_preview.txt",
)

EXPECTED_REGULAR_DECISIONS = {"ready_to_send", "repair_required"}
EXPECTED_AFTER_HOURS_DECISIONS = {"ready_to_send", "repair_required", "do_not_send"}


class Phase13TelegramDryRunError(MarketBriefingError):
    """Raised when Phase 13 Telegram dry-run configuration is invalid."""


def generate_phase13_telegram_dry_run_report(
    *,
    project_root: Path,
    input_dir: Path,
    output_dir: Path,
    runtime: RuntimeConfig,
    briefing_types: tuple[str, ...] | None = None,
) -> dict[str, Any]:
    selected_briefing_types = _selected_briefing_types(briefing_types)
    date_kst = _date_from_input_dir(input_dir)
    report_dir = output_dir / date_kst
    validator = JsonSchemaValidator(SchemaRegistry(project_root / "schemas"))
    schema = validator.registry.load("telegram-send-manifest.schema.json")

    results = [
        _run_one_briefing(
            briefing_type=briefing_type,
            input_dir=input_dir,
            output_dir=output_dir,
            date_kst=date_kst,
            runtime=runtime,
            validator=validator,
            schema=schema,
        )
        for briefing_type in selected_briefing_types
    ]
    summary = _summary(results)
    report = {
        "schema_version": PHASE13_REPORT_SCHEMA_VERSION,
        "phase": "phase13_telegram_dry_run",
        "date_kst": date_kst,
        "input_dir": str(input_dir),
        "output_dir": str(output_dir),
        "report_dir": str(report_dir),
        "send_mode": "dry_run",
        "briefing_count": len(results),
        "briefing_types": list(selected_briefing_types),
        "required_artifacts": list(REQUIRED_TELEGRAM_ARTIFACTS),
        "summary": summary,
        "results": results,
        "acceptance_policy": {
            "pass": "Dry-run manifest is generated, schema-valid, API-free, secret-free, and policy decision is expected.",
            "needs_review": "Dry-run manifest exists but the dispatch decision is outside the expected operating policy.",
            "fail": "Input artifact missing, sender exception, manifest schema issue, API call, or secret exposure.",
        },
    }
    report_dir.mkdir(parents=True, exist_ok=True)
    write_json_file(report_dir / "phase13_telegram_dry_run_report.json", report)
    (report_dir / "phase13_telegram_dry_run_report.md").write_text(
        _render_markdown(report),
        encoding="utf-8",
    )
    return report


def _selected_briefing_types(briefing_types: tuple[str, ...] | None) -> tuple[str, ...]:
    if briefing_types is None:
        return PHASE10_BRIEFING_TYPES
    cleaned = tuple(item for item in briefing_types if item)
    if not cleaned:
        raise Phase13TelegramDryRunError("At least one briefing type is required")
    unknown = sorted(set(cleaned) - set(PHASE10_BRIEFING_TYPES))
    if unknown:
        raise Phase13TelegramDryRunError(
            "Unsupported Phase 13 briefing type(s): " + ", ".join(unknown)
        )
    return cleaned


def _run_one_briefing(
    *,
    briefing_type: str,
    input_dir: Path,
    output_dir: Path,
    date_kst: str,
    runtime: RuntimeConfig,
    validator: JsonSchemaValidator,
    schema: dict[str, Any],
) -> dict[str, Any]:
    source_run_dir = input_dir / briefing_type
    target_run_dir = output_dir / date_kst / briefing_type
    base_result: dict[str, Any] = {
        "briefing_type": briefing_type,
        "source_run_dir": str(source_run_dir),
        "run_dir": str(target_run_dir),
        "send_mode": "dry_run",
    }
    missing = _missing_artifacts(source_run_dir)
    if missing:
        return {
            **base_result,
            "status": "FAIL",
            "success": False,
            "error_type": "missing_input_artifact",
            "error_message": "Missing Telegram input artifact(s): " + ", ".join(missing),
            "missing_artifacts": missing,
            "manifest_schema_issues": [],
        }

    try:
        _copy_telegram_artifacts(source_run_dir, target_run_dir)
        result = send_telegram_from_run_dir(
            run_dir=target_run_dir,
            runtime=runtime,
            mode="dry_run",
            confirm_live_send=False,
        )
        manifest = result.manifest
        schema_issues = [
            issue.format() for issue in validator.validate(manifest, schema)
        ]
        secret_exposure = _has_secret_exposure(manifest, runtime)
        policy_match = _policy_match(
            briefing_type=briefing_type,
            dispatch_decision=str(manifest.get("dispatch_decision", "")),
        )
        status = _classification(
            schema_issues=schema_issues,
            api_call_performed=bool(manifest.get("api_call_performed")),
            secret_exposure=secret_exposure,
            policy_match=policy_match,
        )
        return {
            **base_result,
            "status": status,
            "success": status != "FAIL",
            "manifest_path": str(result.manifest_path),
            "manifest_schema_valid": not schema_issues,
            "manifest_schema_issues": schema_issues,
            "dispatch_decision": manifest.get("dispatch_decision"),
            "dispatch_status": manifest.get("dispatch_status"),
            "api_call_performed": manifest.get("api_call_performed"),
            "secret_value_exposed": secret_exposure,
            "policy_match": policy_match,
            "operator_review_required": manifest.get("dispatch_decision") != "ready_to_send",
            "payload_part_count": len(manifest.get("payload", {}).get("parts", []))
            if isinstance(manifest.get("payload"), dict)
            else 0,
            "delivery_policy": manifest.get("delivery_policy", {}),
            "error_summary": manifest.get("error_summary", []),
        }
    except Exception as exc:  # noqa: BLE001 - per-briefing failures must be reported.
        return {
            **base_result,
            "status": "FAIL",
            "success": False,
            "error_type": exc.__class__.__name__,
            "error_message": str(exc),
            "manifest_schema_issues": [],
        }


def _missing_artifacts(source_run_dir: Path) -> list[str]:
    return [
        artifact
        for artifact in REQUIRED_TELEGRAM_ARTIFACTS
        if not (source_run_dir / artifact).exists()
    ]


def _copy_telegram_artifacts(source_run_dir: Path, target_run_dir: Path) -> None:
    target_run_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = target_run_dir / "telegram_send_manifest.json"
    if manifest_path.exists():
        manifest_path.unlink()
    for artifact in REQUIRED_TELEGRAM_ARTIFACTS:
        shutil.copy2(source_run_dir / artifact, target_run_dir / artifact)


def _classification(
    *,
    schema_issues: list[str],
    api_call_performed: bool,
    secret_exposure: bool,
    policy_match: bool,
) -> str:
    if schema_issues or api_call_performed or secret_exposure:
        return "FAIL"
    if not policy_match:
        return "NEEDS_REVIEW"
    return "PASS"


def _policy_match(*, briefing_type: str, dispatch_decision: str) -> bool:
    if briefing_type in REGULAR_BRIEFING_TYPES:
        return dispatch_decision in EXPECTED_REGULAR_DECISIONS
    if briefing_type == AFTER_HOURS_BRIEFING:
        return dispatch_decision in EXPECTED_AFTER_HOURS_DECISIONS
    return False


def _has_secret_exposure(manifest: dict[str, Any], runtime: RuntimeConfig) -> bool:
    manifest_text = str(manifest)
    for key in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "TELEGRAM_MESSAGE_THREAD_ID"):
        value = runtime.value(key).strip()
        if value and value in manifest_text:
            return True
    return False


def _summary(results: list[dict[str, Any]]) -> dict[str, Any]:
    status_counts = _counts(results, "status")
    dispatch_decision_counts = _counts(results, "dispatch_decision")
    dispatch_status_counts = _counts(results, "dispatch_status")
    if status_counts.get("FAIL", 0):
        overall = "FAIL"
    elif status_counts.get("NEEDS_REVIEW", 0):
        overall = "NEEDS_REVIEW"
    else:
        overall = "PASS"
    return {
        "overall_status": overall,
        "status_counts": {
            "PASS": status_counts.get("PASS", 0),
            "NEEDS_REVIEW": status_counts.get("NEEDS_REVIEW", 0),
            "FAIL": status_counts.get("FAIL", 0),
        },
        "success_count": sum(1 for item in results if item.get("success") is True),
        "failure_count": status_counts.get("FAIL", 0),
        "operator_review_required_count": sum(
            1 for item in results if item.get("operator_review_required") is True
        ),
        "api_call_performed_count": sum(
            1 for item in results if item.get("api_call_performed") is True
        ),
        "manifest_schema_failure_count": sum(
            1 for item in results if item.get("manifest_schema_valid") is False
        ),
        "secret_exposure_count": sum(
            1 for item in results if item.get("secret_value_exposed") is True
        ),
        "dispatch_decision_counts": dispatch_decision_counts,
        "dispatch_status_counts": dispatch_status_counts,
    }


def _counts(results: list[dict[str, Any]], key: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in results:
        value = item.get(key)
        if value is None:
            continue
        text = str(value)
        counts[text] = counts.get(text, 0) + 1
    return counts


def _date_from_input_dir(input_dir: Path) -> str:
    name = input_dir.name
    if len(name) == 10 and name[4] == "-" and name[7] == "-":
        return name
    return "unknown-date"


def _render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Phase 13 Telegram Dry-run Report",
        "",
        f"- date_kst: {report['date_kst']}",
        f"- input_dir: `{report['input_dir']}`",
        f"- output_dir: `{report['output_dir']}`",
        f"- send_mode: `{report['send_mode']}`",
        f"- overall_status: **{report['summary']['overall_status']}**",
        f"- status_counts: `{report['summary']['status_counts']}`",
        f"- dispatch_decision_counts: `{report['summary']['dispatch_decision_counts']}`",
        f"- api_call_performed_count: `{report['summary']['api_call_performed_count']}`",
        "",
        "| Briefing | Status | Decision | Dispatch | Parts | Policy | Review | API | Schema | Secret |",
        "|---|---:|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for result in report["results"]:
        lines.append(
            "| "
            + " | ".join(
                [
                    str(result.get("briefing_type", "")),
                    str(result.get("status", "")),
                    str(result.get("dispatch_decision", "-")),
                    str(result.get("dispatch_status", "-")),
                    str(result.get("payload_part_count", "-")),
                    "yes" if result.get("policy_match") else "no",
                    "yes" if result.get("operator_review_required") else "no",
                    "yes" if result.get("api_call_performed") else "no",
                    "yes" if result.get("manifest_schema_valid") else "no",
                    "yes" if result.get("secret_value_exposed") else "no",
                ]
            )
            + " |"
        )

    attention = [item for item in report["results"] if item.get("status") != "PASS"]
    if attention:
        lines.extend(["", "## Review Items", ""])
        for result in attention:
            details = []
            if result.get("error_message"):
                details.append(f"error={result['error_message']}")
            if result.get("manifest_schema_issues"):
                details.append(f"schema_issues={result['manifest_schema_issues']}")
            if result.get("error_summary"):
                details.append(f"error_summary={result['error_summary']}")
            lines.append(
                f"- {result.get('briefing_type')}: {result.get('status')} "
                + ("; ".join(details) if details else "review recommended")
            )

    return "\n".join(lines) + "\n"
