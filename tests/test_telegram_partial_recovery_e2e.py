from __future__ import annotations

import socket
import subprocess
import unittest
from collections.abc import Callable
from http.client import HTTPResponse
from io import BytesIO

import anyio
import httpx
from pydantic import ImportString, TypeAdapter

from market_briefing.telegram_recovery_gcs_documents import RecoveryGcsClient
from tests.telegram_partial_recovery_e2e_support import (
    LiveCallBlockedError,
    LiveCallSentinel,
    NoLiveCallSuite,
    OsCallReachedError,
    OsSafeSuite,
    SocketOperationRecorder,
)

_CAPTURED_SOCKET = socket.socket
_SENTINEL = LiveCallSentinel()
_RECORDER = SocketOperationRecorder()
_CAPTURED_CONNECT = socket.socket.connect
_CAPTURED_CONNECT_EX = socket.socket.connect_ex
_CAPTURED_SENDTO = socket.socket.sendto
_CAPTURED_SEND = socket.socket.send
_CAPTURED_SENDALL = socket.socket.sendall
_CAPTURED_POPEN = subprocess.Popen
_CAPTURED_RUN = subprocess.run
_CAPTURED_CALL = subprocess.call
_CAPTURED_CLOUD_CLIENT = TypeAdapter(
    ImportString[Callable[[str], RecoveryGcsClient]]
).validate_python("google.cloud.storage:Client")
_SCENARIO_MODULES = (
    "tests.test_scheduled_persistence",
    "tests.test_telegram_recovery_origin_evidence",
    "tests.test_telegram_recovery_gcs_store",
    "tests.test_telegram_recovery_evidence_reader",
    "tests.test_telegram_recovery_preview",
    "tests.test_telegram_recovery_confirmation",
    "tests.test_telegram_recovery_coordinator",
    "tests.test_telegram_recovery_transport",
    "tests.test_telegram_recovery_reconciliation",
    "tests.test_telegram_recovery_audit_projection",
    "tests.test_dashboard_telegram_recovery_routes",
    "tests.test_dashboard_telegram_recovery_factory",
    "tests.test_dashboard_telegram_recovery_status",
)


