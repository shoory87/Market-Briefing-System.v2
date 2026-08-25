from __future__ import annotations

import hashlib
import json
import subprocess
import unittest
from pathlib import Path
from typing import ClassVar, Final

from pydantic import JsonValue, ValidationError

from market_briefing.config import RuntimeConfig
from market_briefing.json_types import JsonObject
from market_briefing.schema_validation import JsonSchemaValidator, SchemaRegistry
from market_briefing.telegram_sender_models import (
    TelegramApiResult,
    TelegramSendMessage,
)
from tests.durable_idempotency_receipt_cases import (
    OwnershipAudit,
    OwnershipRegistry,
    OwnershipRegistryError,
    Task6OwnershipBaseline,
)
from tests.telegram_sender_recovery_store_support import OrderedRecoveryStore

__all__ = [
    "PARTS",
    "OrderedRecoveryStore",
    "TelegramSendCall",
    "TelegramSenderTestCase",
    "audit_ownership",
    "cloud_runtime",
    "fixed_sender",
    "later_authorized_registry_paths",
    "require_ownership",
    "write_env",
    "write_run_dir",
]

PARTS = ("오후장은 수급과 거래대금으로 오전 시나리오를 검증하는 구간입니다.",)
TelegramSendCall = tuple[str, str, JsonObject, int]
_TASK6_OWNERSHIP_REPAIR_PATHS = frozenset(
    ("tests/telegram_sender_recovery_store_support.py",)
)
_LATER_OWNER_TASKS: Final = frozenset(range(8, 18))


def fixed_sender(
    result: TelegramApiResult,
    calls: list[TelegramSendCall],
) -> TelegramSendMessage:
    def send(
        bot_token: str,
        chat_id: str,
        payload: JsonObject,
        timeout_seconds: int,
    ) -> TelegramApiResult:
        calls.append((bot_token, chat_id, payload, timeout_seconds))
        return result

    return send


class TelegramSenderTestCase(unittest.TestCase):
    root: ClassVar[Path] = Path(__file__).resolve().parents[1]
    registry: ClassVar[SchemaRegistry] = SchemaRegistry(root / "schemas")
    validator: ClassVar[JsonSchemaValidator] = JsonSchemaValidator(registry)
    schema: ClassVar[JsonObject] = registry.load("telegram-send-manifest.schema.json")


def write_run_dir(
    run_dir: Path,
    *,
    briefing_type: str = "afternoon_briefing",
    parts: list[str] | None = None,
    delivery_decision: str = "send",
    after_hours_trigger: str
    | bool = "시간외 거래 변화가 내일 전략을 바꿀 수 있습니다.",
) -> None:
    selected_parts = parts or list(PARTS)
    selected_json: list[JsonValue] = list(selected_parts)
    telegram: JsonObject = {"max_parts": 3, "target_parts": 1, "parts": selected_json}
    run_dir.mkdir(parents=True, exist_ok=True)
    final_briefing: JsonObject = {
        "schema_version": "final_briefing.v1",
        "as_of_kst": "2026-06-12 12:20",
        "briefing_type": briefing_type,
        "title": "오후 브리핑",
        "prompt_profile": "final_writer.test.v1",
        "facts_locked": True,
        "max_parts": 3,
        "parts": selected_json,
        "source_refs": [],
        "derived_from": {
            "master_context": "master_context.json",
            "evidence_pack": "evidence_pack.json",
            "event_clusters": "event_clusters.json",
            "analysis_output": "analysis_output.json",
            "structured_briefing": "structured_briefing.json",
            "analyst_memo": "analyst_memo.json",
        },
    }
    structured: JsonObject = {
        "briefing_type": briefing_type,
        "datetime_kst": "2026-06-12 12:20",
        "delivery_policy": {"schedule_type": "regular"},
        "analyst_take": {"after_hours_trigger": after_hours_trigger},
        "telegram": telegram,
    }
    quality: JsonObject = {
        "briefing_type": briefing_type,
        "schedule_type": "non_regular"
        if briefing_type == "after_hours_briefing"
        else "regular",
        "quality_score": 94,
        "professional_quality": {"score": 98, "issue_codes": []},
        "status": "send_with_review_recommended",
        "delivery_decision": delivery_decision,
        "block_issues": [],
        "warn_issues": [],
        "quality_flags": {},
        "repair_actions": [],
        "needs_human_review": False,
        "review_summary": "통과",
    }
    analyst_review: JsonObject = {
        "briefing_type": briefing_type,
        "reviewer_step": "test",
        "professional_quality_score": 92,
        "passed": True,
        "issue_codes": [],
        "dimension_scores": [],
        "rewrite_instructions": [],
        "facts_locked": True,
        "reviewer_summary": "통과",
    }
    documents: dict[str, JsonObject] = {
        "final_briefing.json": final_briefing,
        "structured_briefing.json": structured,
        "quality_review.json": quality,
        "analyst_review.json": analyst_review,
    }
    for name, payload in documents.items():
        _ = (run_dir / name).write_text(
            json.dumps(payload, ensure_ascii=False),
            encoding="utf-8",
        )
    _ = (run_dir / "telegram_preview.txt").write_text(
        "\n\n".join(selected_parts),
        encoding="utf-8",
    )


