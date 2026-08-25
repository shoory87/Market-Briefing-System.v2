from __future__ import annotations

import socket
import sys
from collections.abc import Callable
from dataclasses import dataclass
from io import BytesIO
from threading import RLock
from typing import IO, Final, Literal, NoReturn, Protocol, TypeAlias, final
from unittest.mock import patch

from pydantic import ImportString, TypeAdapter
from typing_extensions import override

from market_briefing.telegram_recovery_gcs_documents import RecoveryGcsClient

BootstrapOrder: TypeAlias = Literal["sentinel_before_fixtures"]
BOOTSTRAP_ORDER: Final[BootstrapOrder] = "sentinel_before_fixtures"
SocketAddress: TypeAlias = tuple[str, int] | tuple[str, int, int, int]
SocketProbeArgument: TypeAlias = (
    socket.socket | SocketAddress | bytes | BytesIO | IO[bytes] | int | None
)

_ORIGINAL_CONNECT: Final = socket.socket.connect
_ORIGINAL_CONNECT_EX: Final = socket.socket.connect_ex
_ORIGINAL_SEND: Final = socket.socket.send
_ORIGINAL_SENDALL: Final = socket.socket.sendall
_ORIGINAL_SENDFILE: Final = socket.socket.sendfile
_ORIGINAL_SENDTO: Final = socket.socket.sendto
_ORIGINAL_SOCKETPAIR: Final = socket.socketpair
_ORIGINAL_CLOUD_CLIENT: Final = TypeAdapter(
    ImportString[Callable[[str | None], RecoveryGcsClient]]
).validate_python("google.cloud.storage:Client")


class InterceptionTarget(Protocol):
    def socketpair(
        self,
        family: socket.AddressFamily,
        type: socket.SocketKind,
        proto: int,
    ) -> tuple[socket.socket, socket.socket]: ...

    def connect(self, value: socket.socket, address: SocketAddress) -> None: ...
    def connect_ex(self, value: socket.socket, address: SocketAddress) -> int: ...
    def send(self, value: socket.socket, payload: bytes, flags: int) -> int: ...
    def sendall(self, value: socket.socket, payload: bytes, flags: int) -> None: ...
    def sendfile(
        self,
        value: socket.socket,
        payload: IO[bytes],
        offset: int,
        count: int | None,
    ) -> int: ...
    def sendto(
        self,
        value: socket.socket,
        payload: bytes,
        address: SocketAddress,
    ) -> int: ...
    def sendmsg(self, *args: SocketProbeArgument) -> int: ...
    def forbid(self) -> NoReturn: ...


class InterceptionStateError(RuntimeError):
    """Raised when interception cannot honor its encoded lifecycle contract."""


@final
class InterceptionLeaseToken:
    """Opaque identity capability that cannot be serialized into authority."""

    __slots__ = ()

    @override
    def __repr__(self) -> str:
        return "InterceptionLeaseToken(<opaque>)"

    def __copy__(self) -> InterceptionLeaseToken:
        return InterceptionLeaseToken()

    @override
    def __reduce__(self) -> NoReturn:
        raise InterceptionStateError("interception_lease_not_serializable")


LeaseCandidate: TypeAlias = InterceptionLeaseToken | int | str | bytes | None


@dataclass(frozen=True, slots=True)
class _ActiveInterception:
    token: InterceptionLeaseToken
    target: InterceptionTarget


_LOCK: Final = RLock()
_TARGETS: list[_ActiveInterception] = []


def activate(target: InterceptionTarget) -> InterceptionLeaseToken:
    with _LOCK:
        token = InterceptionLeaseToken()
        _TARGETS.append(_ActiveInterception(token, target))
        return token


def deactivate(target: InterceptionTarget, candidate: LeaseCandidate) -> bool:
    with _LOCK:
        for index, active in enumerate(_TARGETS):
            if active.token is candidate:
                if active.target is not target:
                    raise InterceptionStateError("interception_lease_owner_mismatch")
                _ = _TARGETS.pop(index)
                return True
        return False


def interception_is_clear() -> bool:
    with _LOCK:
        return not _TARGETS


def bootstrap_installed() -> bool:
    return (
        socket.socket.connect is _connect
        and socket.socket.connect_ex is _connect_ex
        and socket.socket.send is _send
        and socket.socket.sendall is _sendall
        and socket.socket.sendfile is _sendfile
        and socket.socket.sendto is _sendto
        and socket.socketpair is _socketpair
    )


