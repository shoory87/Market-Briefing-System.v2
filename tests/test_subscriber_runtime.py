import os
from datetime import timedelta
import unittest
from unittest.mock import patch

from market_briefing.subscriber_runtime import (
    SubscriberDependencyReadiness,
    SubscriberRuntimeConfig,
    _build_freshness_scheduler,
    _now_kst,
)


class SubscriberRuntimeConfigTests(unittest.TestCase):
    def test_runtime_clock_is_kst(self) -> None:
        self.assertEqual(_now_kst().utcoffset(), timedelta(hours=9))

    def test_secret_manager_sdk_is_available_for_runtime_adapter(self) -> None:
        from google.cloud import secretmanager

        self.assertTrue(hasattr(secretmanager, "SecretManagerServiceClient"))

    def test_cloud_config_requires_explicit_hosts_and_core_endpoint(self) -> None:
        values = {
            "GCP_PROJECT_ID": "marketsignalnote-v2",
            "GCP_REGION": "asia-northeast3",
            "FIRESTORE_DATABASE": "(default)",
            "SUBSCRIBER_ARTIFACT_BUCKET": "marketsignalnote-v2-briefing-artifacts",
            "SUBSCRIBER_ARTIFACT_PREFIX": "publications",
            "SUBSCRIBER_AUDIT_BUCKET": "marketsignalnote-v2-briefing-artifacts",
            "SUBSCRIBER_PUBLIC_HOST": "briefings.example.com",
            "SUBSCRIBER_APP_HOST": "app.briefings.example.com",
            "SUBSCRIBER_CORE_BASE_URL": "https://subscriber-core-abc-uc.a.run.app",
            "SUBSCRIBER_CORE_AUDIENCE": "https://subscriber-core-abc-uc.a.run.app",
            "SUBSCRIBER_WEB_SERVICE_ACCOUNT": "subscriber-web-runtime@marketsignalnote-v2.iam.gserviceaccount.com",
            "SUBSCRIBER_CORE_SERVICE_ACCOUNT": "subscriber-core-runtime@marketsignalnote-v2.iam.gserviceaccount.com",
            "DASHBOARD_SERVICE_ACCOUNT": "market-briefing-dashboard@marketsignalnote-v2.iam.gserviceaccount.com",
            "SUBSCRIBER_INVITE_HMAC_CURRENT_SECRET": "subscriber-invite-hmac-current",
            "SUBSCRIBER_INVITE_HMAC_PREVIOUS_SECRET": "subscriber-invite-hmac-previous",
            "SUBSCRIBER_SESSION_HMAC_CURRENT_SECRET": "subscriber-session-hmac-current",
            "SUBSCRIBER_SESSION_HMAC_PREVIOUS_SECRET": "subscriber-session-hmac-previous",
        }
        with patch.dict(os.environ, values, clear=True):
            config = SubscriberRuntimeConfig.from_environment()
        self.assertEqual(config.project_id, "marketsignalnote-v2")
        self.assertEqual(config.firestore_database, "(default)")
        self.assertTrue(config.core_base_url.startswith("https://"))
        self.assertIsNone(config.scheduler_service_account)
        self.assertIsNone(config.freshness_idempotency_bucket)
        self.assertEqual(config.freshness_idempotency_prefix, "subscriber_freshness_idempotency")

    def test_optional_scheduler_settings_enable_local_runner_wiring(self) -> None:
        values = {
            "GCP_PROJECT_ID": "marketsignalnote-v2",
            "SUBSCRIBER_ARTIFACT_BUCKET": "artifact-bucket",
            "SUBSCRIBER_AUDIT_BUCKET": "audit-bucket",
            "SUBSCRIBER_PUBLIC_HOST": "briefings.example.com",
            "SUBSCRIBER_APP_HOST": "app.briefings.example.com",
            "SUBSCRIBER_CORE_BASE_URL": "https://subscriber-core.example",
            "SUBSCRIBER_CORE_AUDIENCE": "https://subscriber-core.example",
            "SUBSCRIBER_WEB_SERVICE_ACCOUNT": "web@example.iam.gserviceaccount.com",
            "SUBSCRIBER_CORE_SERVICE_ACCOUNT": "core@example.iam.gserviceaccount.com",
            "DASHBOARD_SERVICE_ACCOUNT": "dashboard@example.iam.gserviceaccount.com",
            "SUBSCRIBER_INVITE_HMAC_CURRENT_SECRET": "invite-current",
            "SUBSCRIBER_INVITE_HMAC_PREVIOUS_SECRET": "invite-previous",
            "SUBSCRIBER_SESSION_HMAC_CURRENT_SECRET": "session-current",
            "SUBSCRIBER_SESSION_HMAC_PREVIOUS_SECRET": "session-previous",
            "SUBSCRIBER_SCHEDULER_SERVICE_ACCOUNT": "scheduler@example.iam.gserviceaccount.com",
            "SUBSCRIBER_FRESHNESS_IDEMPOTENCY_BUCKET": "freshness-bucket",
        }
        with patch.dict(os.environ, values, clear=True):
            config = SubscriberRuntimeConfig.from_environment()
            scheduler = _build_freshness_scheduler(config, lambda: None)

        self.assertIsNotNone(scheduler)
        self.assertEqual(config.scheduler_service_account, "scheduler@example.iam.gserviceaccount.com")
        self.assertEqual(config.freshness_idempotency_bucket, "freshness-bucket")

    def test_cloud_config_fails_closed_without_core_endpoint(self) -> None:
        with patch.dict(os.environ, {"GCP_PROJECT_ID": "marketsignalnote-v2"}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "SUBSCRIBER_ARTIFACT_BUCKET"):
                SubscriberRuntimeConfig.from_environment()

    def test_dependency_readiness_deduplicates_safe_failure_categories(self) -> None:
        def fail() -> None:
            raise ValueError("adapter_failure")

        snapshot = SubscriberDependencyReadiness(
            checks=(("firestore", fail), ("firestore", fail), ("publication", tuple))
        )()
        self.assertFalse(snapshot.ready)
        self.assertEqual(snapshot.failed_checks, ("firestore",))

    def test_dependency_readiness_accepts_empty_publication_store(self) -> None:
        snapshot = SubscriberDependencyReadiness(
            checks=(("publication", lambda: ()),)
        )()
        self.assertTrue(snapshot.ready)


if __name__ == "__main__":
    unittest.main()
