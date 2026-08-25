from __future__ import annotations

import unittest
from collections.abc import Mapping
from typing import final

from pydantic import JsonValue

from market_briefing.dashboard_telegram_recovery_config import RecoveryRuntimeConfig
from market_briefing.dashboard_telegram_recovery_factory import (
    build_dashboard_telegram_recovery_context,
)
from market_briefing.dashboard_telegram_recovery_services import (
    DashboardTelegramRecoveryRouteContext,
)

_COMPLETE_ENV = {
    "APP_ENV": "cloud",
    "DASHBOARD_IAP_AUDIENCE": "/projects/123/global/backendServices/456",
    "GCP_PROJECT_ID": "marketsignalnote-v2",
    "TELEGRAM_PARTIAL_RECOVERY_ENABLED": "true",
    "TELEGRAM_PARTIAL_RECOVERY_GCS_BUCKET": "briefing-artifacts",
    "TELEGRAM_PARTIAL_RECOVERY_GCS_PREFIX": "telegram_recovery/",
    "TELEGRAM_PARTIAL_RECOVERY_BOT_TOKEN_SOURCE": "TELEGRAM_BOT_TOKEN",
    "TELEGRAM_PARTIAL_RECOVERY_CHAT_ID_SOURCE": "TELEGRAM_CHAT_ID",
    "TELEGRAM_PARTIAL_RECOVERY_THREAD_ID_SOURCE": "TELEGRAM_MESSAGE_THREAD_ID",
    "TELEGRAM_PARTIAL_RECOVERY_TIMEOUT_SOURCE": "TELEGRAM_TIMEOUT_SECONDS",
    "TELEGRAM_BOT_TOKEN": "request-time-bot-value",
    "TELEGRAM_CHAT_ID": "-1001234567890",
    "TELEGRAM_MESSAGE_THREAD_ID": "77",
    "TELEGRAM_TIMEOUT_SECONDS": "7",
}
_APP_ENV_REJECTIONS = (
    "CLOUD",
    "Cloud",
    " cloud ",
    "cloud\n",
    "cloud\x00",
    "clou\x1fd",
    "clöud",
    "ｃｌｏｕｄ",
)
_ENABLED_REJECTIONS = (
    "TRUE",
    "True",
    " true ",
    "true\t",
    "true\x00",
    "tru\x1fe",
    "trué",
    "ｔｒｕｅ",
)
_TIMEOUT_REJECTIONS: tuple[JsonValue, ...] = (
    True,
    False,
    1,
    30,
    {},
    [],
    "",
    " ",
    "+1",
    "-1",
    ".1",
    "1.0",
    "1e1",
    "１",
    "١",
    "01",
    "00",
    "0",
    "31",
    "1\r\n",
    "1\x00",
    "1\x1f",
    " 1",
    "1 ",
    "9" * 5000,
)
_AUDIENCE_REJECTIONS: tuple[JsonValue, ...] = (
    True,
    123,
    {},
    "",
    "server-audience",
    "/projects/123/global/backendServices",
    "/projects/123/backendServices/456",
    "/projects/123/global/backendservices/456",
    "/PROJECTS/123/global/backendServices/456",
    "/projects/+123/global/backendServices/456",
    "/projects/-123/global/backendServices/456",
    "/projects/123/global/backendServices/+456",
    "/projects/123/global/backendServices/-456",
    "/projects/0123/global/backendServices/456",
    "/projects/123/global/backendServices/0456",
    "/projects/0/global/backendServices/456",
    "/projects/123/global/backendServices/0",
    "/projects/１２３/global/backendServices/456",
    "/projects/123/global/backendServices/٤٥٦",
    " /projects/123/global/backendServices/456",
    "/projects/123/global/backendServices/456 ",
    "/projects/123/global/backendServices/456\r\n",
    "/projects/123/global/backendServices/456\x00",
    "/projects/123/global/backendServices/456\x1f",
    "/projects/123/global/backendServices/456/",
    "/projects/123/global/backendServices/456?x=1",
    "/projects/123/global/backendServices/456#fragment",
    "/projects/" + "9" * 5000 + "/global/backendServices/456",
)


