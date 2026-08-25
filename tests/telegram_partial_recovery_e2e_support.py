from __future__ import annotations

import socket
import unittest
from collections.abc import Generator
from contextlib import contextmanager
from typing import IO, NoReturn, final

from typing_extensions import override

from tests.telegram_partial_recovery_interception import (
    InterceptionLeaseToken,
    InterceptionStateError,
    LeaseCandidate,
    SocketAddress,
    SocketProbeArgument,
    activate,
    bootstrap_installed,
    deactivate,
    interception_is_clear,
    passthrough_connect,
    passthrough_connect_ex,
    passthrough_send,
    passthrough_sendall,
    passthrough_sendto,
    passthrough_socketpair,
)


class LiveCallBlockedError(RuntimeError):
    """Raised when the recovery regression attempts an external side effect."""


class OsCallReachedError(RuntimeError):
    """Raised by the outer recorder before a socket operation reaches the OS."""


def _is_loopback(address: SocketAddress) -> bool:
    return address[0] == "::1" or address[0].startswith("127.")


class SocketOperationBlocker:
    """Share precise local-IPC allowances across nested socket guards."""

    def __init__(self) -> None:
        self._local_sockets: set[socket.socket] = set()

    def socketpair(
        self,
        family: socket.AddressFamily = socket.AF_INET,
        type: socket.SocketKind = socket.SOCK_STREAM,
        proto: int = 0,
    ) -> tuple[socket.socket, socket.socket]:
        pair = passthrough_socketpair(family, type, proto)
        self._local_sockets.update(pair)
        return pair

    def connect(self, value: socket.socket, address: SocketAddress) -> None:
        if _is_loopback(address):
            passthrough_connect(value, address)
            self._local_sockets.add(value)
            return
        self.reject(value, address)

    def connect_ex(self, value: socket.socket, address: SocketAddress) -> int:
        if _is_loopback(address):
            result = passthrough_connect_ex(value, address)
            if result == 0:
                self._local_sockets.add(value)
            return result
        self.reject(value, address)

    def send(self, value: socket.socket, payload: bytes, flags: int = 0) -> int:
        if value in self._local_sockets:
            return passthrough_send(value, payload, flags)
        self.reject(value, payload, flags)

    def sendall(
        self,
        value: socket.socket,
        payload: bytes,
        flags: int = 0,
    ) -> None:
        if value in self._local_sockets:
            passthrough_sendall(value, payload, flags)
            return
        self.reject(value, payload, flags)

    def sendfile(
        self,
        value: socket.socket,
        payload: IO[bytes],
        offset: int = 0,
        count: int | None = None,
    ) -> int:
        self.reject(value, payload, offset, count)

    def sendto(
        self,
        value: socket.socket,
        payload: bytes,
        address: SocketAddress,
    ) -> int:
        if _is_loopback(address):
            return passthrough_sendto(value, payload, address)
        self.reject(value, payload, address)

    def sendmsg(self, *args: SocketProbeArgument) -> int:
        self.reject(*args)

    def forbid(self) -> NoReturn:
        self.reject()

    def reject(self, *args: SocketProbeArgument) -> NoReturn:
        del args
        raise NotImplementedError


@final
class SocketOperationRecorder(SocketOperationBlocker):
    """Record an escaped operation before it can reach an OS network call."""

    def __init__(self) -> None:
        super().__init__()
        self.attempts = 0
        self._leases: list[InterceptionLeaseToken] = []

    @property
    def armed(self) -> bool:
        return bool(self._leases)

    def arm(self) -> InterceptionLeaseToken:
        token = activate(self)
        self._leases.append(token)
        return token

    @override
    def reject(self, *args: SocketProbeArgument) -> NoReturn:
        del args
        self.attempts += 1
        raise OsCallReachedError("os_call_reached")

    def restore(self) -> None:
        if not self._leases:
            return
        token = self._leases.pop()
        if not deactivate(self, token):
            raise InterceptionStateError("recorder_lease_missing")
        if not self._leases:
            self._local_sockets.clear()


@final
class LiveCallSentinel(SocketOperationBlocker):
    """Process-boundary sentinel whose counters prove the guard is active."""

    def __init__(self) -> None:
        super().__init__()
        self.exercises = 0
        self.violations = 0
        self._leases: list[InterceptionLeaseToken] = []
        self._issued_leases: set[InterceptionLeaseToken] = set()

    @property
    def armed(self) -> bool:
        return bool(self._leases)

    def arm(self) -> InterceptionLeaseToken:
        token = activate(self)
        self._leases.append(token)
        self._issued_leases.add(token)
        return token

    def restore(self) -> None:
        if self._leases:
            _ = self.restore_lease(self._leases[-1])

    def restore_lease(self, candidate: LeaseCandidate) -> bool:
        for index, active in enumerate(self._leases):
            if active is candidate:
                if not deactivate(self, candidate):
                    raise InterceptionStateError("sentinel_lease_missing")
                _ = self._leases.pop(index)
                if not self._leases:
                    self._local_sockets.clear()
                return True
        if any(issued is candidate for issued in self._issued_leases):
            return False
        _ = deactivate(self, candidate)
        raise InterceptionStateError("interception_lease_owner_mismatch")

    @contextmanager
    def lease(self) -> Generator[None, None, None]:
        token = self.arm()
        try:
            yield
        finally:
            _ = self.restore_lease(token)

    @override
    def reject(self, *args: SocketProbeArgument) -> NoReturn:
        del args
        self.violations += 1
        self.exercises += 1
        raise LiveCallBlockedError("live_call_blocked")

    def deliberate_probe(self) -> None:
        _ = socket.getaddrinfo("sentinel.invalid", 443)


@final
class OsSafeSuite(unittest.TestSuite):
    """Keep the outer OS recorder active around sentinel and product execution."""

    def __init__(
        self,
        tests: unittest.TestSuite,
        recorder: SocketOperationRecorder,
    ) -> None:
        super().__init__((tests,))
        self._recorder = recorder

    @override
    def run(
        self,
        result: unittest.TestResult,
        debug: bool = False,
    ) -> unittest.TestResult:
        _ = self._recorder.arm()
        try:
            completed = super().run(result, debug)
        finally:
            self._recorder.restore()
        if not interception_is_clear() or not bootstrap_installed():
            raise AssertionError("interception_cleanup_failed")
        print("SOCKET_PATCH_CLEANUP restored=true")
        return completed


@final
class NoLiveCallSuite(unittest.TestSuite):
    """Run the canonical recovery matrix with outbound boundaries disabled."""

    def __init__(self, tests: unittest.TestSuite, sentinel: LiveCallSentinel) -> None:
        super().__init__((tests,))
        self._sentinel = sentinel

    @override
    def run(
        self,
        result: unittest.TestResult,
        debug: bool = False,
    ) -> unittest.TestResult:
        _ = self._sentinel.arm()
        try:
            completed = super().run(result, debug)
        finally:
            self._sentinel.restore()
        print(
            "".join(
                (
                    "NO_LIVE_CALL_SENTINEL armed=true ",
                    f"exercised={str(self._sentinel.exercises > 0).lower()} ",
                    f"violations={self._sentinel.violations}",
                )
            )
        )
        return completed
