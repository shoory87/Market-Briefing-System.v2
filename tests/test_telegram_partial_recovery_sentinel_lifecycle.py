from __future__ import annotations

import copy
import pickle
import socket
import unittest
from io import BytesIO

from tests.telegram_partial_recovery_e2e_support import (
    LiveCallBlockedError,
    LiveCallSentinel,
    SocketOperationRecorder,
)
from tests.telegram_partial_recovery_interception import (
    InterceptionLeaseToken,
    InterceptionStateError,
    deactivate,
    interception_is_clear,
)

LeaseCandidate = InterceptionLeaseToken | int | str | bytes | None


class InjectedLifecycleError(RuntimeError):
    """Test-only exception proving context cleanup on exceptional exit."""


class TelegramRecoverySentinelLifecycleTests(unittest.TestCase):
    def test_forged_and_reconstructed_tokens_cannot_release_victim(self) -> None:
        # Given
        victim = LiveCallSentinel()
        token = victim.arm()
        candidates: list[LeaseCandidate] = [
            1,
            "1",
            b"1",
            None,
            InterceptionLeaseToken(),
        ]
        for copier in (copy.copy, copy.deepcopy):
            try:
                candidates.append(copier(token))
            except InterceptionStateError:
                continue
        violations = victim.violations

        # When / Then
        try:
            with self.assertRaises(InterceptionStateError):
                _ = pickle.dumps(token)
            self.assertEqual(repr(token), "InterceptionLeaseToken(<opaque>)")
            for candidate in candidates:
                self.assertFalse(deactivate(victim, candidate))
                with self.assertRaises(InterceptionStateError):
                    _ = victim.restore_lease(candidate)
                self.assertTrue(victim.armed)
            with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
                victim.deliberate_probe()
            self.assertEqual(victim.violations, violations + 1)
        finally:
            _ = victim.restore_lease(token)
        self.assertFalse(victim.restore_lease(token))
        self.assertFalse(deactivate(victim, token))
        self.assertTrue(interception_is_clear())

    def test_real_token_cannot_be_released_by_different_owner(self) -> None:
        # Given
        victim = LiveCallSentinel()
        other = LiveCallSentinel()
        token = victim.arm()

        # When / Then
        with self.assertRaises(InterceptionStateError):
            _ = deactivate(other, token)
        with self.assertRaises(InterceptionStateError):
            _ = other.restore_lease(token)
        self.assertTrue(victim.armed)
        self.assertFalse(other.armed)
        with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
            victim.deliberate_probe()
        self.assertTrue(victim.restore_lease(token))
        self.assertFalse(victim.restore_lease(token))
        self.assertTrue(interception_is_clear())

    def test_bound_real_socket_aliases_captured_before_arm_are_blocked(self) -> None:
        # Given
        ipv4 = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        ipv6 = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
        connect4 = ipv4.connect
        connect6 = ipv6.connect
        connect_ex4 = ipv4.connect_ex
        send4 = ipv4.send
        sendall6 = ipv6.sendall
        sendfile4 = ipv4.sendfile
        sendto4 = ipv4.sendto
        sendto6 = ipv6.sendto
        recorder = SocketOperationRecorder()
        sentinel = LiveCallSentinel()
        _ = recorder.arm()
        _ = sentinel.arm()
        violations = sentinel.violations

        # When / Then
        try:
            with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
                connect4(("198.51.100.21", 443))
            with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
                connect6(("2001:db8::21", 443, 0, 0))
            with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
                _ = connect_ex4(("198.51.100.22", 443))
            with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
                _ = send4(b"probe")
            with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
                sendall6(b"probe")
            with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
                _ = sendfile4(BytesIO(b"probe"))
            with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
                _ = sendto4(b"probe", ("198.51.100.23", 443))
            with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
                _ = sendto6(b"probe", ("2001:db8::23", 443, 0, 0))
            self.assertEqual(sentinel.violations, violations + 8)
            self.assertEqual(recorder.attempts, 0)
        finally:
            sentinel.restore()
            recorder.restore()
            ipv6.close()
            ipv4.close()
        self.assertEqual((ipv4.fileno(), ipv6.fileno()), (-1, -1))
        self.assertTrue(interception_is_clear())

    def test_extra_restore_is_idempotent(self) -> None:
        # Given
        sentinel = LiveCallSentinel()

        # When
        sentinel.restore()
        sentinel.restore()

        # Then
        self.assertFalse(sentinel.armed)
        self.assertTrue(interception_is_clear())

    def test_independent_sentinels_release_only_their_own_leases(self) -> None:
        # Given
        recorder = SocketOperationRecorder()
        first = LiveCallSentinel()
        second = LiveCallSentinel()
        _ = recorder.arm()
        _ = first.arm()
        _ = second.arm()

        # When / Then
        try:
            first.restore()
            with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
                second.deliberate_probe()
            self.assertTrue(second.armed)
        finally:
            second.restore()
            first.restore()
            recorder.restore()
        self.assertTrue(interception_is_clear())

    def test_nested_contexts_release_after_success(self) -> None:
        # Given
        sentinel = LiveCallSentinel()

        # When
        with sentinel.lease():
            with sentinel.lease():
                self.assertTrue(sentinel.armed)
            with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
                sentinel.deliberate_probe()

        # Then
        self.assertFalse(sentinel.armed)
        self.assertTrue(interception_is_clear())

    def test_nested_contexts_release_after_inner_exception(self) -> None:
        # Given
        sentinel = LiveCallSentinel()

        # When
        with sentinel.lease():
            with self.assertRaises(InjectedLifecycleError), sentinel.lease():
                raise InjectedLifecycleError
            with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
                sentinel.deliberate_probe()

        # Then
        self.assertFalse(sentinel.armed)
        self.assertTrue(interception_is_clear())

    def test_outer_context_releases_after_exception(self) -> None:
        # Given
        sentinel = LiveCallSentinel()

        # When
        with self.assertRaises(InjectedLifecycleError), sentinel.lease():
            raise InjectedLifecycleError

        # Then
        self.assertFalse(sentinel.armed)
        self.assertTrue(interception_is_clear())

    def test_z_double_arm_requires_two_matching_restores(self) -> None:
        # Given
        recorder = SocketOperationRecorder()
        sentinel = LiveCallSentinel()
        _ = recorder.arm()
        _ = sentinel.arm()
        _ = sentinel.arm()

        # When / Then
        sentinel.restore()
        self.assertTrue(sentinel.armed)
        with self.assertRaisesRegex(LiveCallBlockedError, "^live_call_blocked$"):
            sentinel.deliberate_probe()
        sentinel.restore()
        self.assertFalse(sentinel.armed)
        recorder.restore()
        self.assertTrue(interception_is_clear())


if __name__ == "__main__":
    _ = unittest.main()