def write_env(temp: Path, *, telegram: bool) -> Path:
    env_file = temp / ".env.test"
    _ = env_file.write_text(
        "\n".join(
            (
                "APP_ENV=test",
                "TIMEZONE=Asia/Seoul",
                "OUTPUT_DIR=outputs",
                "LOG_LEVEL=INFO",
                "LLM_MAX_RETRIES=0",
                "LLM_TIMEOUT_SECONDS=5",
                "LLM_DAILY_BUDGET_LIMIT=0",
                "TELEGRAM_BOT_TOKEN=test-token" if telegram else "TELEGRAM_BOT_TOKEN=",
                "TELEGRAM_CHAT_ID=test-chat" if telegram else "TELEGRAM_CHAT_ID=",
            )
        ),
        encoding="utf-8",
    )
    return env_file


def later_authorized_registry_paths(
    registry: OwnershipRegistry,
) -> tuple[str, ...]:
    return tuple(
        sorted(
            entry.path
            for entry in registry.entries
            if entry.task_owner in _LATER_OWNER_TASKS
        )
    )


def audit_ownership(
    root: Path,
    dirty_paths: tuple[str, ...] | None = None,
    registry_path: Path | None = None,
) -> OwnershipAudit:
    registry_file = registry_path or root / ".omo/start-work/ownership-registry.json"
    try:
        registry = OwnershipRegistry.model_validate_json(registry_file.read_bytes())
        baseline = Task6OwnershipBaseline.model_validate_json(
            (root / ".omo/start-work/task6-baseline.json").read_bytes()
        )
    except (OSError, ValidationError) as exc:
        raise OwnershipRegistryError("ownership_registry_invalid") from exc
    if dirty_paths is None:
        result = subprocess.run(
            ["git", "status", "--porcelain=v1", "-z", "--untracked-files=all"],
            cwd=root,
            capture_output=True,
            check=True,
        )
        dirty_paths = tuple(
            sorted(
                item.decode()[3:]
                for item in result.stdout.split(b"\0")
                if item and not item.decode()[3:].startswith(".omo/")
            )
        )
    by_path = {entry.path: entry for entry in registry.entries}
    dirty = frozenset(dirty_paths)
    allowed = frozenset(baseline.task6_owned_paths) | _TASK6_OWNERSHIP_REPAIR_PATHS
    task6 = frozenset(path for path, entry in by_path.items() if entry.task_owner == 6)
    sha_mismatches = sum(
        not (root / path).is_file()
        or hashlib.sha256((root / path).read_bytes()).hexdigest() != entry.sha256
        for path, entry in by_path.items()
    )
    protected_mismatches = sum(
        not (root / entry.path).is_file()
        or hashlib.sha256((root / entry.path).read_bytes()).hexdigest() != entry.sha256
        for entry in baseline.protected_paths
    )
    return OwnershipAudit(
        len((dirty & allowed) ^ task6),
        len(later_authorized_registry_paths(registry)),
        len(dirty ^ frozenset(by_path)),
        0,
        sha_mismatches,
        protected_mismatches,
        tuple(sorted(task6)),
    )


def require_ownership(audit: OwnershipAudit) -> None:
    failures = (
        audit.task6_undeclared_paths
        + audit.global_undeclared_paths
        + audit.ownership_conflicts
        + audit.sha_mismatches
        + audit.protected_hash_mismatches
    )
    if failures:
        raise OwnershipRegistryError("ownership_gate_failed")


def cloud_runtime(root: Path, env_file: Path) -> RuntimeConfig:
    runtime = RuntimeConfig.load(root, env_file=env_file)
    return RuntimeConfig(
        app_env="cloud",
        timezone=runtime.timezone,
        output_dir=runtime.output_dir,
        log_level=runtime.log_level,
        llm_max_retries=runtime.llm_max_retries,
        llm_timeout_seconds=runtime.llm_timeout_seconds,
        llm_daily_budget_limit=runtime.llm_daily_budget_limit,
        env={**runtime.env, "TELEGRAM_IDEMPOTENCY_STORE": "file"},
    )
