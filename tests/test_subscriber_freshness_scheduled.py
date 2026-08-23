from __future__ import annotations

from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pydantic import ValidationError

from market_briefing.durable_idempotency import (
    DurableIdempotencyError,
    DurableIdempotencyStore,
    FileIdempotencyStore,
    IdempotencyClaim,
)
from market_briefing.subscriber_freshness import FreshnessCheck, SubscriberFreshnessReport
from market_briefing.subscriber_freshness_scheduled import (
    SubscriberFreshnessScheduleRequest,
    SubscriberFreshnessScheduledRunner,
)

IdempotencyPayload = dict[str, str | bool | None]


class _MonitorProbe:
    def __init__(self, report: SubscriberFreshnessReport) -> None:
        self.report = report
        self.calls = 0

    def __call__(self) -> SubscriberFreshnessReport:
        self.calls += 1
        return self.report


class _ClaimFailureStore(DurableIdempotencyStore):
    def claim(self, key: str, record: IdempotencyPayload) -> IdempotencyClaim:
        raise DurableIdempotencyError("backend detail must not escape")

    def update(self, key: str, record: IdempotencyPayload) -> None:
        raise AssertionError("update must not run after a claim failure")


class _UpdateFailureStore(DurableIdempotencyStore):
    def __init__(self) -> None:
        self.claimed_record: IdempotencyPayload | None = None

    def claim(self, key: str, record: IdempotencyPayload) -> IdempotencyClaim:
        self.claimed_record = record
        return IdempotencyClaim(claimed=True)

    def update(self, key: str, record: IdempotencyPayload) -> None:
        raise OSError("update backend detail must not escape")


class _ExistingRecordStore(DurableIdempotencyStore):
    def __init__(self, record: IdempotencyPayload) -> None:
        self.record = record

    def claim(self, key: str, record: IdempotencyPayload) -> IdempotencyClaim:
        return IdempotencyClaim(
            claimed=False,
            existing_record=self.record,
            error_category="duplicate_send",
        )

    def update(self, key: str, record: IdempotencyPayload) -> None:
        raise AssertionError("update must not run for a duplicate")


class _MonitorFailure:
    def __init__(self, error: BaseException) -> None:
        self.error = error
        self.calls = 0

    def __call__(self) -> SubscriberFreshnessReport:
        self.calls += 1
        raise self.error


def _report() -> SubscriberFreshnessReport:
    evaluated = date(2026, 8, 3)
    return SubscriberFreshnessReport(
        evaluated_date=evaluated,
        status="attention_required",
        checks=(
            FreshnessCheck(
                briefing_type="weekly",
                status="fresh",
                evaluated_date=evaluated,
                max_age_days=14,
                latest_issue_date=evaluated,
                age_days=0,
                release_count=1,
            ),
            FreshnessCheck(
                briefing_type="monthly",
                status="missing",
                evaluated_date=evaluated,
                max_age_days=45,
            ),
        ),
        event_digest="a" * 64,
    )