class TelegramPartialRecoverySentinelTests(unittest.TestCase):
    def test_aliases_captured_before_context_arm_use_active_sentinel(self) -> None:
        # Given
        violations = _SENTINEL.violations
        recorder_attempts = _RECORDER.attempts
        outcomes: list[str] = []

        # When
        with _CAPTURED_SOCKET(socket.AF_INET, socket.SOCK_STREAM) as value:
            probes = (
                lambda: _CAPTURED_CONNECT(value, ("198.51.100.11", 443)),
                lambda: _CAPTURED_CONNECT_EX(value, ("2001:db8::11", 443, 0, 0)),
                lambda: _CAPTURED_SENDTO(value, b"probe", ("198.51.100.12", 443)),
                lambda: _CAPTURED_SEND(value, b"probe"),
                lambda: _CAPTURED_SENDALL(value, b"probe"),
                lambda: _CAPTURED_POPEN(("gcloud", "version")),
                lambda: _CAPTURED_RUN(("gcloud", "version"), check=False),
                lambda: _CAPTURED_CALL(("gcloud", "version")),
                lambda: _CAPTURED_CLOUD_CLIENT("sentinel-project"),
            )
            for probe in probes:
                try:
                    _ = probe()
                except LiveCallBlockedError:
                    outcomes.append("sentinel")
                except OsCallReachedError:
                    outcomes.append("outer_recorder")

        # Then
        self.assertEqual(outcomes, ["sentinel"] * 9)
        self.assertEqual(_SENTINEL.violations, violations + 9)
        self.assertEqual(_RECORDER.attempts, recorder_attempts)

    def test_forbidden_probe_proves_process_boundary_is_armed(self) -> None:
        # Given
        self.assertTrue(_SENTINEL.armed)
        violations = _SENTINEL.violations
        exercises = _SENTINEL.exercises
        recorder_attempts = _RECORDER.attempts

        # When / Then
        with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
            _SENTINEL.deliberate_probe()
        self.assertEqual(_SENTINEL.exercises, exercises + 1)
        self.assertEqual(_SENTINEL.violations, violations + 1)
        self.assertEqual(_RECORDER.attempts, recorder_attempts)

    def test_high_level_network_cloud_and_subprocess_paths_are_blocked(self) -> None:
        # Given
        sync_transport = httpx.HTTPTransport()
        async_transport = httpx.AsyncHTTPTransport()
        request = httpx.Request("GET", "https://sentinel.invalid/")
        client_factory = TypeAdapter(
            ImportString[Callable[[str], RecoveryGcsClient]]
        ).validate_python("google.cloud.storage:Client")
        urlopen = TypeAdapter(
            ImportString[Callable[[str], HTTPResponse]]
        ).validate_python("urllib.request:urlopen")
        violations = _SENTINEL.violations
        recorder_attempts = _RECORDER.attempts

        # When / Then
        with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
            _ = socket.create_connection(("198.51.100.5", 443))
        with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
            _ = urlopen("https://sentinel.invalid/")
        with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
            _ = sync_transport.handle_request(request)
        with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
            _ = anyio.run(async_transport.handle_async_request, request)
        with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
            _ = client_factory("sentinel-project")
        with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
            _ = subprocess.Popen(("gcloud", "version"))
        with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
            _ = subprocess.run(("gcloud", "version"), check=False)
        with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
            _ = subprocess.call(("gcloud", "version"))
        with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
            _ = subprocess.check_call(("gcloud", "version"))
        with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
            _ = subprocess.check_output(("gcloud", "version"))
        sync_transport.close()
        anyio.run(async_transport.aclose)
        self.assertEqual(_SENTINEL.violations, violations + 10)
        self.assertEqual(_RECORDER.attempts, recorder_attempts)

    def test_numeric_ipv4_and_ipv6_connect_operations_stop_before_os(self) -> None:
        # Given
        violations = _SENTINEL.violations
        recorder_attempts = _RECORDER.attempts

        # When / Then
        with _CAPTURED_SOCKET(socket.AF_INET, socket.SOCK_STREAM) as value:
            with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
                _CAPTURED_SOCKET.connect(value, ("198.51.100.1", 443))
            with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
                value.connect(("2001:db8::1", 443, 0, 0))
            with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
                _ = _CAPTURED_SOCKET.connect_ex(value, ("198.51.100.2", 443))
            with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
                _ = value.connect_ex(("2001:db8::2", 443, 0, 0))
        self.assertEqual(_SENTINEL.violations, violations + 4)
        self.assertEqual(_RECORDER.attempts, recorder_attempts)

    def test_udp_send_operations_stop_before_os(self) -> None:
        # Given
        violations = _SENTINEL.violations
        recorder_attempts = _RECORDER.attempts

        # When / Then
        with _CAPTURED_SOCKET(socket.AF_INET, socket.SOCK_DGRAM) as value:
            with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
                _ = _CAPTURED_SOCKET.sendto(value, b"probe", ("198.51.100.3", 443))
            with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
                _ = value.sendto(b"probe", ("2001:db8::3", 443, 0, 0))
        self.assertEqual(_SENTINEL.violations, violations + 2)
        self.assertEqual(_RECORDER.attempts, recorder_attempts)

    def test_connected_socket_send_operations_stop_before_os(self) -> None:
        # Given
        violations = _SENTINEL.violations
        recorder_attempts = _RECORDER.attempts

        # When / Then
        with _CAPTURED_SOCKET(socket.AF_INET, socket.SOCK_STREAM) as value:
            with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
                _ = _CAPTURED_SOCKET.send(value, b"probe")
            with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
                value.sendall(b"probe")
            with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
                _ = value.sendfile(BytesIO(b"probe"))
        self.assertEqual(_SENTINEL.violations, violations + 3)
        self.assertEqual(_RECORDER.attempts, recorder_attempts)


def load_tests(
    loader: unittest.TestLoader,
    standard_tests: unittest.TestSuite,
    pattern: str | None,
) -> unittest.TestSuite:
    del pattern
    _ = _RECORDER.arm()
    _ = _SENTINEL.arm()
    try:
        scenarios = loader.loadTestsFromNames(_SCENARIO_MODULES)
    finally:
        _SENTINEL.restore()
        _RECORDER.restore()
    return OsSafeSuite(
        NoLiveCallSuite(
            unittest.TestSuite((standard_tests, scenarios)),
            _SENTINEL,
        ),
        _RECORDER,
    )


if __name__ == "__main__":
    _ = unittest.main()
