from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from .config import RuntimeConfig
from .errors import MarketBriefingError
from .jsonio import load_json_file, write_json_file
from .phase13_telegram_dry_run import REQUIRED_TELEGRAM_ARTIFACTS
from .schema_validation import JsonSchemaValidator, SchemaRegistry
from .telegram_sender import TelegramSendMessage, send_telegram_from_run_dir


PHASE13D_REPORT_SCHEMA_VERSION = "phase13_live_smoke_report.v1"
PHASE13D_DEFAULT_INPUT_REPORT = (
    Path("outputs")
    / "phase13_telegram_dry_run"
    / "2026-06-07"
    / "phase13_telegram_dry_run_report.json"
)
PHASE13D_DEFAULT_OUTPUT_DIR = Path("outputs") / "phase13d_live_smoke"


class Phase13LiveSmokeError(MarketBriefingError):
    """Raised when Phase 13D live smoke configuration is invalid."""


def generate_phase13_live_smoke_report(
    *,
    project_root: Path,
    input_report_path: Path,
    output_dir: Path,
    runtime: RuntimeConfig,
    source_run_dir: Path | None = None,
    briefing_type: str | None = None,
    confirm_live_send: bool = False,
    send_message: TelegramSendMessage | None = None,
) -> dict[str, Any]:
    selection = _select_source(
        input_report_path=input_report_path,
        source_run_dir=source_run_dir,
        briefing_type=briefing_type,
    )
    date_kst = selection["date_kst"]
    selected_briefing_type = selection["briefing_type"]
    selected_source_run_dir = Path(selection["source_run_dir"])
    target_run_dir = output_dir / date_kst / selected_briefing_type
    validator = JsonSchemaValidator(SchemaRegistry(project_root / "schemas"))
    schema = validator.registry.load("telegram-send-manifest.schema.json")

    result = _run_live_smoke(
        source_run_dir=selected_source_run_dir,
        target_run_dir=target_run_dir,
        runtime=runtime,
        confirm_live_send=confirm_live_send,
        send_message=send_message,
        validator=validator,
        schema=schema,
    )
    status = _classification(result)
    report_dir = output_dir / date_kst
    report = {
        "schema_version": PHASE13D_REPORT_SCHEMA_VERSION,
        "phase": "phase13_live_smoke",
        "date_kst": date_kst,
        "input_report_path": str(input_report_path),
        "output_dir": str(output_dir),
        "report_dir": str(report_dir),
        "briefing_type": selected_briefing_type,
        "source_run_dir": str(selected_source_run_dir),
        "run_dir": str(target_run_dir),
        "send_mode": "live",
        "live_send_confirmed": confirm_live_send,
        "summary": {
            "overall_status": status,
            "api_call_performed": result.get("api_call_performed", False),
            "dispatch_decision": result.get("dispatch_decision", ""),
            "dispatch_status": result.get("dispatch_status", ""),
            "attempt_count": result.get("attempt_count", 0),
            "manifest_schema_valid": result.get("manifest_schema_valid", False),
            "secret_value_exposed": result.get("secret_value_exposed", False),
        },
        "result": result,
        "acceptance_policy": {
            "pass": "One selected ready_to_send briefing is sent live with explicit confirmation, schema-valid manifest, and no secret exposure.",
            "blocked": "The live smoke did not call Telegram or was blocked by operator confirmation, missing secret, duplicate send, or policy guard.",
            "fail": "Telegram API failed, schema validation failed, a secret was exposed, or an unexpected exception occurred.",
        },
    }
    report_dir.mkdir(parents=True, exist_ok=True)
    write_json_file(report_dir / "phase13_live_smoke_report.json", report)
    (report_dir / "phase13_live_smoke_report.md").write_text(
        _render_markdown(report),
        encoding="utf-8",
    )
    return report


def _select_source(
    *,
    input_report_path: Path,
    source_run_dir: Path | None,
    briefing_type: str | None,
) -> dict[str, str]:
    if source_run_dir is not None:
        selected_briefing_type = briefing_type or source_run_dir.name
        return {
            "date_kst": _date_from_source_run_dir(source_run_dir),
            "briefing_type": selected_briefing_type,
            "source_run_dir": str(source_run_dir),
        }

    report = load_json_file(input_report_path)
    results = [item for item in report.get("results", []) if isinstance(item, dict)]
    ready_results = [
        item
        for item in results
        if item.get("dispatch_decision") == "ready_to_send"
        and (not briefing_type or item.get("briefing_type") == briefing_type)
    ]
    if not ready_results:
        raise Phase13LiveSmokeError("No ready_to_send Phase 13C result is available for live smoke")
    if len(ready_results) > 1 and not briefing_type:
        names = ", ".join(str(item.get("briefing_type", "")) for item in ready_results)
        raise Phase13LiveSmokeError(
            "Multiple ready_to_send results found; specify --briefing-type. Candidates: "
            + names
        )
    selected = ready_results[0]
    return {
        "date_kst": str(report.get("date_kst") or _date_from_input_report(input_report_path)),
        "briefing_type": str(selected.get("briefing_type", "")),
        "source_run_dir": str(selected.get("run_dir", "")),
    }