class DashboardTelegramRecoveryExactGateTests(unittest.TestCase):
    def test_only_byte_exact_gate_values_construct_authority(self) -> None:
        # Given
        probe = _ConstructionProbe()

        # When
        context = build_dashboard_telegram_recovery_context(_COMPLETE_ENV, probe)

        # Then
        self.assertTrue(context.enabled)
        self.assertEqual(probe.builds, 1)

    def test_every_nonexact_app_environment_disables_before_construction(self) -> None:
        for value in _APP_ENV_REJECTIONS:
            with self.subTest(value=value.encode("unicode_escape")):
                # Given
                environment = dict(_COMPLETE_ENV)
                environment["APP_ENV"] = value
                probe = _ConstructionProbe()

                # When
                context = build_dashboard_telegram_recovery_context(
                    environment,
                    probe,
                )

                # Then
                self.assertFalse(context.enabled)
                self.assertEqual(probe.builds, 0)

    def test_every_nonexact_feature_flag_disables_before_construction(self) -> None:
        for value in _ENABLED_REJECTIONS:
            with self.subTest(value=value.encode("unicode_escape")):
                # Given
                environment = dict(_COMPLETE_ENV)
                environment["TELEGRAM_PARTIAL_RECOVERY_ENABLED"] = value
                probe = _ConstructionProbe()

                # When
                context = build_dashboard_telegram_recovery_context(
                    environment,
                    probe,
                )

                # Then
                self.assertFalse(context.enabled)
                self.assertEqual(probe.builds, 0)

    def test_canonical_bounded_timeouts_construct_authority(self) -> None:
        for value in ("1", "7", "30"):
            with self.subTest(value=value):
                environment = _environment_with("TELEGRAM_TIMEOUT_SECONDS", value)
                probe = _ConstructionProbe()

                context = build_dashboard_telegram_recovery_context(
                    environment,
                    probe,
                )

                self.assertTrue(context.enabled)
                self.assertEqual(probe.builds, 1)

    def test_timeout_rejections_never_raise_or_construct_authority(self) -> None:
        for index, value in enumerate(_TIMEOUT_REJECTIONS):
            with self.subTest(index=index, value_type=type(value).__name__):
                environment = _environment_with("TELEGRAM_TIMEOUT_SECONDS", value)
                probe = _ConstructionProbe()

                context = build_dashboard_telegram_recovery_context(
                    environment,
                    probe,
                )

                self.assertFalse(context.enabled)
                self.assertEqual(probe.builds, 0)

    def test_iap_audience_rejections_never_raise_or_construct_authority(
        self,
    ) -> None:
        for index, value in enumerate(_AUDIENCE_REJECTIONS):
            with self.subTest(index=index, value_type=type(value).__name__):
                environment = _environment_with("DASHBOARD_IAP_AUDIENCE", value)
                probe = _ConstructionProbe()

                context = build_dashboard_telegram_recovery_context(
                    environment,
                    probe,
                )

                self.assertFalse(context.enabled)
                self.assertEqual(probe.builds, 0)


def _environment_with(key: str, value: JsonValue) -> dict[str, JsonValue]:
    environment: dict[str, JsonValue] = dict(_COMPLETE_ENV)
    environment[key] = value
    return environment


@final
class _ConstructionProbe:
    def __init__(self) -> None:
        self.builds: int = 0

    def build(
        self,
        config: RecoveryRuntimeConfig,
        environment: Mapping[str, str],
    ) -> DashboardTelegramRecoveryRouteContext:
        del config, environment
        self.builds += 1
        return DashboardTelegramRecoveryRouteContext(enabled=True)


if __name__ == "__main__":
    _ = unittest.main()