class SubscriberFreshnessScheduledRunnerTests(unittest.TestCase):
    def test_first_run_is_completed_and_persists_redacted_evidence(self) -> None:
        with TemporaryDirectory() as temp_dir:
            probe = _MonitorProbe(_report())
            runner = SubscriberFreshnessScheduledRunner(
                monitor=probe,
                idempotency_store=FileIdempotencyStore(Path(temp_dir)),
            )

            result = runner.run(
                SubscriberFreshnessScheduleRequest(
                    schedule_key="both",
                    idempotency_key="scheduler-delivery-2026-08-03",
                )
            )

            self.assertEqual(result.status, "completed")
            self.assertEqual(result.schedule_key, "both")
            self.assertEqual(result.freshness_status, "attention_required")
            self.assertEqual(result.report_digest, "a" * 64)
            self.assertEqual(result.external_delivery, "disabled")
            self.assertFalse(result.api_call_performed)
            self.assertRegex(result.execution_key_digest, r"^[0-9a-f]{64}$")
            self.assertEqual(probe.calls, 1)
            record_text = next(Path(temp_dir).glob("*.json")).read_text(encoding="utf-8")
            self.assertNotIn("scheduler-delivery-2026-08-03", record_text)
            self.assertNotIn("SubscriberFreshness", record_text)

    def test_duplicate_delivery_returns_prior_result_without_re_evaluation(self) -> None:
        with TemporaryDirectory() as temp_dir:
            probe = _MonitorProbe(_report())
            runner = SubscriberFreshnessScheduledRunner(
                monitor=probe,
                idempotency_store=FileIdempotencyStore(Path(temp_dir)),
            )
            request = SubscriberFreshnessScheduleRequest(
                schedule_key="weekly",
                idempotency_key="scheduler-delivery-duplicate",
            )

            first = runner.run(request)
            duplicate = runner.run(request)

            self.assertEqual(first.status, "completed")
            self.assertEqual(duplicate.status, "duplicate")
            self.assertEqual(duplicate.execution_key_digest, first.execution_key_digest)
            self.assertEqual(duplicate.report_digest, first.report_digest)
            self.assertEqual(probe.calls, 1)

    def test_request_rejects_unknown_schedule_and_unsafe_key(self) -> None:
        with self.assertRaises(ValidationError):
            SubscriberFreshnessScheduleRequest(
                schedule_key="daily",
                idempotency_key="safe-key",
            )
        with self.assertRaises(ValidationError):
            SubscriberFreshnessScheduleRequest(
                schedule_key="both",
                idempotency_key="raw key with spaces",
            )

    def test_claim_failure_is_redacted_and_does_not_evaluate(self) -> None:
        probe = _MonitorProbe(_report())
        runner = SubscriberFreshnessScheduledRunner(
            monitor=probe,
            idempotency_store=_ClaimFailureStore(),
        )

        result = runner.run(
            SubscriberFreshnessScheduleRequest(
                schedule_key="weekly",
                idempotency_key="claim-failure",
            )
        )

        self.assertEqual(result.status, "failed")
        self.assertEqual(result.error_category, "idempotency_store_error")
        self.assertIsNone(result.freshness_status)
        self.assertEqual(probe.calls, 0)
        self.assertNotIn("backend detail", repr(result))

    def test_update_failure_is_redacted_and_keeps_pending_claim(self) -> None:
        probe = _MonitorProbe(_report())
        store = _UpdateFailureStore()
        runner = SubscriberFreshnessScheduledRunner(
            monitor=probe,
            idempotency_store=store,
        )

        result = runner.run(
            SubscriberFreshnessScheduleRequest(
                schedule_key="monthly",
                idempotency_key="update-failure",
            )
        )

        self.assertEqual(result.status, "failed")
        self.assertEqual(result.error_category, "idempotency_store_error")
        self.assertEqual(probe.calls, 1)
        self.assertIsNotNone(store.claimed_record)
        self.assertEqual(store.claimed_record["dispatch_status"], "pending")
        self.assertNotIn("update backend detail", repr(result))

    def test_pending_duplicate_is_returned_without_re_evaluation(self) -> None:
        probe = _MonitorProbe(_report())
        request = SubscriberFreshnessScheduleRequest(
            schedule_key="both",
            idempotency_key="pending-duplicate",
        )
        execution_key_digest = SubscriberFreshnessScheduledRunner._execution_key_digest(request)
        runner = SubscriberFreshnessScheduledRunner(
            monitor=probe,
            idempotency_store=_ExistingRecordStore(
                {
                    "schema_version": "subscriber_freshness_schedule_run.v1",
                    "dispatch_status": "pending",
                    "schedule_key": "both",
                    "execution_key_digest": execution_key_digest,
                    "external_delivery": "disabled",
                    "api_call_performed": False,
                }
            ),
        )

        result = runner.run(request)

        self.assertEqual(result.status, "duplicate")
        self.assertEqual(result.schedule_key, "both")
        self.assertEqual(result.execution_key_digest, execution_key_digest)
        self.assertEqual(probe.calls, 0)

    def test_malformed_duplicate_record_is_generic_failure(self) -> None:
        probe = _MonitorProbe(_report())
        runner = SubscriberFreshnessScheduledRunner(
            monitor=probe,
            idempotency_store=_ExistingRecordStore(
                {
                    "dispatch_status": "completed",
                    "schedule_key": "both",
                    "execution_key_digest": "not-a-digest",
                    "provider_secret": "must-not-reflect",
                }
            ),
        )

        result = runner.run(
            SubscriberFreshnessScheduleRequest(
                schedule_key="both",
                idempotency_key="malformed-duplicate",
            )
        )

        self.assertEqual(result.status, "failed")
        self.assertEqual(result.error_category, "idempotency_store_error")
        self.assertEqual(probe.calls, 0)
        self.assertNotIn("must-not-reflect", repr(result))

    def test_monitor_timeout_is_redacted_and_not_retried(self) -> None:
        monitor = _MonitorFailure(TimeoutError("provider timeout detail"))
        runner = SubscriberFreshnessScheduledRunner(
            monitor=monitor,
            idempotency_store=_UpdateFailureStore(),
        )

        result = runner.run(
            SubscriberFreshnessScheduleRequest(
                schedule_key="weekly",
                idempotency_key="monitor-timeout",
            )
        )

        self.assertEqual(result.status, "failed")
        self.assertEqual(result.error_category, "freshness_monitor_error")
        self.assertEqual(monitor.calls, 1)
        self.assertNotIn("provider timeout detail", repr(result))

    def test_monitor_value_error_is_redacted_and_not_retried(self) -> None:
        monitor = _MonitorFailure(ValueError("provider payload detail"))
        runner = SubscriberFreshnessScheduledRunner(
            monitor=monitor,
            idempotency_store=_UpdateFailureStore(),
        )

        result = runner.run(
            SubscriberFreshnessScheduleRequest(
                schedule_key="monthly",
                idempotency_key="monitor-value-error",
            )
        )

        self.assertEqual(result.status, "failed")
        self.assertEqual(result.error_category, "freshness_monitor_error")
        self.assertEqual(monitor.calls, 1)
        self.assertNotIn("provider payload detail", repr(result))


if __name__ == "__main__":
    unittest.main()