def _run_live_smoke(
    *,
    source_run_dir: Path,
    target_run_dir: Path,
    runtime: RuntimeConfig,
    confirm_live_send: bool,
    send_message: TelegramSendMessage | None,
    validator: JsonSchemaValidator,
    schema: dict[str, Any],
) -> dict[str, Any]:
    missing = _missing_artifacts(source_run_dir)
    if missing:
        return {
            "status": "FAIL",
            "success": False,
            "error_type": "missing_input_artifact",
            "error_message": "Missing Telegram input artifact(s): " + ", ".join(missing),
            "missing_artifacts": missing,
        }
    try:
        _copy_required_artifacts(source_run_dir, target_run_dir)
        send_result = send_telegram_from_run_dir(
            run_dir=target_run_dir,
            runtime=runtime,
            mode="live",
            confirm_live_send=confirm_live_send,
            send_message=send_message,
        )
        manifest = send_result.manifest
        schema_issues = [
            issue.format() for issue in validator.validate(manifest, schema)
        ]
        secret_exposure = _has_secret_exposure(manifest, runtime)
        return {
            "status": "PENDING_CLASSIFICATION",
            "success": True,
            "manifest_path": str(send_result.manifest_path),
            "manifest_schema_valid": not schema_issues,
            "manifest_schema_issues": schema_issues,
            "dispatch_decision": manifest.get("dispatch_decision"),
            "dispatch_status": manifest.get("dispatch_status"),
            "api_call_performed": manifest.get("api_call_performed"),
            "live_send_confirmed": manifest.get("live_send_confirmed"),
            "attempt_count": len(manifest.get("attempts", [])),
            "attempts": manifest.get("attempts", []),
            "error_summary": manifest.get("error_summary", []),
            "secret_value_exposed": secret_exposure,
            "payload_part_count": len(manifest.get("payload", {}).get("parts", []))
            if isinstance(manifest.get("payload"), dict)
            else 0,
        }
    except Exception as exc:  # noqa: BLE001 - live smoke report must preserve failure context.
        return {
            "status": "FAIL",
            "success": False,
            "error_type": exc.__class__.__name__,
            "error_message": str(exc),
        }


def _classification(result: dict[str, Any]) -> str:
    if result.get("status") == "FAIL":
        return "FAIL"
    if result.get("manifest_schema_valid") is False or result.get("secret_value_exposed") is True:
        return "FAIL"
    dispatch_status = str(result.get("dispatch_status", ""))
    if dispatch_status == "sent" and result.get("api_call_performed") is True:
        return "PASS"
    if dispatch_status in {"blocked", "skipped"}:
        return "BLOCKED"
    return "FAIL"


def _missing_artifacts(source_run_dir: Path) -> list[str]:
    return [
        artifact
        for artifact in REQUIRED_TELEGRAM_ARTIFACTS
        if not (source_run_dir / artifact).exists()
    ]


def _copy_required_artifacts(source_run_dir: Path, target_run_dir: Path) -> None:
    target_run_dir.mkdir(parents=True, exist_ok=True)
    for artifact in REQUIRED_TELEGRAM_ARTIFACTS:
        shutil.copy2(source_run_dir / artifact, target_run_dir / artifact)


def _has_secret_exposure(manifest: dict[str, Any], runtime: RuntimeConfig) -> bool:
    manifest_text = str(manifest)
    for key in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "TELEGRAM_MESSAGE_THREAD_ID"):
        value = runtime.value(key).strip()
        if value and value in manifest_text:
            return True
    return False


def _date_from_source_run_dir(source_run_dir: Path) -> str:
    parent = source_run_dir.parent.name
    if len(parent) == 10 and parent[4] == "-" and parent[7] == "-":
        return parent
    return "unknown-date"


def _date_from_input_report(path: Path) -> str:
    parent = path.parent.name
    if len(parent) == 10 and parent[4] == "-" and parent[7] == "-":
        return parent
    return "unknown-date"


def _render_markdown(report: dict[str, Any]) -> str:
    result = report["result"]
    lines = [
        "# Phase 13D Telegram Live Smoke Report",
        "",
        f"- date_kst: {report['date_kst']}",
        f"- briefing_type: `{report['briefing_type']}`",
        f"- source_run_dir: `{report['source_run_dir']}`",
        f"- run_dir: `{report['run_dir']}`",
        f"- overall_status: **{report['summary']['overall_status']}**",
        f"- live_send_confirmed: `{report['live_send_confirmed']}`",
        f"- dispatch_decision: `{report['summary']['dispatch_decision']}`",
        f"- dispatch_status: `{report['summary']['dispatch_status']}`",
        f"- api_call_performed: `{report['summary']['api_call_performed']}`",
        f"- attempt_count: `{report['summary']['attempt_count']}`",
        "",
        "## Result",
        "",
        "| Manifest | Schema | Secret | Parts |",
        "|---|---:|---:|---:|",
        "| "
        + " | ".join(
            [
                str(result.get("manifest_path", "-")),
                "yes" if result.get("manifest_schema_valid") else "no",
                "yes" if result.get("secret_value_exposed") else "no",
                str(result.get("payload_part_count", "-")),
            ]
        )
        + " |",
    ]
    if result.get("error_summary"):
        lines.extend(["", "## Error Summary", ""])
        for error in result["error_summary"]:
            if isinstance(error, dict):
                lines.append(f"- {error.get('category')}: {error.get('message')}")
    if result.get("error_message"):
        lines.extend(["", "## Error", "", f"- {result['error_message']}"])
    return "\n".join(lines) + "\n"
