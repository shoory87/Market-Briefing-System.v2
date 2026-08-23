from __future__ import annotations

import re
import time
from collections.abc import Callable
from typing import Final, Literal, Protocol

from pydantic import BaseModel, ConfigDict, ValidationError
from requests import RequestException

from .dashboard_operation_errors import DashboardOperationExecutionError
from .json_types import JsonObject


_PROJECT_PATTERN = re.compile(r"[a-z][a-z0-9-]{4,28}[a-z0-9]")
_REGION_PATTERN = re.compile(r"[a-z]+-[a-z]+[0-9]")
_POLL_INTERVAL_SECONDS: Final = 1.0
_DEFAULT_MAX_POLL_ATTEMPTS: Final = 120


class _Response(Protocol):
    status_code: int

    def json(self) -> JsonObject: ...


class GcpOperationSession(Protocol):
    def get(self, url: str, *, timeout: int) -> _Response: ...

    def post(
        self,
        url: str,
        *,
        json: JsonObject,
        timeout: int,
    ) -> _Response: ...

    def patch(
        self,
        url: str,
        *,
        json: JsonObject,
        timeout: int,
    ) -> _Response: ...


class _NamedResponse(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    name: str


class _OperationError(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    code: int | None = None


class _OperationResponse(_NamedResponse):
    done: bool = False
    error: _OperationError | None = None


class GcpOperationClient:
    def __init__(
        self,
        *,
        session: GcpOperationSession,
        project_id: str,
        region: str,
        sleep: Callable[[float], None] = time.sleep,
        max_poll_attempts: int = _DEFAULT_MAX_POLL_ATTEMPTS,
    ) -> None:
        if _PROJECT_PATTERN.fullmatch(project_id) is None:
            raise DashboardOperationExecutionError(
                "gcp_project_id_invalid"
            )
        if _REGION_PATTERN.fullmatch(region) is None:
            raise DashboardOperationExecutionError("gcp_region_invalid")
        if max_poll_attempts < 1:
            raise DashboardOperationExecutionError(
                "gcp_poll_attempts_invalid"
            )
        self._session = session
        self._project_id = project_id
        self._region = region
        self._sleep = sleep
        self._max_poll_attempts = max_poll_attempts

    def read_job(self, briefing_type: str) -> JsonObject:
        try:
            response = self._session.get(
                self._job_url(briefing_type),
                timeout=20,
            )
        except RequestException as exc:
            raise DashboardOperationExecutionError(
                "gcp_network_error"
            ) from exc
        if response.status_code < 200 or response.status_code >= 300:
            raise DashboardOperationExecutionError(
                "cloud_run_job_read_rejected"
            )
        try:
            payload = response.json()
            parsed = _NamedResponse.model_validate(payload)
        except (ValueError, ValidationError) as exc:
            raise DashboardOperationExecutionError(
                "cloud_run_job_response_invalid"
            ) from exc
        if not isinstance(payload, dict) or not parsed.name:
            raise DashboardOperationExecutionError(
                "cloud_run_job_response_invalid"
            )
        return payload

    def run_job(
        self,
        briefing_type: str,
        body: JsonObject,
    ) -> str:
        response = self._post(
            f"{self._job_url(briefing_type)}:run",
            body,
            "cloud_run_execution_rejected",
        )
        return response.name

    def scheduler_action(
        self,
        briefing_type: str,
        action: Literal["pause", "resume"],
    ) -> str:
        response = self._post(
            f"{self._scheduler_url(briefing_type)}:{action}",
            {},
            "scheduler_action_rejected",
        )
        return response.name

    def patch_job_profile(
        self,
        briefing_type: str,
        body: JsonObject,
    ) -> str:
        response = self._patch_operation(
            (
                f"{self._job_url(briefing_type)}"
                "?updateMask=template.template.containers"
            ),
            body,
            "job_profile_update_rejected",
        )
        if response.done:
            return response.name
        response = self._wait_for_operation(response.name)
        return response.name

    def _post(
        self,
        url: str,
        body: JsonObject,
        error_category: str,
    ) -> _NamedResponse:
        try:
            response = self._session.post(url, json=body, timeout=20)
        except RequestException as exc:
            raise DashboardOperationExecutionError(
                "gcp_network_error"
            ) from exc
        return _named_response(response, error_category)

    def _patch_operation(
        self,
        url: str,
        body: JsonObject,
        error_category: str,
    ) -> _OperationResponse:
        try:
            response = self._session.patch(url, json=body, timeout=20)
        except RequestException as exc:
            raise DashboardOperationExecutionError(
                "gcp_network_error"
            ) from exc
        return _operation_response(response, error_category)

    def _wait_for_operation(self, operation_name: str) -> _OperationResponse:
        operation_url = self._operation_url(operation_name)
        for _ in range(self._max_poll_attempts):
            self._sleep(_POLL_INTERVAL_SECONDS)
            try:
                response = self._session.get(operation_url, timeout=20)
            except RequestException as exc:
                raise DashboardOperationExecutionError(
                    "gcp_network_error"
                ) from exc
            operation = _operation_response(
                response,
                "job_profile_update_rejected",
            )
            if operation.name != operation_name:
                raise DashboardOperationExecutionError(
                    "gcp_operation_response_invalid"
                )
            if operation.error is not None:
                raise DashboardOperationExecutionError(
                    "job_profile_update_failed"
                )
            if operation.done:
                return operation
        raise DashboardOperationExecutionError("job_profile_update_timeout")

    def _job_url(self, briefing_type: str) -> str:
        suffix = briefing_type.replace("_", "-")
        return (
            "https://run.googleapis.com/v2/projects/"
            f"{self._project_id}/locations/{self._region}/jobs/"
            f"market-briefing-{suffix}"
        )

    def _scheduler_url(self, briefing_type: str) -> str:
        suffix = briefing_type.replace("_", "-")
        return (
            "https://cloudscheduler.googleapis.com/v1/projects/"
            f"{self._project_id}/locations/{self._region}/jobs/"
            f"scheduler-market-briefing-{suffix}"
        )

    def _operation_url(self, operation_name: str) -> str:
        expected_prefix = (
            f"projects/{self._project_id}/locations/{self._region}/operations/"
        )
        if (
            not operation_name.startswith(expected_prefix)
            or operation_name == expected_prefix
            or any(marker in operation_name for marker in ("?", "#", "\\"))
        ):
            raise DashboardOperationExecutionError(
                "gcp_operation_response_invalid"
            )
        return f"https://run.googleapis.com/v2/{operation_name}"


def _named_response(
    response: _Response,
    error_category: str,
) -> _NamedResponse:
    if response.status_code < 200 or response.status_code >= 300:
        raise DashboardOperationExecutionError(error_category)
    try:
        return _NamedResponse.model_validate(response.json())
    except (ValueError, ValidationError) as exc:
        raise DashboardOperationExecutionError(
            "gcp_operation_response_invalid"
        ) from exc


def _operation_response(
    response: _Response,
    error_category: str,
) -> _OperationResponse:
    if response.status_code < 200 or response.status_code >= 300:
        raise DashboardOperationExecutionError(error_category)
    try:
        return _OperationResponse.model_validate(response.json())
    except (ValueError, ValidationError) as exc:
        raise DashboardOperationExecutionError(
            "gcp_operation_response_invalid"
        ) from exc
