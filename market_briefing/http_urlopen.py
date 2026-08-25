from __future__ import annotations

from types import TracebackType
from typing import Protocol, Self
import urllib.request


class ResponseHeaders(Protocol):
    def get(self, name: str, default: str | None = None) -> str | None: ...


class HttpResponse(Protocol):
    headers: ResponseHeaders

    def read(self) -> bytes: ...
    def __enter__(self) -> Self: ...
    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool | None: ...


class _RequestOpener(Protocol):
    def __call__(
        self,
        url: str | urllib.request.Request,
        data: bytes | None = None,
        timeout: float | None = None,
    ) -> HttpResponse: ...


def _invoke(
    opener: _RequestOpener,
    request: urllib.request.Request,
    timeout: int,
) -> HttpResponse:
    return opener(request, timeout=timeout)


def open_http_response(
    request: urllib.request.Request,
    *,
    timeout: int,
) -> HttpResponse:
    return _invoke(urllib.request.urlopen, request, timeout)
