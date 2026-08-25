from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Protocol, TypeAlias

from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response

HeaderInput: TypeAlias = Mapping[str, str] | Sequence[tuple[str, str]]


class RecoveryCookieJar(Protocol):
    def set(self, name: str, value: str) -> None: ...


class RecoveryHttpTestClient(Protocol):
    @property
    def cookies(self) -> RecoveryCookieJar: ...

    def get(
        self,
        url: str,
        *,
        headers: HeaderInput | None = None,
        follow_redirects: bool = True,
    ) -> Response: ...

    def post(
        self,
        url: str,
        *,
        content: str | bytes | None = None,
        headers: HeaderInput | None = None,
        follow_redirects: bool = True,
    ) -> Response: ...

    def put(
        self,
        url: str,
        *,
        content: str | bytes | None = None,
        headers: HeaderInput | None = None,
        follow_redirects: bool = True,
    ) -> Response: ...


def recovery_test_client(app: FastAPI) -> RecoveryHttpTestClient:
    return TestClient(app)
