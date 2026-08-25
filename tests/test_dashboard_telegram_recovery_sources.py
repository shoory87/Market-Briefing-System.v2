from __future__ import annotations

import unittest

from market_briefing.dashboard_telegram_recovery_config import (
    parse_recovery_runtime_config,
)
from market_briefing.dashboard_telegram_recovery_factory import (
    build_dashboard_telegram_recovery_context,
)
from market_briefing.dashboard_telegram_recovery_preview_factory import (
    RequestTimeRecoveryPreviewAuthority,
)
from market_briefing.dashboard_telegram_recovery_runtime import (
    EnvironmentRecoveryTargetResolver,
)
from market_briefing.telegram_recovery_identities import PayloadDigest
from market_briefing.telegram_recovery_preview import TelegramRecoveryPreviewService
from market_briefing.telegram_recovery_target_capture import (
    RecoveryTargetCaptureError,
    capture_recovery_target,
    captured_target_fingerprint,
)
from tests.dashboard_telegram_recovery_factory_support import (
    OutageResolver,
    complete_recovery_environment,
)
from tests.telegram_recovery_coordinator_support import CoordinatorRig


class DashboardTelegramRecoverySourceTests(unittest.TestCase):
    def test_non_cloud_or_non_exact_enabled_configuration_is_unavailable(self) -> None:
        cases = (
            ("local", "true"),
            ("test", "true"),
            ("development", "true"),
            ("cloud", "false"),
            ("cloud", "TRUE"),
            ("cloud", " true"),
        )
        for app_env, enabled in cases:
            with self.subTest(app_env=app_env, enabled=enabled):
                environment = complete_recovery_environment()
                environment["APP_ENV"] = app_env
                environment["TELEGRAM_PARTIAL_RECOVERY_ENABLED"] = enabled

                context = build_dashboard_telegram_recovery_context(environment)

                self.assertFalse(context.enabled)
                self.assertIsNone(context.status_reader)
                self.assertIsNone(context.coordinator)

    def test_malformed_or_incomplete_configuration_is_unavailable(self) -> None:
        cases = (
            ("TELEGRAM_PARTIAL_RECOVERY_GCS_BUCKET", ""),
            ("TELEGRAM_PARTIAL_RECOVERY_GCS_PREFIX", ""),
            ("TELEGRAM_PARTIAL_RECOVERY_BOT_TOKEN_SOURCE", ""),
            ("TELEGRAM_PARTIAL_RECOVERY_CHAT_ID_SOURCE", ""),
            ("TELEGRAM_PARTIAL_RECOVERY_TIMEOUT_SOURCE", ""),
            ("TELEGRAM_PARTIAL_RECOVERY_GCS_PREFIX", "/absolute"),
            ("TELEGRAM_PARTIAL_RECOVERY_GCS_PREFIX", "../escape"),
            ("TELEGRAM_PARTIAL_RECOVERY_GCS_PREFIX", "same//prefix"),
            ("TELEGRAM_PARTIAL_RECOVERY_BOT_TOKEN_SOURCE", "same"),
            ("TELEGRAM_PARTIAL_RECOVERY_CHAT_ID_SOURCE", "same"),
            ("TELEGRAM_PARTIAL_RECOVERY_TIMEOUT_SOURCE", "same"),
            ("TELEGRAM_PARTIAL_RECOVERY_BOT_TOKEN_SOURCE", "bad source"),
        )
        for key, value in cases:
            with self.subTest(key=key, value=value):
                environment = complete_recovery_environment()
                environment[key] = value

                context = build_dashboard_telegram_recovery_context(environment)

                self.assertFalse(context.enabled)
                self.assertIsNone(context.status_reader)
                self.assertIsNone(context.coordinator)

    def test_thread_source_is_optional_and_does_not_collide(self) -> None:
        environment = complete_recovery_environment()
        _ = environment.pop("TELEGRAM_PARTIAL_RECOVERY_THREAD_ID_SOURCE")

        config = parse_recovery_runtime_config(environment)

        self.assertIsNotNone(config)
        assert config is not None
        self.assertIsNone(config.thread_id_source)

    def test_blank_request_time_target_values_fail_closed(self) -> None:
        for key in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
            with self.subTest(key=key):
                environment = complete_recovery_environment()
                environment[key] = " "
                config = parse_recovery_runtime_config(environment)
                assert config is not None
                resolver = EnvironmentRecoveryTargetResolver(environment, config)

                with self.assertRaises(RecoveryTargetCaptureError):
                    _ = capture_recovery_target(resolver)

    def test_zero_request_time_timeout_is_unavailable(self) -> None:
        environment = complete_recovery_environment()
        environment["TELEGRAM_TIMEOUT_SECONDS"] = "0"

        config = parse_recovery_runtime_config(environment)

        self.assertIsNone(config)

    def test_changed_request_time_target_changes_authority_fingerprint(self) -> None:
        environment = complete_recovery_environment()
        config = parse_recovery_runtime_config(environment)
        assert config is not None
        resolver = EnvironmentRecoveryTargetResolver(environment, config)
        payload_digests = (PayloadDigest("a" * 64),)
        first = captured_target_fingerprint(
            capture_recovery_target(resolver),
            payload_digests,
        )
        environment["TELEGRAM_CHAT_ID"] = "-1009999999999"

        second = captured_target_fingerprint(
            capture_recovery_target(resolver),
            payload_digests,
        )

        self.assertNotEqual(first, second)

    def test_request_time_source_outage_is_redacted_and_fail_closed(self) -> None:
        rig = CoordinatorRig()
        resolver = OutageResolver()
        authority = RequestTimeRecoveryPreviewAuthority(
            rig.store,
            resolver,
            TelegramRecoveryPreviewService(
                rig.store,
                rig.artifacts,
                rig.confirmations,
            ),
        )

        preview = authority.request_preview(
            rig.case_id,
            "actor-1",
            rig.clock(),
        )

        self.assertIsNone(preview)
        self.assertEqual(resolver.calls, 1)
        self.assertNotIn("raw-secret-marker", repr(preview))


if __name__ == "__main__":
    _ = unittest.main()
