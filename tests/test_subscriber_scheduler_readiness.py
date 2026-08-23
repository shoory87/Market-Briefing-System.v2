from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import unittest

from market_briefing.subscriber_scheduler_readiness import (
    SchedulerReadinessPlan,
    build_readiness_artifact,
)


NOW = datetime(2026, 8, 3, 9, tzinfo=timezone.utc)
PILOT_EXPIRY = datetime(2026, 8, 10, 18, tzinfo=timezone(timedelta(hours=9)))


def _plan() -> SchedulerReadinessPlan:
    return SchedulerReadinessPlan(
        project_id="marketsignalnote-v2",
        region="asia-northeast3",
        job_name="scheduler-subscriber-freshness",
        schedule="5 8 * * 1-5",
        time_zone="Asia/Seoul",
        deadline_seconds=180,
        retry_max_attempts=3,
        target_route="/core/ops/publication-freshness/scheduled",
        schedule_key="both",
        oidc_audience_ref="subscriber-core-audience",
        scheduler_identity_ref="existing-scheduler-identity",
        gcs_idempotency_prefix="subscriber_freshness_idempotency",
        reuse_admin_alert_topic=False,
        pubsub_publish_enabled=False,
        external_delivery="disabled",
        api_call_performed=False,
        pilot_subject="슈리",
        pilot_owner="슈리",
        rollback_owner="슈리",
        pilot_expires_at=PILOT_EXPIRY,
        allowed_channels=("webpage", "pdf", "telegram"),
    )


def _observed() -> dict[str, int | bool | str]:
    return {
        "scheduler_job_count": 9,
        "enabled_scheduler_job_count": 9,
        "subscriber_core_target_count": 0,
        "pubsub_topic_count": 1,
        "pubsub_subscription_count": 1,
        "subscriber_freshness_topic_present": False,
        "scheduler_invoker_present": False,
        "monitoring_policy_count": 5,
        "enabled_monitoring_policy_count": 5,
        "notification_channel_listing": "validation_gap",
        "sensitive_token": "token-value-must-not-persist",
    }


class SubscriberSchedulerReadinessTests(unittest.TestCase):
    def test_approved_plan_evaluates_pass_and_builds_redacted_artifact(self) -> None:
        plan = _plan()

        validation = plan.evaluate(NOW)
        artifact = build_readiness_artifact(plan, validation, _observed())
        encoded = json.dumps(artifact.model_dump(mode="json"), ensure_ascii=False)

        self.assertEqual(validation.status, "PASS")
        self.assertEqual(validation.failure_categories, ())
        self.assertEqual(artifact.goal_status, "PASS")
        self.assertEqual(artifact.observed.scheduler_job_count, 9)
        self.assertEqual(artifact.plan.schedule, "5 8 * * 1-5")
        self.assertEqual(artifact.plan.deadline_seconds, 180)
        self.assertTrue(artifact.plan.oidc_audience_ref_redacted)
        self.assertFalse(artifact.plan.admin_alert_topic_reused)
        self.assertFalse(artifact.verification.mutation_performed)
        self.assertEqual(artifact.verification.pubsub_publish_count, 0)
        self.assertEqual(artifact.verification.telegram_api_calls, 0)
        self.assertIn("Cloud Scheduler job creation", artifact.next_approval_gate)
        self.assertNotIn("token-value-must-not-persist", encoded)

    def test_project_region_route_and_schedule_boundaries_block(self) -> None:
        cases = (
            ("project_mismatch", {"project_id": "other-project"}),
            ("region_mismatch", {"region": "us-central1"}),
            ("target_route_invalid", {"target_route": "/public"}),
            ("schedule_key_invalid", {"schedule_key": "weekly"}),
            ("time_zone_invalid", {"time_zone": "UTC"}),
        )

        for category, update in cases:
            with self.subTest(category=category):
                validation = _plan().model_copy(update=update).evaluate(NOW)

                self.assertEqual(validation.status, "BLOCK")
                self.assertIn(category, validation.failure_categories)

    def test_deadline_and_retry_bounds_block(self) -> None:
        cases = (
            ("deadline_out_of_bounds", {"deadline_seconds": 181}),
            ("deadline_out_of_bounds", {"deadline_seconds": 0}),
            ("retry_limit_out_of_bounds", {"retry_max_attempts": 6}),
            ("retry_limit_out_of_bounds", {"retry_max_attempts": -1}),
        )

        for category, update in cases:
            with self.subTest(category=category, update=update):
                validation = _plan().model_copy(update=update).evaluate(NOW)

                self.assertEqual(validation.status, "BLOCK")
                self.assertIn(category, validation.failure_categories)

    def test_delivery_and_namespace_boundaries_block(self) -> None:
        cases = (
            ("gcs_prefix_invalid", {"gcs_idempotency_prefix": "telegram_idempotency/admin_alert"}),
            ("admin_alert_topic_reuse", {"reuse_admin_alert_topic": True}),
            ("pubsub_publish_enabled", {"pubsub_publish_enabled": True}),
            ("external_delivery_enabled", {"external_delivery": "telegram"}),
            ("api_call_enabled", {"api_call_performed": True}),
            ("oidc_audience_missing", {"oidc_audience_ref": ""}),
            ("scheduler_identity_missing", {"scheduler_identity_ref": ""}),
            ("raw_identity_ref", {"scheduler_identity_ref": "scheduler@example.com"}),
        )

        for category, update in cases:
            with self.subTest(category=category):
                validation = _plan().model_copy(update=update).evaluate(NOW)

                self.assertEqual(validation.status, "BLOCK")
                self.assertIn(category, validation.failure_categories)

    def test_expiry_owner_and_channel_boundaries_block(self) -> None:
        cases = (
            ("pilot_expiry_missing", {"pilot_expires_at": None}),
            ("pilot_expiry_timezone_missing", {"pilot_expires_at": datetime(2026, 8, 10, 18)}),
            ("pilot_expired", {"pilot_expires_at": NOW - timedelta(seconds=1)}),
            ("pilot_subject_missing", {"pilot_subject": ""}),
            ("pilot_owner_missing", {"pilot_owner": ""}),
            ("rollback_owner_missing", {"rollback_owner": None}),
            ("allowed_channels_invalid", {"allowed_channels": ()}),
            ("allowed_channels_invalid", {"allowed_channels": ("unknown",)}),
        )

        for category, update in cases:
            with self.subTest(category=category):
                validation = _plan().model_copy(update=update).evaluate(NOW)

                self.assertEqual(validation.status, "BLOCK")
                self.assertIn(category, validation.failure_categories)

    def test_multiple_failures_have_stable_categories_without_raw_values(self) -> None:
        plan = _plan().model_copy(
            update={
                "project_id": "secret-project-id",
                "gcs_idempotency_prefix": "telegram_idempotency/admin_alert",
                "pubsub_publish_enabled": True,
                "pilot_owner": "private-owner",
            }
        )

        validation = plan.evaluate(NOW)
        artifact = build_readiness_artifact(plan, validation, _observed())
        encoded = json.dumps(artifact.model_dump(mode="json"), ensure_ascii=False)

        self.assertEqual(validation.status, "BLOCK")
        self.assertEqual(
            validation.failure_categories[:3],
            ("project_mismatch", "gcs_prefix_invalid", "pubsub_publish_enabled"),
        )
        self.assertNotIn("secret-project-id", encoded)
        self.assertNotIn("private-owner", encoded)


if __name__ == "__main__":
    unittest.main()