def passthrough_connect(value: socket.socket, address: SocketAddress) -> None:
    _ORIGINAL_CONNECT(value, address)


def passthrough_connect_ex(value: socket.socket, address: SocketAddress) -> int:
    return _ORIGINAL_CONNECT_EX(value, address)


def passthrough_send(value: socket.socket, payload: bytes, flags: int = 0) -> int:
    return _ORIGINAL_SEND(value, payload, flags)


def passthrough_sendall(
    value: socket.socket,
    payload: bytes,
    flags: int = 0,
) -> None:
    _ORIGINAL_SENDALL(value, payload, flags)


def passthrough_sendto(
    value: socket.socket,
    payload: bytes,
    address: SocketAddress,
) -> int:
    return _ORIGINAL_SENDTO(value, payload, address)


def passthrough_socketpair(
    family: socket.AddressFamily,
    type: socket.SocketKind,
    proto: int,
) -> tuple[socket.socket, socket.socket]:
    return _ORIGINAL_SOCKETPAIR(family, type, proto)


def _active() -> InterceptionTarget | None:
    with _LOCK:
        return _TARGETS[-1].target if _TARGETS else None


def _connect(value: socket.socket, address: SocketAddress) -> None:
    target = _active()
    if target is None:
        return passthrough_connect(value, address)
    target.connect(value, address)


def _connect_ex(value: socket.socket, address: SocketAddress) -> int:
    target = _active()
    if target is None:
        return passthrough_connect_ex(value, address)
    return target.connect_ex(value, address)


def _send(value: socket.socket, payload: bytes, flags: int = 0) -> int:
    target = _active()
    if target is None:
        return passthrough_send(value, payload, flags)
    return target.send(value, payload, flags)


def _sendall(value: socket.socket, payload: bytes, flags: int = 0) -> None:
    target = _active()
    if target is None:
        return passthrough_sendall(value, payload, flags)
    target.sendall(value, payload, flags)


def _sendfile(
    value: socket.socket,
    payload: IO[bytes],
    offset: int = 0,
    count: int | None = None,
) -> int:
    target = _active()
    if target is None:
        return _ORIGINAL_SENDFILE(value, payload, offset, count)
    return target.sendfile(value, payload, offset, count)


def _sendto(
    value: socket.socket,
    payload: bytes,
    address: SocketAddress,
) -> int:
    target = _active()
    if target is None:
        return passthrough_sendto(value, payload, address)
    return target.sendto(value, payload, address)


def _sendmsg(value: socket.socket, *args: SocketProbeArgument) -> int:
    target = _active()
    if target is None:
        raise InterceptionStateError("sendmsg_passthrough_unavailable")
    return target.sendmsg(value, *args)


def _socketpair(
    family: socket.AddressFamily = socket.AF_INET,
    type: socket.SocketKind = socket.SOCK_STREAM,
    proto: int = 0,
) -> tuple[socket.socket, socket.socket]:
    target = _active()
    if target is None:
        return passthrough_socketpair(family, type, proto)
    return target.socketpair(family, type, proto)


def _cloud_client(project: str | None = None) -> RecoveryGcsClient:
    target = _active()
    if target is None:
        return _ORIGINAL_CLOUD_CLIENT(project)
    target.forbid()


def _audit(event: str, _args: tuple[str | bytes | int | None, ...]) -> None:
    if event in ("socket.getaddrinfo", "subprocess.Popen"):
        target = _active()
        if target is not None:
            target.forbid()


_PATCHERS: Final = (
    patch.object(socket.socket, "connect", new=_connect),
    patch.object(socket.socket, "connect_ex", new=_connect_ex),
    patch.object(socket.socket, "send", new=_send),
    patch.object(socket.socket, "sendall", new=_sendall),
    patch.object(socket.socket, "sendfile", new=_sendfile),
    patch.object(socket.socket, "sendto", new=_sendto),
    patch("socket.socketpair", new=_socketpair),
    patch("google.cloud.storage.Client", new=_cloud_client),
    *(
        (patch.object(socket.socket, "sendmsg", new=_sendmsg),)
        if hasattr(socket.socket, "sendmsg")
        else ()
    ),
)
for _patcher in _PATCHERS:
    _ = _patcher.start()
sys.addaudithook(_audit)
