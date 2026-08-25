from __future__ import annotations

import hashlib
import json
import sys
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    sys.path.insert(0, str(ROOT))
    from market_briefing.config import RuntimeConfig
    from market_briefing.durable_idempotency import FileIdempotencyStore
    from market_briefing.durable_output_models import DurableOutputResult
    from market_briefing.json_types import JsonObject
    from market_briefing.jsonio import write_json_file
    from market_briefing.scheduled_persistence import persist_outputs_and_emit
    from market_briefing.telegram_recovery_origin_evidence import (
        OriginExecution,
        PostPersistenceOriginCapture,
    )
    from market_briefing.telegram_recovery_reducer import replay_recovery
    from market_briefing.telegram_sender import (
        TelegramApiResult,
        send_telegram_from_run_dir,
    )
    from tests.durable_idempotency_receipt_cases import task6_static_counts
    from tests.telegram_recovery_origin_support import START, pin_writer, recovery_store
    from tests.telegram_sender_test_support import (
        audit_ownership,
        cloud_runtime,
        require_ownership,
        write_env,
        write_run_dir,
    )
    from tests.test_telegram_recovery_origin_evidence import consistency_driver_lines

    external_calls = 0
    with TemporaryDirectory() as temp_dir:
        root = Path(temp_dir)
        run_dir = root / "run"
        durable_dir = root / "durable"
        write_run_dir(run_dir, parts=["part one", "part two", "part three"])
        base_runtime = cloud_runtime(ROOT, write_env(root, telegram=True))
        runtime = RuntimeConfig(
            app_env=base_runtime.app_env,
            timezone=base_runtime.timezone,
            output_dir=base_runtime.output_dir,
            log_level=base_runtime.log_level,
            llm_max_retries=base_runtime.llm_max_retries,
            llm_timeout_seconds=base_runtime.llm_timeout_seconds,
            llm_daily_budget_limit=base_runtime.llm_daily_budget_limit,
            env={
                **base_runtime.env,
                "DURABLE_OUTPUT_STORE": "file",
                "DURABLE_OUTPUT_FILE_DIR": str(durable_dir),
                "DURABLE_OUTPUT_RUN_ID": "execution-1",
            },
        )
        idempotency = FileIdempotencyStore(root / "idempotency")
        calls: list[JsonObject] = []

        def fake_send(
            bot_token: str,
            chat_id: str,
            payload: JsonObject,
            timeout_seconds: int,
        ) -> TelegramApiResult:
            del bot_token, chat_id, timeout_seconds
            calls.append(payload)
            if len(calls) == 2:
                return TelegramApiResult(
                    status="failed",
                    error_category="telegram_rate_limited",
                    retry_after_seconds=60,
                )
            return TelegramApiResult(status="sent", message_id="101")

        sent = send_telegram_from_run_dir(
            run_dir=run_dir,
            runtime=runtime,
            mode="live",
            confirm_live_send=True,
            send_message=fake_send,
            idempotency_store=idempotency,
            now_utc=lambda: START,
        )
        write_json_file(
            run_dir / "scheduled_job_run_manifest.json",
            {
                "briefing_type": "afternoon_briefing",
                "date_kst": "2026-08-23",
                "as_of_kst": "2026-08-23 12:20",
                "status": "partial_sent",
                "steps": [],
                "errors": [],
            },
        )
        recovery = recovery_store()
        capture = PostPersistenceOriginCapture(
            telegram=sent,
            recovery_store=recovery,
            pin_documents=pin_writer(),
            execution=OriginExecution("execution-1", "market-briefing-job", run_dir),
            now_utc=lambda: START + timedelta(minutes=2),
        )
        final_results: list[DurableOutputResult] = []

        def final_hook(result: DurableOutputResult) -> None:
            final_results.append(result)
            capture(result)

        scheduled_manifest: JsonObject = {
            "briefing_type": "afternoon_briefing",
            "date_kst": "2026-08-23",
            "as_of_kst": "2026-08-23 12:20",
            "status": "partial_sent",
            "steps": [],
            "errors": [],
        }
        with patch(
            "market_briefing.scheduled_persistence.emit_scheduled_operational_event"
        ):
            persist_outputs_and_emit(
                run_dir=run_dir,
                runtime=runtime,
                manifest=scheduled_manifest,
                post_persistence=final_hook,
            )
        context = sent.origin_context
        if context is None:
            raise AssertionError("origin context missing")
        catalog = recovery.read_catalog().catalog.cases
        if len(catalog) != 1:
            raise AssertionError("origin case missing")
        view = replay_recovery(recovery.read_case(catalog[0].case_id).envelope)
        final = final_results[0]
        generation = next(
            item.generation
            for item in final.pinned_objects
            if item.relative_path == "durable_output_manifest.json"
        )
        summary = f"CALLS={len(calls)} PART3={context.outcomes[2].certainty.value} AUTH=PART{view.parts[1].part.part_index}"
        print(summary)
        print(f"FINAL_GENERATION={generation}")

    _print_failure_matrix()
    for line in consistency_driver_lines():
        print(line)
    audit = audit_ownership(ROOT)
    any_matches, oversize_matches, suppression_matches = task6_static_counts(
        ROOT, audit.task6_paths
    )
    print(f"ANY_MATCHES={any_matches}")
    print(f"OVERSIZE_MATCHES={oversize_matches}")
    print(f"SUPPRESSION_MATCHES={suppression_matches}")
    print(f"PROTECTED_HASH_MISMATCHES={audit.protected_hash_mismatches}")
    print(f"TASK6_UNDECLARED_PATHS={audit.task6_undeclared_paths}")
    print(f"LATER_AUTHORIZED_PATHS={audit.later_authorized_paths}")
    print(f"GLOBAL_UNDECLARED_PATHS={audit.global_undeclared_paths}")
    print(f"OWNERSHIP_CONFLICTS={audit.ownership_conflicts}")
    print(f"OWNERSHIP_SHA_MISMATCHES={audit.sha_mismatches}")
    print(f"EXTERNAL_CALLS={external_calls}")
    require_ownership(audit)


def _print_failure_matrix() -> None:
    from market_briefing.durable_idempotency import (
        VersionedIdempotencyRecord,
        record_digest,
        serialize_record,
    )
    from market_briefing.telegram_recovery_origin_evidence import (
        capture_post_persistence_origin,
    )
    from market_briefing.telegram_recovery_reducer import replay_recovery
    from market_briefing.telegram_recovery_store import RecoveryStoreOperation
    from market_briefing.telegram_sender_models import OriginalPartCertainty
    from tests.telegram_recovery_origin_support import (
        START,
        origin_input,
        pin_writer,
        recovery_store,
    )

    base = origin_input()
    observed = base.idempotency
    field_record = {**observed.record, "dispatch_status": "sent"}
    field_payload = serialize_record(field_record)
    reserialized = json.dumps(observed.record, indent=2).encode() + b"\n"
    cases = {
        "timeout": replace(
            base,
            original=replace(
                base.original,
                outcomes=(
                    base.original.outcomes[0],
                    replace(
                        base.original.outcomes[1],
                        certainty=OriginalPartCertainty.UNKNOWN,
                        retry_after_seconds=None,
                    ),
                    base.original.outcomes[2],
                ),
            ),
        ),
        "final-upload": replace(
            base, durable=replace(base.durable, evidence_verified=False)
        ),
        "missing-generation": replace(
            base, idempotency=replace(observed, generation="")
        ),
        "generation-rewrite": replace(
            base, idempotency=replace(observed, generation="rewritten")
        ),
        "valid-sha-field-rewrite": replace(
            base,
            idempotency=VersionedIdempotencyRecord(
                observed.object_name,
                observed.generation,
                hashlib.sha256(field_payload).hexdigest(),
                record_digest(field_record),
                field_record,
                field_payload,
            ),
        ),
        "reserialization": replace(
            base,
            idempotency=replace(
                observed,
                generation="reserialized",
                payload=reserialized,
                byte_sha256=hashlib.sha256(reserialized).hexdigest(),
            ),
        ),
    }
    for label, candidate in cases.items():
        store = recovery_store()
        _ = capture_post_persistence_origin(candidate, store, pin_writer())
        authority = "NONE" if store.resource_counts().catalog_cases == 0 else "PRESENT"
        print(f"{label} AUTHORITY={authority}")
    outage = recovery_store()
    outage.inject_outage(RecoveryStoreOperation.CREATE_CASE)
    _ = capture_post_persistence_origin(base, outage, pin_writer())
    outage_authority = (
        "NONE" if outage.resource_counts().catalog_cases == 0 else "PRESENT"
    )
    print(f"store-outage AUTHORITY={outage_authority}")
    equality = recovery_store()
    envelope = capture_post_persistence_origin(
        origin_input(now_utc=START + timedelta(minutes=30)), equality, pin_writer()
    )
    state = "NONE" if envelope is None else replay_recovery(envelope).state.value
    print(f"DEADLINE_EQUALITY={state}")


if __name__ == "__main__":
    main()
